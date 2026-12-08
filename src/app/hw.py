# Arduino Opta I/O: 4 relays (+ their LEDs), 8 inputs (0-10 V analog /
# 24 V digital), the USER button and the RGB status LED.
#
# On anything that is not an Opta (MicroPython unix port, CPython) a
# simulated board is used so the whole firmware can run in the emulator.

NUM_RELAYS = 4
NUM_INPUTS = 8

# The Opta inputs have a resistor divider in front of the ADC:
# V_in = V_adc / 0.3034  (from Arduino's Opta documentation).
VREF = 3.3
DIVIDER = 0.3034

try:
    from machine import Pin, ADC

    Pin("RELAY_1")  # raises if this is not an Opta build
    REAL = True
except Exception:
    REAL = False


class _SimLed:
    def __init__(self):
        self.on = False

    def value(self, v=None):
        if v is None:
            return int(self.on)
        self.on = bool(v)


class IO:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sim = not REAL
        self.relays = [False] * NUM_RELAYS
        if self.sim:
            self.sim_voltages = [0.0] * NUM_INPUTS
            self.sim_button = False
            self._leds = {"r": _SimLed(), "g": _SimLed(), "b": _SimLed()}
            return
        self._relay_pins = [Pin("RELAY_%d" % (i + 1), Pin.OUT, value=0) for i in range(NUM_RELAYS)]
        self._relay_leds = [Pin("LED_RELAY%d" % (i + 1), Pin.OUT, value=0) for i in range(NUM_RELAYS)]
        self._inputs = []
        for i in range(NUM_INPUTS):
            name = "IN_%d" % (i + 1)
            try:
                self._inputs.append(("a", ADC(Pin(name))))
            except Exception:
                # Fall back to a plain digital read if the pin has no ADC.
                self._inputs.append(("d", Pin(name, Pin.IN)))
        self._button = Pin("USER_BUTTON", Pin.IN, Pin.PULL_UP)
        self._leds = {}
        for k, name in (("r", "LEDR"), ("g", "LEDG"), ("b", "LEDB")):
            try:
                self._leds[k] = Pin(name, Pin.OUT, value=1)  # active low -> off
            except Exception:
                pass

    # ---- relays -------------------------------------------------------
    def set_relay(self, idx, state):
        state = bool(state)
        self.relays[idx] = state
        if not self.sim:
            self._relay_pins[idx].value(1 if state else 0)
            self._relay_leds[idx].value(1 if state else 0)

    def get_relay(self, idx):
        return self.relays[idx]

    # ---- inputs -------------------------------------------------------
    def voltage(self, idx):
        if self.sim:
            return round(self.sim_voltages[idx], 2)
        kind, dev = self._inputs[idx]
        if kind == "a":
            raw = dev.read_u16()
            return round(raw * VREF / 65535 / DIVIDER, 2)
        return 24.0 if dev.value() else 0.0

    def input_state(self, idx, volts=None):
        if volts is None:
            volts = self.voltage(idx)
        return volts >= self.cfg["input_threshold"]

    def inputs(self):
        out = []
        for i in range(NUM_INPUTS):
            v = self.voltage(i)
            out.append((v, v >= self.cfg["input_threshold"]))
        return out

    # ---- button / leds ------------------------------------------------
    def button(self):
        if self.sim:
            return self.sim_button
        return self._button.value() == 0  # pulled up, pressed = low

    def led(self, color, on):
        led = self._leds.get(color)
        if led is None:
            return
        if self.sim:
            led.value(on)
        else:
            led.value(0 if on else 1)  # active low

    def leds(self, r=False, g=False, b=False):
        self.led("r", r)
        self.led("g", g)
        self.led("b", b)


def unique_id():
    try:
        import machine
        import binascii

        return binascii.hexlify(machine.unique_id()).decode()
    except Exception:
        return "00000000sim0"
