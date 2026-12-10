# Modbus server: TCP (port 502) and RTU on the RS-485 port (Opta only), both
# exposing the same map (addresses are 0-based). With N outputs and M inputs
# (Opta: N=4, M=8; GIGA: N=12, M=12, see boards.modbus_map):
#
#   Coils             0..N-1        outputs 1..N (read/write)
#   Discrete inputs   0..M-1        inputs 1..M (state), M = the button
#   Input registers   0..M-1        input voltage in mV
#                     M..3M-1       pulse counters 1..M, 32 bit (high word first)
#                     3M, 3M+1      uptime in seconds, 32 bit
#   Holding registers 0             outputs as a bitmask (bit 0 = output 1, read/write)
import struct

from .compat import asyncio, ticks_ms, ticks_diff
from .hw import NUM_RELAYS, NUM_INPUTS

ILLEGAL_FUNCTION = 1
ILLEGAL_ADDRESS = 2
ILLEGAL_VALUE = 3


class ModbusError(Exception):
    pass


def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def _bits(values):
    out = bytearray((len(values) + 7) // 8)
    for i, v in enumerate(values):
        if v:
            out[i // 8] |= 1 << (i % 8)
    return bytes(out)


class ModbusMap:
    def __init__(self, app):
        self.app = app
        self.requests = 0

    # ---- data -------------------------------------------------------
    def _coils(self):
        return [self.app.io.get_relay(i) for i in range(NUM_RELAYS)]

    def _discrete(self):
        return [s for (_, s) in self.app.inputs_cache()] + [self.app.io.button()]

    def _input_regs(self):
        regs = [min(65535, int(v * 1000)) for (v, _) in self.app.inputs_cache()]
        for c in self.app.metrics.counts:
            c &= 0xFFFFFFFF
            regs += [c >> 16, c & 0xFFFF]
        up = self.app.uptime() & 0xFFFFFFFF
        regs += [up >> 16, up & 0xFFFF]
        return regs

    def _holding(self):
        mask = 0
        for i in range(NUM_RELAYS):
            if self.app.io.get_relay(i):
                mask |= 1 << i
        return [mask]

    def _set_relays_mask(self, mask):
        for i in range(NUM_RELAYS):
            self.app.set_relay(i, bool(mask & (1 << i)), "modbus")

    # ---- PDU --------------------------------------------------------
    def handle(self, pdu):
        """Process a request PDU (function code + data); returns the response PDU."""
        self.requests += 1
        fc = pdu[0]
        try:
            return bytes([fc]) + self._dispatch(fc, pdu[1:])
        except ModbusError as e:
            return bytes([fc | 0x80, e.args[0]])
        except Exception as e:
            print("modbus: error:", repr(e))
            return bytes([fc | 0x80, 4])  # server device failure

    @staticmethod
    def _range(data, table, limit):
        if len(data) < 4:
            raise ModbusError(ILLEGAL_VALUE)
        addr, count = struct.unpack(">HH", data[:4])
        if not 1 <= count <= limit:
            raise ModbusError(ILLEGAL_VALUE)
        if addr + count > len(table):
            raise ModbusError(ILLEGAL_ADDRESS)
        return table[addr : addr + count]

    def _dispatch(self, fc, data):
        if fc in (1, 2):
            vals = self._range(data, self._coils() if fc == 1 else self._discrete(), 2000)
            b = _bits(vals)
            return bytes([len(b)]) + b
        if fc in (3, 4):
            vals = self._range(data, self._holding() if fc == 3 else self._input_regs(), 125)
            return bytes([len(vals) * 2]) + struct.pack(">%dH" % len(vals), *vals)
        if fc == 5:  # write single coil
            addr, value = struct.unpack(">HH", data[:4])
            if addr >= NUM_RELAYS:
                raise ModbusError(ILLEGAL_ADDRESS)
            if value not in (0, 0xFF00):
                raise ModbusError(ILLEGAL_VALUE)
            self.app.set_relay(addr, value == 0xFF00, "modbus")
            return data[:4]
        if fc == 6:  # write single register
            addr, value = struct.unpack(">HH", data[:4])
            if addr != 0:
                raise ModbusError(ILLEGAL_ADDRESS)
            self._set_relays_mask(value)
            return data[:4]
        if fc == 15:  # write multiple coils
            addr, count, nbytes = struct.unpack(">HHB", data[:5])
            if addr + count > NUM_RELAYS or count < 1:
                raise ModbusError(ILLEGAL_ADDRESS)
            bits = data[5 : 5 + nbytes]
            for k in range(count):
                self.app.set_relay(addr + k, bool(bits[k // 8] & (1 << (k % 8))), "modbus")
            return data[:4]
        if fc == 16:  # write multiple registers
            addr, count, nbytes = struct.unpack(">HHB", data[:5])
            if addr != 0 or count != 1:
                raise ModbusError(ILLEGAL_ADDRESS)
            self._set_relays_mask(struct.unpack(">H", data[5:7])[0])
            return data[:4]
        raise ModbusError(ILLEGAL_FUNCTION)


class ModbusTCP:
    def __init__(self, mbmap, unit):
        self.map = mbmap
        self.unit = unit
        self.clients = 0

    async def _client(self, r, w):
        self.clients += 1
        try:
            while True:
                head = await r.readexactly(7)
                tid, proto, length, unit = struct.unpack(">HHHB", head)
                if length < 2 or length > 260:
                    break
                pdu = await r.readexactly(length - 1)
                if proto != 0:
                    continue
                res = self.map.handle(pdu)
                w.write(struct.pack(">HHHB", tid, 0, len(res) + 1, unit) + res)
                await w.drain()
        except Exception:
            pass
        finally:
            self.clients -= 1
            try:
                w.close()
                await w.wait_closed()
            except Exception:
                pass

    async def start(self, port):
        await asyncio.start_server(self._client, "0.0.0.0", port, backlog=4)
        print("modbus: tcp on port", port)


class ModbusRTU:
    """RTU server on the board's RS-485 port (Opta: UART3, DE = PB14, /RE = PB13)."""

    def __init__(self, mbmap, cfg):
        self.map = mbmap
        self.unit = cfg["unit"]
        self.baud = cfg["baud"]
        self.parity = {"N": None, "E": 0, "O": 1}.get(cfg["parity"], 0)
        self.frames = 0
        self.uart = None

    def _open(self):
        from machine import UART, Pin
        from .boards import BOARD

        rs = BOARD.RS485
        if rs is None:
            raise OSError("%s has no RS-485 port" % BOARD.MODEL)
        self.de = Pin(rs["de"], Pin.OUT, value=0)
        self.re = Pin(rs["re"], Pin.OUT, value=0)  # receiver always on
        self.uart = UART(rs["uart"], self.baud, bits=8, parity=self.parity, stop=1, timeout=0, rxbuf=512)
        # Silent interval between frames: 3.5 chars (min 1.75 ms above 19200 baud).
        self.gap = max(2, 38500 // self.baud) if self.baud <= 19200 else 2

    def _send(self, frame):
        self.de.value(1)
        self.uart.write(frame)
        try:
            while not self.uart.txdone():
                pass
        except AttributeError:
            import time

            time.sleep_us(len(frame) * 11 * 1000000 // self.baud + 200)
        self.de.value(0)

    async def run(self):
        try:
            self._open()
        except Exception as e:
            print("modbus: rs485 unavailable:", e)
            return
        print("modbus: rtu on rs485, %d baud, unit %d" % (self.baud, self.unit))
        buf = bytearray()
        last = ticks_ms()
        while True:
            n = self.uart.any()
            if n:
                buf += self.uart.read(n)
                last = ticks_ms()
            elif buf and ticks_diff(ticks_ms(), last) >= self.gap:
                self._frame(bytes(buf))
                buf = bytearray()
            await asyncio.sleep_ms(1) if hasattr(asyncio, "sleep_ms") else await asyncio.sleep(0.001)

    def _frame(self, frame):
        if len(frame) < 4 or crc16(frame) != 0:  # CRC over frame incl. CRC is 0
            return
        unit = frame[0]
        if unit not in (self.unit, 0):
            return
        self.frames += 1
        res = self.map.handle(frame[1:-2])
        if unit == 0:  # broadcast: no reply
            return
        out = bytes([unit]) + res
        c = crc16(out)
        self._send(out + bytes([c & 0xFF, c >> 8]))
