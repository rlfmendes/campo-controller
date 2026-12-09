# Opta expansion modules (Digital D1608E/S, Analog A0602) on the AUX bus,
# through Arduino's `opta` library. Detected once at boot.
from .compat import asyncio


class Expansions:
    def __init__(self, app):
        self.app = app
        self.items = []
        self.state = {}  # index -> last read values
        self.error = ""

    def detect(self):
        from .boards import BOARD

        if self.app.sim or not BOARD.EXPANSIONS:
            return
        try:
            import opta

            self.bus = opta.Opta(bus_id=3)
            self.items = self.bus.enum_devices()
            print("expansions:", ", ".join("%s@0x%02X" % (e.name, e.addr) for e in self.items) or "none")
        except Exception as e:
            self.items = []
            self.error = str(e)  # "No expansions detected on the bus" is the normal case

    def _read(self, k):
        e = self.items[k]
        out = {"id": k + 1, "type": e.type, "name": e.name, "address": e.addr}
        try:
            if e.type == "digital":
                out["inputs"] = e.digital()  # 16-bit mask
                out["outputs"] = self.state.get(k, 0)
            else:
                out["raw"] = list(e.analog())  # raw ADC of the 8 channels
        except Exception as ex:
            out["error"] = str(ex)
        return out

    def list(self):
        return [self._read(k) for k in range(len(self.items))]

    def set_digital(self, k, mask):
        e = self.items[k]
        if e.type != "digital":
            raise ValueError("expansion %d has no digital outputs" % (k + 1))
        e.digital(pins=int(mask) & 0xFF)
        self.state[k] = int(mask) & 0xFF
        return self.state[k]

    async def keepalive(self):
        """Digital outputs revert after the expansion's watchdog; refresh them."""
        while True:
            await asyncio.sleep(5)
            for k, mask in self.state.items():
                try:
                    self.items[k].digital(pins=mask)
                except Exception:
                    pass
