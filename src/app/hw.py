# Arduino Opta I/O: 4 relays, 8 inputs (0-10 V analog / 24 V digital),
# the USER button and the six front LEDs:
#   LEDs 1-4   green, above the relays (LED_RELAY1..4, active high)
#   reset LED  red + green next to RESET (LEDR, LEDG, active low)
#   USER LED   blue next to the USER button (LEDB, active low)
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


class IO:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sim = not REAL
        self.relays = [False] * NUM_RELAYS
        # What the six LEDs show right now (also used by the dashboard).
        self.led_on = {"red": False, "green": False, "user": False, "q": [False] * NUM_RELAYS}
        self.q_follow = True  # LEDs 1-4 mirror the relays (False during animations)
        if self.sim:
            self.sim_voltages = [0.0] * NUM_INPUTS
            self.sim_button = False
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
        for k, name in (("red", "LEDR"), ("green", "LEDG"), ("user", "LEDB")):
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
        if self.q_follow:
            self.q_led(idx, state)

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

    def led(self, name, on):
        """name: red / green (reset LED) or user."""
        on = bool(on)
        if self.led_on[name] == on:
            return
        self.led_on[name] = on
        if not self.sim and name in self._leds:
            self._leds[name].value(0 if on else 1)  # active low

    def q_led(self, idx, on):
        on = bool(on)
        self.led_on["q"][idx] = on
        if not self.sim:
            self._relay_leds[idx].value(1 if on else 0)

    def q_leds(self, states=None):
        """Drive LEDs 1-4: a list of states, or None to mirror the relays again."""
        self.q_follow = states is None
        for i in range(NUM_RELAYS):
            self.q_led(i, self.relays[i] if states is None else states[i])


def unique_id():
    try:
        import machine
        import binascii

        return binascii.hexlify(machine.unique_id()).decode()
    except Exception:
        return "00000000sim0"
