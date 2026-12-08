# Application core: boot logic, WiFi/portal mode switching, the USER button
# long-press and the status LED.
import sys

from . import config
from .compat import asyncio, ticks_ms, ticks_diff, file_exists, remove
from .hw import IO, unique_id
from .wifi import WiFi
from .dns import CaptiveDNS

VERSION = "1.0.0"
LONG_PRESS_MS = 5000


def _reset():
    try:
        import machine

        machine.reset()
    except Exception:
        pass


class App:
    def __init__(self):
        self.cfg = config.load()
        self.uid = unique_id()
        self.io = IO(self.cfg)
        self.wifi = WiFi(self.cfg, self.uid)
        self.sim = self.io.sim or self.wifi.sim
        self.started = ticks_ms()
        self.dns = None
        self.opcua = None
        self.portal_reason = ""
        self.portal_since = 0
        self.portal_touched = False  # someone used the portal -> don't auto-retry
        self.button_ms = 0

    # ---- info -------------------------------------------------------
    def uptime(self):
        return ticks_diff(ticks_ms(), self.started) // 1000

    def device_info(self):
        try:
            import gc

            gc.collect()
            mem = gc.mem_free()
        except Exception:
            mem = None
        try:
            import os

            machine = os.uname().machine
        except Exception:
            machine = sys.platform
        return {
            "name": self.cfg["hostname"],
            "id": self.uid,
            "version": VERSION,
            "micropython": "%d.%d.%d" % sys.implementation.version[:3],
            "platform": machine,
            "simulated": self.sim,
            "uptime": self.uptime(),
            "mem_free": mem,
        }

    # ---- modes ------------------------------------------------------
    async def connect_sta(self):
        w = self.cfg["wifi"]
        print("wifi: joining", w["ssid"])
        ok = await self.wifi.connect(w["ssid"], w["password"], self.cfg["connect_timeout"])
        if ok:
            print("wifi: connected, ip", self.wifi.ip())
            self._sync_time()
        else:
            print("wifi:", self.wifi.last_error)
        return ok

    def _sync_time(self):
        if self.sim:
            return
        try:
            import ntptime

            ntptime.settime()
        except Exception as e:
            print("ntp: failed:", e)

    def enter_portal(self, reason):
        print("portal: starting (%s)" % reason)
        self.portal_reason = reason
        self.portal_since = ticks_ms()
        self.portal_touched = False
        self.wifi.scan()
        ip = self.wifi.start_ap()
        print("portal: AP '%s' at %s" % (self.wifi.ap_ssid, ip))
        if self.dns is None:
            self.dns = CaptiveDNS(ip, self.cfg["dns_port"])
            asyncio.create_task(self.dns.run())

    def leave_portal(self):
        if self.dns:
            self.dns.stop()
            self.dns = None
        self.wifi.stop_ap()

    async def apply_wifi(self, ssid, password):
        """Save new credentials and try them."""
        self.cfg["wifi"] = {"ssid": ssid, "password": password}
        config.save(self.cfg)
        await asyncio.sleep(1)  # let the HTTP response go out first
        if not self.sim:
            _reset()  # cleanest way to tear down the AP and rejoin
            return
        self.leave_portal()
        if not await self.connect_sta():
            self.enter_portal("connect_failed")

    def request_portal(self):
        """Long-press: reboot into the setup portal."""
        if self.wifi.mode == "portal":
            return
        if self.sim:
            self.leave_portal()
            self.enter_portal("button")
            return
        with open(config.PORTAL_FLAG, "w") as f:
            f.write("button")
        _reset()

    # ---- background tasks -------------------------------------------
    async def button_task(self):
        pressed_at = None
        while True:
            if self.io.button():
                if pressed_at is None:
                    pressed_at = ticks_ms()
                self.button_ms = ticks_diff(ticks_ms(), pressed_at)
                if self.button_ms >= LONG_PRESS_MS:
                    print("button: long press -> portal")
                    self.button_ms = 0
                    pressed_at = None
                    self.request_portal()
                    while self.io.button():  # wait for release
                        await asyncio.sleep(0.05)
            else:
                pressed_at = None
                self.button_ms = 0
            await asyncio.sleep(0.05)

    async def led_task(self):
        n = 0
        while True:
            n += 1
            mode = self.wifi.mode
            if self.button_ms > 0:  # feedback while holding the button
                self.io.leds(r=(n % 2 == 0) and self.button_ms > 2000, b=self.button_ms <= 2000)
            elif mode == "portal":
                self.io.leds(b=(n % 4) < 2)  # blue blink
            elif mode == "connecting":
                self.io.leds(g=n % 2 == 0)  # green fast blink
            elif mode == "sta" and self.wifi.sta_connected():
                self.io.leds(g=True)
            else:
                self.io.leds(r=True)
            await asyncio.sleep(0.15)

    async def watchdog_task(self):
        """Reconnect lost WiFi; leave the portal again when it times out."""
        while True:
            await asyncio.sleep(5)
            mode = self.wifi.mode
            if mode == "sta" and not self.wifi.sta_connected():
                print("wifi: link lost, reconnecting")
                await self.connect_sta()
            elif mode == "portal":
                limit = self.cfg["portal_timeout"]
                if (
                    limit
                    and self.portal_reason == "connect_failed"
                    and not self.portal_touched
                    and self.cfg["wifi"]["ssid"]
                    and ticks_diff(ticks_ms(), self.portal_since) > limit * 1000
                ):
                    print("portal: timeout, retrying saved WiFi")
                    self.leave_portal()
                    if not await self.connect_sta():
                        self.enter_portal("connect_failed")

    # ---- main -------------------------------------------------------
    async def run(self):
        from .web import build_server
        from .opcua import OPCUAServer

        print("opta: firmware", VERSION, "simulated" if self.sim else "")
        forced = ""
        if file_exists(config.PORTAL_FLAG):
            forced = "button"
            remove(config.PORTAL_FLAG)
        elif self.io.button():
            forced = "button"  # held while powering up

        if forced:
            self.enter_portal(forced)
        elif not self.cfg["wifi"]["ssid"]:
            self.enter_portal("not_configured")
        elif not await self.connect_sta():
            self.enter_portal("connect_failed")

        http = build_server(self)
        await http.start(self.cfg["http_port"])
        self.opcua = OPCUAServer(self)
        await self.opcua.start(self.cfg["opcua_port"])

        asyncio.create_task(self.button_task())
        asyncio.create_task(self.led_task())
        asyncio.create_task(self.watchdog_task())
        while True:
            await asyncio.sleep(3600)
