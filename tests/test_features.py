"""Counters, history, automation, Modbus TCP, MQTT and Ethernet in the emulator."""
import json
import socket
import struct
import threading
import time

import pytest


def set_inputs(device, volts):
    device.post("/api/sim/inputs", {"voltages": volts})


def relay(device, n):
    return device.get("/api/outputs/%d" % n)[1]["state"]


# ---- counters & history --------------------------------------------------
def test_pulse_counter(device):
    for _ in range(3):
        set_inputs(device, [24.0])
        time.sleep(0.25)
        set_inputs(device, [0.0])
        time.sleep(0.25)
    st, counters = device.get("/api/counters")
    assert counters[0]["count"] == 3 and counters[1]["count"] == 0
    device.put("/api/config", {"counter_scale": [0.2] + [1.0] * 7, "counter_unit": ["mm"] + [""] * 7})
    c = device.get("/api/io")[1]["counters"][0]
    assert c == {"count": 3, "value": 0.6, "unit": "mm"}
    assert device.put("/api/counters/1", {"count": 10})[1]["count"] == 10
    assert device.post("/api/counters/reset", {})[1][0]["count"] == 0


def test_history(device):
    set_inputs(device, [3.3])
    time.sleep(2.5)
    st, h = device.get("/api/history")
    assert st == 200 and h["step"] == 1
    assert len(h["t"]) >= 2 and len(h["voltages"]) == 8
    assert h["voltages"][0][-1] == pytest.approx(3.3, abs=0.01)


# ---- automation ------------------------------------------------------------
def test_rule_follow_and_invert(device):
    st, rules = device.put(
        "/api/rules",
        [{"input": 1, "relay": 2, "mode": "follow"}, {"input": 2, "relay": 3, "mode": "invert", "threshold": 12}],
    )
    assert st == 200 and len(rules) == 2
    set_inputs(device, [24.0, 13.0])
    assert device.wait_for(lambda: relay(device, 2) and not relay(device, 3), 3)
    set_inputs(device, [0.0, 11.0])
    assert device.wait_for(lambda: not relay(device, 2) and relay(device, 3), 3)


def test_rule_toggle_and_pulse(device):
    device.put(
        "/api/rules",
        [{"input": 3, "relay": 1, "mode": "toggle"}, {"input": 4, "relay": 4, "mode": "pulse", "seconds": 0.6}],
    )
    set_inputs(device, [0, 0, 24.0, 24.0])
    assert device.wait_for(lambda: relay(device, 1) and relay(device, 4), 3)
    set_inputs(device, [0, 0, 0, 0])
    assert device.wait_for(lambda: not relay(device, 4), 3)  # pulse ended
    assert relay(device, 1)  # toggle keeps its state
    set_inputs(device, [0, 0, 24.0, 0])
    assert device.wait_for(lambda: not relay(device, 1), 3)


def test_rule_validation(device):
    assert device.put("/api/rules", [{"input": 9, "relay": 1}])[0] == 400
    assert device.put("/api/rules", [{"input": 1, "relay": 1, "mode": "explode"}])[0] == 400
    assert device.put("/api/schedules", [{"relay": 5, "on": "06:00", "off": "07:00"}])[0] == 400


def test_schedule_switches_relay(device):
    st, auto = device.get("/api/automation")
    assert auto["clock_set"] is True
    h, m = map(int, auto["time"].split(":"))
    start = "%02d:%02d" % (h, m)
    end = "%02d:%02d" % divmod((h * 60 + m + 2) % 1440, 60)
    st, sched = device.put("/api/schedules", [{"relay": 3, "on": start, "off": end}])
    assert st == 200 and sched[0]["on"] == start
    assert device.wait_for(lambda: relay(device, 3), 4)
    assert "schedule 1" in device.get("/api/automation")[1]["last_action"]


