# WiFi station / access-point management for the CYW43 radio (Opta WiFi
# and GIGA R1 WiFi both use the Murata 1DX module), plus Ethernet.
# Without a `network` module (emulator) everything is simulated.
from .compat import asyncio, ticks_ms, ticks_diff, getenv
from .boards import BOARD

try:
    import network

    REAL = True
except ImportError:
    REAL = False

AP_IP = "192.168.4.1"
REJOIN_MS = 3000  # re-issue the join when it has stopped for this long


def _ip(iface):
    try:
        return iface.ifconfig()[0]
    except Exception:
        try:
            return iface.ipconfig("addr4")[0]
        except Exception:
            return "0.0.0.0"


class WiFi:
    def __init__(self, cfg, uid):
        self.cfg = cfg
        self.sim = not REAL
        self.mode = "off"  # off | connecting | sta | portal
        self.last_error = ""
        self.scan_cache = []
        self.default_ap_ssid = "CampoController-" + uid[-4:].upper()
        self.ap_ssid = cfg["ap"]["ssid"] or self.default_ap_ssid
        self.sta = self.ap = self.lan = None
        # The emulator can pretend a cable is plugged in (CAMPO_SIM_ETHERNET=1).
        self.sim_lan = getenv("CAMPO_SIM_ETHERNET", "") == "1"
        if REAL:
            try:
                network.hostname(cfg["hostname"])
            except Exception:
                pass
            self.sta = network.WLAN(network.STA_IF)
            self.ap = network.WLAN(network.AP_IF)

    # ---- ethernet ---------------------------------------------------
    async def start_lan(self, wait_s=6):
        """Bring up Ethernet with DHCP; True if it got an address."""
        if not BOARD.ETHERNET or not self.cfg["ethernet"]:
            return False
        if self.sim:
            return self.sim_lan
        try:
            self.lan = network.LAN()
            self.lan.active(True)
        except Exception as e:
            print("eth: unavailable:", e)
            self.lan = None
            return False
        t0 = ticks_ms()
        while ticks_diff(ticks_ms(), t0) < wait_s * 1000:
            if self.lan_up():
                print("eth: up, ip", _ip(self.lan))
                return True
            await asyncio.sleep(0.25)
        print("eth: no link/address (yet)")
        return False

    def lan_up(self):
        if self.sim:
            return BOARD.ETHERNET and self.sim_lan and self.cfg["ethernet"]
        if self.lan is None:
            return False
        try:
            return self.lan.isconnected() and _ip(self.lan) not in ("0.0.0.0", "")
        except Exception:
            return False

    def lan_ip(self):
        if self.sim:
            return "127.0.0.1" if self.lan_up() else "0.0.0.0"
        return _ip(self.lan) if self.lan_up() else "0.0.0.0"

    def online(self):
        return self.lan_up() or (self.mode == "sta" and self.sta_connected())

    # ---- station ----------------------------------------------------
    async def connect(self, ssid, password, timeout_s):
        self.mode = "connecting"
        self.last_error = ""
        if self.sim:
            await asyncio.sleep(0.2)
            if ssid.startswith("bad"):  # lets tests exercise the failure path
                self.last_error = "Could not join '%s'" % ssid
                return False
            self.mode = "sta"
            return True
        self.ap.active(False)
        self.sta.active(True)
        try:
            self.sta.config(hostname=self.cfg["hostname"])
        except Exception:
            pass
        if self.sta.status() != 0:
            self.sta.disconnect()  # only when there is something to leave
        self.sta.connect(ssid, password)
        t0 = ticks_ms()
        idle = None  # since when the join has stopped (link down / failed)
        while ticks_diff(ticks_ms(), t0) < timeout_s * 1000:
            if self.sta.isconnected():
                self.mode = "sta"
                return True
            st = self.sta.status()
            if st in (-2, -3) or (isinstance(st, int) and st < 0 and st != -1):
                break  # no AP found / wrong password: give up early
            # After an unclean restart the access point may reject the first
            # attempt (link failed or dropped back to down). Ask again after
            # a short pause instead of waiting out the whole timeout.
            if st in (0, -1):
                if idle is None:
                    idle = ticks_ms()
                elif ticks_diff(ticks_ms(), idle) > REJOIN_MS:
                    print("wifi: join stopped (status %s), asking again" % st)
                    self.sta.connect(ssid, password)
                    idle = None
            else:
                idle = None
            await asyncio.sleep(0.25)
        self.sta.disconnect()
        self.sta.active(False)
        self.last_error = "Could not join '%s' (status %s)" % (ssid, self.sta.status())
        return False

    def sta_connected(self):
        if self.sim:
            return self.mode == "sta"
        return self.sta.isconnected()

    # ---- access point -----------------------------------------------
    def scan(self):
        """Scan for networks. Works best before the AP is started."""
        if self.sim:
            self.scan_cache = [
                {"ssid": "SimNet", "rssi": -48, "secure": True, "channel": 6},
                {"ssid": "Workshop", "rssi": -67, "secure": True, "channel": 1},
                {"ssid": "Guest", "rssi": -80, "secure": False, "channel": 11},
            ]
            return self.scan_cache
        self.sta.active(True)
        seen = {}
        try:
            for ssid, _bssid, ch, rssi, sec, _hidden in self.sta.scan():
                name = ssid.decode("utf-8", "ignore") if isinstance(ssid, bytes) else ssid
                if not name:
                    continue
                if name not in seen or seen[name]["rssi"] < rssi:
                    seen[name] = {"ssid": name, "rssi": rssi, "secure": sec != 0, "channel": ch}
        except Exception as e:
            print("wifi: scan failed:", e)
        nets = sorted(seen.values(), key=lambda n: -n["rssi"])
        if nets or not self.scan_cache:
            self.scan_cache = nets
        return self.scan_cache

    def start_ap(self):
        self.mode = "portal"
        if self.sim:
            return AP_IP
        self.sta.disconnect()
        pw = self.cfg["ap"]["password"]
        if pw:
            self.ap.config(ssid=self.ap_ssid, key=pw)
        else:
            self.ap.config(ssid=self.ap_ssid, security=0)
        self.ap.active(True)
        for _ in range(50):
            if self.ap.active():
                break
        return _ip(self.ap) or AP_IP

    def stop_ap(self):
        if not self.sim:
            self.ap.active(False)

    # ---- info -------------------------------------------------------
    def ip(self):
        if self.mode == "portal":
            return AP_IP if self.sim else _ip(self.ap)
        if self.lan_up():
            return self.lan_ip()
        if self.sim:
            return "127.0.0.1" if self.mode == "sta" else "0.0.0.0"
        return _ip(self.sta)

    def status(self):
        st = {
            "mode": self.mode,
            "ip": self.ip(),
            "hostname": self.cfg["hostname"],
            "ssid": self.cfg["wifi"]["ssid"] if self.mode != "portal" else self.ap_ssid,
            "rssi": None,
            "last_error": self.last_error,
        }
        if BOARD.ETHERNET:  # boards without a port don't report one
            st["ethernet"] = {"enabled": self.cfg["ethernet"], "link": self.lan_up(), "ip": self.lan_ip()}
        if self.mode == "sta":
            if self.sim:
                st["rssi"] = -48
            else:
                try:
                    st["rssi"] = self.sta.status("rssi")
                except Exception:
                    pass
        return st
