# Pulse counters on the inputs and a 24 h history of the I/O in RAM.
import json
from array import array

from .compat import file_exists
from .hw import NUM_INPUTS

COUNTERS = "counters.json"  # next to config.json
HISTORY_STEP = 300  # seconds between history samples (5 min)
HISTORY_LEN = 288  # 24 h


class Metrics:
    def __init__(self, cfg, path_base="", step=HISTORY_STEP):
        self.cfg = cfg
        self.step = step
        self.path = path_base + COUNTERS
        self.counts = [0] * NUM_INPUTS
        self.dirty = False
        self._prev = [None] * NUM_INPUTS
        # Ring buffer: per sample 8 input mV, relay bitmask, input bitmask.
        self.width = NUM_INPUTS + 2
        self.hist = array("H", [0] * (HISTORY_LEN * self.width))
        self.hist_t = array("L", [0] * HISTORY_LEN)  # unix seconds
        self.hist_n = 0  # samples written so far
        self._load()

    # ---- counters ---------------------------------------------------
    def _load(self):
        if not file_exists(self.path):
            return
        try:
            with open(self.path) as f:
                data = json.load(f)
            for i, v in enumerate(data.get("counts", [])[:NUM_INPUTS]):
                self.counts[i] = int(v)
        except Exception as e:
            print("counters: unreadable:", e)

    def save(self):
        if not self.dirty:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"counts": self.counts}, f)
        try:
            import os

            try:
                os.remove(self.path)
            except OSError:
                pass
            os.rename(tmp, self.path)
            self.dirty = False
        except OSError as e:
            print("counters: save failed:", e)

    def sample(self, states):
        """Feed the current input states; returns indices with a rising edge."""
        edges = []
        for i, s in enumerate(states):
            prev = self._prev[i]
            self._prev[i] = s
            if s and prev is False:
                self.counts[i] += 1
                self.dirty = True
                edges.append(i)
        return edges

    def reset(self, idx=None, value=0):
        if idx is None:
            self.counts = [0] * NUM_INPUTS
        else:
            self.counts[idx] = int(value)
        self.dirty = True
        self.save()

    def counter(self, i):
        scale = self.cfg["counter_scale"][i] if i < len(self.cfg["counter_scale"]) else 1.0
        unit = self.cfg["counter_unit"][i] if i < len(self.cfg["counter_unit"]) else ""
        return {"count": self.counts[i], "value": round(self.counts[i] * scale, 4), "unit": unit}

    # ---- history ----------------------------------------------------
    def record(self, now, volts, relays, states):
        slot = self.hist_n % HISTORY_LEN
        base = slot * self.width
        for i, v in enumerate(volts):
            self.hist[base + i] = max(0, min(65535, int(v * 1000)))
        rmask = 0
        for i, r in enumerate(relays):
            if r:
                rmask |= 1 << i
        smask = 0
        for i, s in enumerate(states):
            if s:
                smask |= 1 << i
        self.hist[base + NUM_INPUTS] = rmask
        self.hist[base + NUM_INPUTS + 1] = smask
        self.hist_t[slot] = int(now)
        self.hist_n += 1

    def history(self):
        n = min(self.hist_n, HISTORY_LEN)
        start = self.hist_n - n
        t, volts, relays, inputs = [], [[] for _ in range(NUM_INPUTS)], [], []
        for k in range(start, self.hist_n):
            slot = k % HISTORY_LEN
            base = slot * self.width
            t.append(self.hist_t[slot])
            for i in range(NUM_INPUTS):
                volts[i].append(self.hist[base + i] / 1000)
            relays.append(self.hist[base + NUM_INPUTS])
            inputs.append(self.hist[base + NUM_INPUTS + 1])
        return {"step": self.step, "t": t, "voltages": volts, "relays": relays, "inputs": inputs}