# ---- Modbus TCP -----------------------------------------------------------
class Modbus:
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), 3)
        self.tid = 0

    def call(self, pdu):
        self.tid += 1
        self.s.sendall(struct.pack(">HHHB", self.tid, 0, len(pdu) + 1, 1) + pdu)
        head = self.s.recv(7)
        tid, _, length, _ = struct.unpack(">HHHB", head)
        assert tid == self.tid
        data = b""
        while len(data) < length - 1:
            data += self.s.recv(256)
        return data


def test_modbus_tcp(device):
    mb = Modbus(device.modbus_port)
    # write coil 2 (relay 3) on
    assert mb.call(struct.pack(">BHH", 5, 2, 0xFF00)) == struct.pack(">BHH", 5, 2, 0xFF00)
    assert relay(device, 3)
    # read coils 0..3
    assert mb.call(struct.pack(">BHH", 1, 0, 4)) == bytes([1, 1, 0b0100])
    # holding register 0 = relay bitmask; write 0b1001
    mb.call(struct.pack(">BHH", 6, 0, 0b1001))
    assert relay(device, 1) and relay(device, 4) and not relay(device, 3)
    assert mb.call(struct.pack(">BHH", 3, 0, 1)) == bytes([3, 2, 0, 0b1001])
    # input registers: voltage in mV
    set_inputs(device, [0, 12.5])
    time.sleep(0.2)
    res = mb.call(struct.pack(">BHH", 4, 0, 8))
    assert res[:2] == bytes([4, 16]) and struct.unpack(">8H", res[2:])[1] == 12500
    # discrete inputs
    res = mb.call(struct.pack(">BHH", 2, 0, 9))
    assert res == bytes([2, 2, 0b10, 0])
    # errors: bad address, bad function
    assert mb.call(struct.pack(">BHH", 1, 3, 4)) == bytes([0x81, 2])
    assert mb.call(bytes([0x2B, 0, 0])) == bytes([0xAB, 1])
    # write multiple coils 0..3 = 0b0110
    mb.call(struct.pack(">BHHBB", 15, 0, 4, 1, 0b0110))
    assert [relay(device, n) for n in (1, 2, 3, 4)] == [False, True, True, False]


# ---- MQTT -----------------------------------------------------------------
class FakeBroker:
    """Just enough MQTT 3.1.1 to accept one client and record its publishes."""

    def __init__(self):
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.messages = {}
        self.connect = None
        self.subs = []
        self.conn = None
        threading.Thread(target=self._run, daemon=True).start()

    def _read(self, n):
        out = b""
        while len(out) < n:
            chunk = self.conn.recv(n - len(out))
            if not chunk:
                raise EOFError
            out += chunk
        return out

    def _run(self):
        self.conn, _ = self.srv.accept()
        try:
            while True:
                kind = self._read(1)[0]
                n, shift = 0, 0
                while True:
                    b = self._read(1)[0]
                    n |= (b & 0x7F) << shift
                    shift += 7
                    if not b & 0x80:
                        break
                body = self._read(n) if n else b""
                t = kind & 0xF0
                if t == 0x10:
                    self.connect = body
                    self.conn.sendall(b"\x20\x02\x00\x00")
                elif t == 0x30:
                    ln = struct.unpack(">H", body[:2])[0]
                    self.messages[body[2 : 2 + ln].decode()] = body[2 + ln :].decode()
                elif t == 0x80:
                    pid = body[:2]
                    ln = struct.unpack(">H", body[2:4])[0]
                    self.subs.append(body[4 : 4 + ln].decode())
                    self.conn.sendall(b"\x90\x03" + pid + b"\x00")
                elif t == 0xC0:
                    self.conn.sendall(b"\xd0\x00")
        except (EOFError, OSError):
            pass

    def send(self, topic, payload):
        body = struct.pack(">H", len(topic)) + topic.encode() + payload.encode()
        self.conn.sendall(bytes([0x30, len(body)]) + body)


