# Small asyncio MQTT 3.1.1 client (QoS 0) publishing the board's I/O, with
# Home Assistant MQTT discovery.
#
#   <base>/status                    online / offline (retained, last will)
#   <base>/relay/<n>                 ON / OFF (retained)
#   <base>/relay/<n>/set             <- ON / OFF / TOGGLE
#   (on boards whose outputs are not relays, e.g. the GIGA: <base>/output/<n>)
#   <base>/input/<n>                 ON / OFF (retained)
#   <base>/input/<n>/voltage         volts
#   <base>/input/<n>/count           pulse counter (scaled)
#
# <base> is <prefix>/<hostname>.
import json
import struct

from .compat import asyncio, ticks_ms, ticks_diff
from .hw import NUM_RELAYS, NUM_INPUTS
from .boards import BOARD, output_word

OUT = output_word(BOARD)  # topic word for outputs: "relay" (Opta) or "output" (GIGA)


def _str(s):
    b = s.encode() if isinstance(s, str) else s
    return struct.pack(">H", len(b)) + b


def _packet(kind, body):
    n = len(body)
    head = bytearray([kind])
    while True:
        b = n & 0x7F
        n >>= 7
        head.append(b | 0x80 if n else b)
        if not n:
            break
    return bytes(head) + body


class MQTT:
    def __init__(self, app):
        self.app = app
        self.connected = False
        self.last_error = ""
        self.published = 0
        self._w = None
        self._dirty = set()
        self._task = None

    @property
    def cfg(self):
        return self.app.cfg["mqtt"]

    @property
    def base(self):
        return "%s/%s" % (self.cfg["prefix"].strip("/") or "campo", self.app.cfg["hostname"])

    def status(self):
        return {
            "enabled": self.cfg["enabled"],
            "connected": self.connected,
            "broker": "%s:%d" % (self.cfg["host"], self.cfg["port"]) if self.cfg["host"] else "",
            "base_topic": self.base,
            "published": self.published,
            "last_error": self.last_error,
        }

    def notify(self, what):
        """Mark something as changed ('relay:<i>', 'input:<i>', 'counter:<i>')."""
        if self.connected:
            self._dirty.add(what)

    def restart(self):
        if self._task:
            self._task.cancel()
            self._task = None
        self._close()
        if self.cfg["enabled"] and self.cfg["host"]:
            self._task = asyncio.create_task(self.run())

    # ---- wire -------------------------------------------------------
    async def _send(self, data):
        self._w.write(data)
        await self._w.drain()

    async def publish(self, topic, payload, retain=False):
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload)
        elif not isinstance(payload, (str, bytes)):
            payload = str(payload)
        if isinstance(payload, str):
            payload = payload.encode()
        await self._send(_packet(0x31 if retain else 0x30, _str(topic) + payload))
        self.published += 1

    async def _read_packet(self, r):
        kind = (await r.readexactly(1))[0]
        n, shift = 0, 0
        while True:
            b = (await r.readexactly(1))[0]
            n |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        body = await r.readexactly(n) if n else b""
        return kind, body

    def _close(self):
        self.connected = False
        if self._w:
            try:
                self._w.close()
            except Exception:
                pass
            self._w = None

    # ---- session ----------------------------------------------------
    async def _session(self):
        c = self.cfg
        r, w = await asyncio.open_connection(c["host"], c["port"])
        self._w = w
        flags = 0x02 | 0x04 | 0x20  # clean session, will flag, will retain (QoS 0)
        payload = _str("campo-controller-" + self.app.uid) + _str(self.base + "/status") + _str("offline")
        if c["user"]:
            flags |= 0x80
            payload += _str(c["user"])
            if c["password"]:
                flags |= 0x40
                payload += _str(c["password"])
        keepalive = 60
        await self._send(_packet(0x10, _str("MQTT") + bytes([4, flags]) + struct.pack(">H", keepalive) + payload))
        kind, body = await asyncio.wait_for(self._read_packet(r), 10)
        if kind != 0x20 or len(body) < 2 or body[1] != 0:
            raise OSError("broker refused connection (code %d)" % (body[1] if len(body) > 1 else -1))
        self.connected = True
        self.last_error = ""
        print("mqtt: connected to", c["host"])
        topic = self.base + "/" + OUT + "/+/set"
        await self._send(_packet(0x82, struct.pack(">H", 1) + _str(topic) + b"\x00"))
        await self.publish(self.base + "/status", "online", True)
        if c["discovery"]:
            await self._discovery()
        await self._publish_all()

        reader = asyncio.create_task(self._reader(r))
        last_full = last_ping = ticks_ms()
        try:
            while self.connected:
                await asyncio.sleep(0.2)
                if self._dirty:
                    dirty, self._dirty = self._dirty, set()
                    for d in dirty:
                        await self._publish_item(d)
                if ticks_diff(ticks_ms(), last_full) > c["interval"] * 1000:
                    last_full = ticks_ms()
                    await self._publish_all()
                if ticks_diff(ticks_ms(), last_ping) > keepalive * 500:
                    last_ping = ticks_ms()
                    await self._send(b"\xc0\x00")
        finally:
            reader.cancel()

    async def _reader(self, r):
        try:
            while True:
                kind, body = await self._read_packet(r)
                if kind & 0xF0 == 0x30:
                    n = struct.unpack(">H", body[:2])[0]
                    topic = body[2 : 2 + n].decode()
                    if kind & 0x06:  # QoS > 0 has a packet id
                        n += 2
                    self._on_message(topic, body[2 + n :].decode().strip())
        except Exception as e:
            if self.connected:
                self.last_error = "connection lost: %r" % e
            self.connected = False

    def _on_message(self, topic, payload):
        parts = topic[len(self.base) + 1 :].split("/")
        if len(parts) == 3 and parts[0] == OUT and parts[2] == "set":
            try:
                i = int(parts[1]) - 1
            except ValueError:
                return
            if 0 <= i < NUM_RELAYS:
                p = payload.upper()
                if p == "TOGGLE":
                    state = not self.app.io.get_relay(i)
                elif p in ("ON", "1", "TRUE"):
                    state = True
                elif p in ("OFF", "0", "FALSE"):
                    state = False
                else:
                    return
                self.app.set_relay(i, state, "mqtt")
                self._dirty.add("relay:%d" % i)

    async def _publish_item(self, d):
        kind, _, i = d.partition(":")
        i = int(i)
        b = self.base
        if kind == "relay":
            await self.publish("%s/%s/%d" % (b, OUT, i + 1), "ON" if self.app.io.get_relay(i) else "OFF", True)
        elif kind == "input":
            v, s = self.app.inputs_cache()[i]
            await self.publish("%s/input/%d" % (b, i + 1), "ON" if s else "OFF", True)
            await self.publish("%s/input/%d/voltage" % (b, i + 1), "%.2f" % v)
        elif kind == "counter":
            await self.publish("%s/input/%d/count" % (b, i + 1), self.app.metrics.counter(i)["value"], True)

    async def _publish_all(self):
        for i in range(NUM_RELAYS):
            await self._publish_item("relay:%d" % i)
        for i in range(NUM_INPUTS):
            await self._publish_item("input:%d" % i)
            await self._publish_item("counter:%d" % i)

    async def _discovery(self):
        app = self.app
        uid = "campo_controller_" + app.uid
        dev = {
            "identifiers": [uid],
            "name": app.cfg["hostname"],
            "manufacturer": "Campo Alegro Land Automation",
            "model": "Campo Controller (%s)" % BOARD.MODEL,
            "sw_version": app.version,
        }
        avail = self.base + "/status"
        for i in range(NUM_RELAYS):
            await self.publish(
                "homeassistant/switch/%s/%s%d/config" % (uid, OUT, i + 1),
                {
                    "name": app.cfg["relay_names"][i],
                    "unique_id": "%s_%s%d" % (uid, OUT, i + 1),
                    "state_topic": "%s/%s/%d" % (self.base, OUT, i + 1),
                    "command_topic": "%s/%s/%d/set" % (self.base, OUT, i + 1),
                    "availability_topic": avail,
                    "device": dev,
                },
                True,
            )
        for i in range(NUM_INPUTS):
            name = app.cfg["input_names"][i]
            common = {"availability_topic": avail, "device": {"identifiers": [uid]}}
            for comp, key, extra in (
                ("binary_sensor", "input", {"name": name, "state_topic": "%s/input/%d" % (self.base, i + 1)}),
                (
                    "sensor",
                    "voltage",
                    {
                        "name": name + " voltage",
                        "state_topic": "%s/input/%d/voltage" % (self.base, i + 1),
                        "unit_of_measurement": "V",
                        "device_class": "voltage",
                        "state_class": "measurement",
                    },
                ),
                (
                    "sensor",
                    "count",
                    {
                        "name": name + " count",
                        "state_topic": "%s/input/%d/count" % (self.base, i + 1),
                        "state_class": "total_increasing",
                        "unit_of_measurement": app.cfg["counter_unit"][i] or None,
                    },
                ),
            ):
                cfg = dict(common)
                cfg.update(extra)
                if cfg.get("unit_of_measurement") is None:
                    cfg.pop("unit_of_measurement", None)
                cfg["unique_id"] = "%s_in%d_%s" % (uid, i + 1, key)
                await self.publish("homeassistant/%s/%s/in%d_%s/config" % (comp, uid, i + 1, key), cfg, True)

    async def run(self):
        delay = 2
        while True:
            try:
                await self._session()
                delay = 2
            except asyncio.CancelledError:
                self._close()
                raise
            except Exception as e:
                self.last_error = str(e) or repr(e)
                print("mqtt:", self.last_error)
            self._close()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
