# Application core: boot logic, WiFi/portal mode switching, the USER button
# long-press and the status LED.
import sys

from . import config
from .compat import asyncio, ticks_ms, ticks_diff, file_exists, remove, getenv, unix_time
from .hw import IO, unique_id, NUM_INPUTS
from . import boards
from .wifi import WiFi
from .dns import CaptiveDNS
from .metrics import Metrics
from .automation import Automation
from .mqtt import MQTT
from .ble import BLE
from .expansion import Expansions
from .leds import Leds
from .modbus import ModbusMap, ModbusTCP, ModbusRTU
from . import version
from .version import VERSION

LONG_PRESS_MS = 5000
SAMPLE_MS = 50  # input sampling period (pulse counting up to ~10 Hz)
WDT_MS = 16000


def _leave_wifi():
    """Disconnect from the access point before a planned restart.

    After a hard reset the board rejoins with the same MAC while the access
    point still holds the old association; many routers then reject the
    first join (status -1 after the full timeout). Leaving cleanly first
    avoids that.
    """
    try:
        import network
        import time

        sta = network.WLAN(network.STA_IF)
        if sta.active() and sta.status() != 0:
            sta.disconnect()
            time.sleep_ms(1000)  # let the deauthentication go out
    except Exception:
        pass


def _reset():
    _leave_wifi()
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
        self.version = VERSION
        self._samples = [(0.0, False)] * NUM_INPUTS
        base = config.PATH.rsplit("/", 1)[0] + "/" if "/" in config.PATH else ""
        self.metrics = Metrics(self.cfg, base, int(getenv("CAMPO_HISTORY_STEP", "300")))
        self.auto = Automation(self)
        self.mqtt = MQTT(self)
        self.ble = BLE(self)
        self.expansions = Expansions(self)
        self.leds = Leds(self)
        self.time_synced = False
        self.modbus = ModbusMap(self)
        self.modbus_tcp = None
        self.modbus_rtu = None
        self.wdt = None

    # ---- I/O shared by REST, OPC UA, Modbus, MQTT, BLE, automation ---
    def inputs_cache(self):
        """Last sampled inputs [(volts, state)], refreshed every SAMPLE_MS."""
        return self._samples

    def set_relay(self, i, state, source="api"):
        state = bool(state)
        changed = self.io.get_relay(i) != state
        self.io.set_relay(i, state)
        if source != "auto":
            self.leds.flash()
        if changed:
            self.mqtt.notify("relay:%d" % i)
            self.ble.update(inputs=False)
        return state

    def ip(self):
        return self.wifi.ip()

    def reboot(self):
        try:
            self.metrics.save()  # don't lose pulse counts
        except Exception:
            pass
        _reset()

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
            "build": version.build(),
            "micropython": "%d.%d.%d" % sys.implementation.version[:3],
            "platform": machine,
            "board": boards.describe(boards.BOARD),
            "simulated": self.sim,
            "uptime": self.uptime(),
            "mem_free": mem,
            "time": int(unix_time()),
        }

    # ---- modes ------------------------------------------------------
    async def connect_sta(self):
        w = self.cfg["wifi"]
        ok = False
        for attempt in range(3):  # the CYW43 join is flaky right after boot
            print("wifi: joining", w["ssid"], "(try %d)" % (attempt + 1) if attempt else "")
            ok = await self.wifi.connect(w["ssid"], w["password"], self.cfg["connect_timeout"])
            if ok or "status -3" in self.wifi.last_error:  # -3 = wrong password: don't retry
                break
            print("wifi:", self.wifi.last_error)
            await asyncio.sleep(1)
        if ok:
            print("wifi: connected, ip", self.wifi.ip())
            self._sync_time()
            if self.ble.active:
                self.ble.update_info()
        else:
            print("wifi:", self.wifi.last_error)
        return ok

    def _sync_time(self):
        """Set the clock over NTP; True when the clock is valid afterwards."""
        if self.sim:
            return True
        try:
            import ntptime

            ntptime.settime()
            self.time_synced = True
            print("ntp: clock set")
        except Exception as e:
            print("ntp: failed:", e)
        return self.time_synced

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
            self.reboot()  # cleanest way to tear down the AP and rejoin
            return
        self.leave_portal()
        if not await self.connect_sta() and not self.wifi.lan_up():
            self.enter_portal("connect_failed")

    def factory_reset(self):
        """Wipe every saved setting (WiFi, names, API key, MQTT, schedules,
        counters...) and restart into the setup portal, as on a new device.
        The firmware itself stays; only the files it keeps on flash go."""
        print("factory reset: wiping settings")
        for path in (config.PATH, config.PATH + ".tmp", self.metrics.path, self.metrics.path + ".tmp", config.PORTAL_FLAG):
            remove(path)
        # Open the portal on the next boot even if Ethernet is plugged in.
        try:
            with open(config.PORTAL_FLAG, "w") as f:
                f.write("factory_reset")
        except OSError:
            pass  # no flag: a device without WiFi settings opens it anyway
        if not self.sim:
            _reset()  # not self.reboot(): that would save the counters again
            return
        # Emulator: no real restart, so start over in place.
        fresh = config.load()
        self.cfg.clear()
        self.cfg.update(fresh)
        remove(config.PORTAL_FLAG)
        for i in range(len(self.io.relays)):
            self.set_relay(i, False, "auto")
        self.metrics.counts = [0] * NUM_INPUTS  # not reset(): that saves them again
        self.metrics.dirty = False
        self.auto.reset()
        self.mqtt.restart()
        self.leave_portal()
        self.wifi.ap_ssid = self.wifi.default_ap_ssid
        self.portal_touched = False
        self.enter_portal("factory_reset")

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
        self.reboot()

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

    async def watchdog_task(self):
        """Reconnect lost WiFi; leave the portal again when it times out."""
        ticks = 0
        while True:
            await asyncio.sleep(5)
            ticks += 1
            # The first NTP try right after joining often fails: retry every
            # minute until it works, then every 12 h to correct drift.
            if self.wifi.online() and (ticks % (8640 if self.time_synced else 12) == 0):
                self._sync_time()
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
                    if not await self.connect_sta() and not self.wifi.lan_up():
                        self.enter_portal("connect_failed")
            elif mode == "off" and self.cfg["wifi"]["ssid"] and not self.portal_touched:
                # running on Ethernet after a failed WiFi join: retry now and then
                self._retry = getattr(self, "_retry", 0) + 1
                if self._retry % 60 == 0:
                    if not await self.connect_sta():
                        self.wifi.mode = "off"

    # ---- main -------------------------------------------------------
    async def run(self):
        from .web import build_server
        from .opcua import OPCUAServer

        print("campo-controller: firmware", version.label(), "simulated" if self.sim else "")
        asyncio.create_task(self.leds.run())  # running light while starting
        forced = ""
        if file_exists(config.PORTAL_FLAG):
            try:
                with open(config.PORTAL_FLAG) as f:
                    forced = f.read().strip()
            except OSError:
                pass
            if forced != "factory_reset":
                forced = "button"
            remove(config.PORTAL_FLAG)
        elif self.io.button():
            forced = "button"  # held while powering up

        lan = await self.wifi.start_lan()
        if lan:
            self._sync_time()
        if forced:
            self.enter_portal(forced)
        elif not self.cfg["wifi"]["ssid"]:
            if not lan:
                self.enter_portal("not_configured")
        elif not await self.connect_sta():
            if lan:
                self.wifi.mode = "off"  # stay reachable over Ethernet
            else:
                self.enter_portal("connect_failed")

        self._samples = self.io.inputs()
        self.metrics.sample([s for _, s in self._samples])
        http = build_server(self)
        await http.start(self.cfg["http_port"])
        self.opcua = OPCUAServer(self)
        await self.opcua.start(self.cfg["opcua_port"])
        await self.start_services()

        asyncio.create_task(self.button_task())
        asyncio.create_task(self.watchdog_task())
        asyncio.create_task(self.io_task())
        self.start_wdt()
        self.leds.starting = False
        while True:
            await asyncio.sleep(3600)

    async def start_services(self):
        mb = self.cfg["modbus"]
        if mb["tcp"]:
            try:
                self.modbus_tcp = ModbusTCP(self.modbus, mb["unit"])
                await self.modbus_tcp.start(mb["port"])
            except Exception as e:
                print("modbus: tcp failed:", e)
        if mb["rtu"] and not self.sim:
            self.modbus_rtu = ModbusRTU(self.modbus, mb)
            asyncio.create_task(self.modbus_rtu.run())
        self.mqtt.restart()
        self.ble.start()
        self.expansions.detect()
        if self.expansions.items:
            asyncio.create_task(self.expansions.keepalive())

    def start_wdt(self):
        if self.sim or not self.cfg["watchdog"]:
            return
        try:
            from machine import WDT

            self.wdt = WDT(timeout=WDT_MS)
            print("watchdog: on (%d s)" % (WDT_MS // 1000))
        except Exception as e:
            print("watchdog: unavailable:", e)

    async def io_task(self):
        """Sample the inputs: counters, rules, MQTT/BLE updates, history."""
        last_sec = last_hist = last_save = ticks_ms()
        ble_dirty = False
        self.metrics.record(unix_time(), [v for v, _ in self._samples], self.io.relays, [s for _, s in self._samples])
        while True:
            await asyncio.sleep(SAMPLE_MS / 1000)
            if self.wdt:
                self.wdt.feed()
            prev = self._samples
            cur = self.io.inputs()
            self._samples = cur
            for i in self.metrics.sample([s for _, s in cur]):
                self.mqtt.notify("counter:%d" % i)
            for i in range(NUM_INPUTS):
                if cur[i][1] != prev[i][1]:
                    self.mqtt.notify("input:%d" % i)
                    ble_dirty = True
            self.auto.on_inputs(cur)
            now = ticks_ms()
            if ticks_diff(now, last_sec) >= 1000:
                last_sec = now
                self.auto.tick()
                if ble_dirty or self.ble.conns:
                    self.ble.update(relays=False)
                    ble_dirty = False
            if ticks_diff(now, last_hist) >= self.metrics.step * 1000:
                last_hist = now
                self.metrics.record(unix_time(), [v for v, _ in cur], self.io.relays, [s for _, s in cur])
            mins = self.cfg["counter_save_minutes"]
            if mins and ticks_diff(now, last_save) >= mins * 60000:
                last_save = now
                self.metrics.save()
