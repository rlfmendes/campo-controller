# Bluetooth LE GATT service, so a phone can read the inputs, switch the
# relays and set up WiFi without joining the portal network.
#
# Service      6f700000-0c5a-4b3e-9e15-0a1c5a1e0001
#   relays     ...0002  read/write/notify  outputs bitmask, bit n = output n+1
#                                          (1 byte on the Opta, 2 on the GIGA; LE)
#   inputs     ...0003  read/notify        M x uint16 mV (LE) + state bitmask
#                                          (M = 8 + 1 byte on the Opta, 12 + 2 bytes on the GIGA)
#   wifi       ...0004  write              JSON {"ssid": "...", "password": "..."}
#   auth       ...0005  write              the REST API key (when one is set)
#   info       ...0006  read               JSON {name, ip, version, board, outputs, inputs}
#
# When an API key is configured, writes are refused until the client has
# written the key to the auth characteristic on this connection.
import json
import struct

from .compat import asyncio
from .hw import NUM_RELAYS, NUM_INPUTS
from .boards import BOARD

_IRQ_CENTRAL_CONNECT = 1
_IRQ_CENTRAL_DISCONNECT = 2
_IRQ_GATTS_WRITE = 3

_F_READ = 0x02
_F_WRITE = 0x08
_F_NOTIFY = 0x10


def _le(value, n):
    """value as n little-endian bytes."""
    return bytes((value >> (8 * k)) & 0xFF for k in range(n))


def _uuid(n):
    import bluetooth

    return bluetooth.UUID("6f70%04x-0c5a-4b3e-9e15-0a1c5a1e0001" % n)


def _adv(name):
    import bluetooth

    payload = bytearray(b"\x02\x01\x06")  # general discoverable, BR/EDR not supported
    n = name.encode()[:20]
    payload += bytes([len(n) + 1, 0x09]) + n
    u = bytes(_uuid(0))
    payload += bytes([len(u) + 1, 0x07]) + u  # complete list of 128-bit UUIDs
    return payload if len(payload) <= 31 else payload[: 5 + len(n)]


class BLE:
    def __init__(self, app):
        self.app = app
        self.available = False
        self.active = False
        self.conns = {}  # conn handle -> authorised
        self.last_error = ""

    def status(self):
        return {
            "available": self.available,
            "enabled": self.app.cfg["ble"]["enabled"],
            "active": self.active,
            "connections": len(self.conns),
            "name": self.app.cfg["hostname"],
            "last_error": self.last_error,
        }

    def start(self):
        if not self.app.cfg["ble"]["enabled"]:
            return
        try:
            import bluetooth
        except ImportError:
            self.last_error = "no Bluetooth in this build"
            return
        try:
            self.available = True
            self.ble = bluetooth.BLE()
            self.ble.active(True)
            try:
                self.ble.config(gap_name=self.app.cfg["hostname"])
            except Exception:
                pass
            self.ble.irq(self._irq)
            svc = (
                _uuid(0),
                (
                    (_uuid(2), _F_READ | _F_WRITE | _F_NOTIFY),
                    (_uuid(3), _F_READ | _F_NOTIFY),
                    (_uuid(4), _F_WRITE),
                    (_uuid(5), _F_WRITE),
                    (_uuid(6), _F_READ),
                ),
            )
            ((self.h_relays, self.h_inputs, self.h_wifi, self.h_auth, self.h_info),) = self.ble.gatts_register_services((svc,))
            self.ble.gatts_set_buffer(self.h_wifi, 160)
            self.ble.gatts_set_buffer(self.h_auth, 64)
            self.ble.gatts_set_buffer(self.h_info, 160)
            # The GIGA's inputs value is 26 bytes: more than fits a notification
            # at the default MTU (20 bytes), so offer a larger one. Reads work
            # at any MTU.
            try:
                self.ble.config(mtu=128)
            except Exception:
                pass
            self.update_info()
            self.update()
            self._advertise()
            self.active = True
            print("ble: advertising as", self.app.cfg["hostname"])
        except Exception as e:
            self.last_error = str(e)
            print("ble: failed:", e)

    def _advertise(self):
        self.ble.gap_advertise(250_000, adv_data=_adv(self.app.cfg["hostname"]))

    # ---- values -----------------------------------------------------
    def _relay_value(self):
        m = 0
        for i in range(NUM_RELAYS):
            if self.app.io.get_relay(i):
                m |= 1 << i
        return _le(m, (NUM_RELAYS + 7) // 8)

    def _input_value(self):
        samples = self.app.inputs_cache()
        mask = 0
        for i, (_, s) in enumerate(samples):
            if s:
                mask |= 1 << i
        mv = struct.pack("<%dH" % NUM_INPUTS, *[min(65535, int(v * 1000)) for v, _ in samples])
        return mv + _le(mask, (NUM_INPUTS + 7) // 8)

    def update_info(self):
        if not self.active and not self.available:
            return
        info = {"name": self.app.cfg["hostname"], "ip": self.app.ip(), "version": self.app.version,
                "board": BOARD.NAME, "outputs": NUM_RELAYS, "inputs": NUM_INPUTS}
        self.ble.gatts_write(self.h_info, json.dumps(info).encode())

    def update(self, relays=True, inputs=True):
        if not self.available:
            return
        try:
            if relays:
                self.ble.gatts_write(self.h_relays, self._relay_value())
            if inputs:
                self.ble.gatts_write(self.h_inputs, self._input_value())
            for c in self.conns:
                if relays:
                    self.ble.gatts_notify(c, self.h_relays)
                if inputs:
                    self.ble.gatts_notify(c, self.h_inputs)
        except Exception as e:
            self.last_error = str(e)

    # ---- events -----------------------------------------------------
    def _irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            self.conns[data[0]] = not self.app.cfg["api_key"]
        elif event == _IRQ_CENTRAL_DISCONNECT:
            self.conns.pop(data[0], None)
            self._advertise()
        elif event == _IRQ_GATTS_WRITE:
            conn, handle = data[0], data[1]
            value = self.ble.gatts_read(handle)
            if handle == self.h_auth:
                self.conns[conn] = value.decode() == self.app.cfg["api_key"]
                return
            if not self.conns.get(conn):
                self.update(inputs=False)  # undo the client's write
                return
            if handle == self.h_relays and value:
                m = 0
                for k, b in enumerate(value[: (NUM_RELAYS + 7) // 8]):
                    m |= b << (8 * k)
                for i in range(NUM_RELAYS):
                    self.app.set_relay(i, bool(m & (1 << i)), "ble")
            elif handle == self.h_wifi:
                try:
                    w = json.loads(value)
                    if w.get("ssid"):
                        asyncio.create_task(self.app.apply_wifi(w["ssid"], w.get("password", "")))
                except Exception as e:
                    self.last_error = "bad wifi payload: %s" % e