def test_mqtt_publish_subscribe_and_discovery(device_factory):
    broker = FakeBroker()
    dev = device_factory(
        hostname="opta-test",
        mqtt={"enabled": True, "host": "127.0.0.1", "port": broker.port, "prefix": "farm", "user": "u", "password": "p"},
    )
    base = "farm/opta-test"
    assert dev.wait_for(lambda: base + "/input/8/count" in broker.messages, 5), dev.output()
    assert broker.messages[base + "/status"] == "online"
    assert broker.messages[base + "/relay/1"] == "OFF"
    assert base + "/relay/+/set" in broker.subs
    assert b"\x00\x01u\x00\x01p" in broker.connect  # credentials
    disc = [t for t in broker.messages if t.startswith("homeassistant/")]
    assert len(disc) == 4 + 8 * 3
    sw = json.loads(broker.messages["homeassistant/switch/campo_controller_00000000sim0/relay1/config"])
    assert sw["command_topic"] == base + "/relay/1/set" and sw["device"]["model"] == "Campo Controller (Arduino Opta WiFi)"
    # command from the broker switches the relay and the new state is published
    broker.send(base + "/relay/2/set", "ON")
    assert dev.wait_for(lambda: relay(dev, 2), 3)
    assert dev.wait_for(lambda: broker.messages.get(base + "/relay/2") == "ON", 3)
    # local changes are published too
    dev.put("/api/outputs/4", {"state": True})
    assert dev.wait_for(lambda: broker.messages.get(base + "/relay/4") == "ON", 3)
    set_inputs(dev, [0, 0, 24.0])
    assert dev.wait_for(lambda: broker.messages.get(base + "/input/3") == "ON", 3)
    assert dev.wait_for(lambda: broker.messages.get(base + "/input/3/count") == "1.0", 3)
    st = dev.get("/api/services")[1]["mqtt"]
    assert st["connected"] is True and st["published"] > 30
    # password is never returned
    assert dev.get("/api/config")[1]["mqtt"]["password"] is True


def test_mqtt_unreachable_broker_is_reported(device_factory):
    dev = device_factory(mqtt={"enabled": True, "host": "127.0.0.1", "port": 1})
    assert dev.wait_for(lambda: dev.get("/api/services")[1]["mqtt"]["last_error"], 5)
    assert dev.get("/api/io")[0] == 200  # the rest keeps working


# ---- config / services ----------------------------------------------------
def test_services_and_restart_flag(device):
    st, svc = device.get("/api/services")
    assert svc["modbus"]["port"] == device.modbus_port
    assert svc["ble"]["available"] is False  # no radio in the emulator
    assert svc["watchdog"] is False
    st, out = device.put("/api/config", {"modbus": {"unit": 7}})
    assert st == 200 and out["restart_required"] is True
    assert device.put("/api/config", {"modbus": {"parity": "X"}})[0] == 400
    assert device.put("/api/config", {"mqtt": {"nope": 1}})[0] == 400
    assert device.put("/api/config", {"tz_offset": 60})[1]["restart_required"] is False
    assert device.get("/api/expansions")[1]["items"] == []


# ---- Ethernet ---------------------------------------------------------------
def test_ethernet_skips_portal(device_factory):
    dev = device_factory(_env={"CAMPO_SIM_ETHERNET": "1"}, wifi={"ssid": "", "password": ""})
    st, s = dev.get("/api/status")
    assert s["network"]["mode"] != "portal"
    assert s["network"]["ethernet"]["link"] is True
    assert dev.get("/", raw=True)[2].find(b"Campo Controller") >= 0


def test_ethernet_failed_wifi_stays_online(device_factory):
    dev = device_factory(_env={"CAMPO_SIM_ETHERNET": "1"}, wifi={"ssid": "badnet", "password": "x"})
    st, s = dev.get("/api/status")
    assert s["network"]["mode"] == "off" and s["network"]["ethernet"]["ip"] == "127.0.0.1"
