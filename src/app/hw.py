# Board I/O: outputs, inputs, a button and status LEDs. How many, and which
# pins, comes from the board profile (app/boards/<board>.py): the Opta has
# 4 relays and 8 inputs, the GIGA 12 digital outputs and 12 analog inputs.
#
# On anything that is not a real board (MicroPython unix port, CPython) a
# simulated board is used so the whole firmware can run in the emulator.
from .boards import BOARD

NUM_RELAYS = len(BOARD.OUTPUTS)  # outputs (relays on the Opta)
NUM_INPUTS = len(BOARD.INPUTS)
NUM_QLEDS = len(BOARD.RELAY_LED_PINS)  # per-output LEDs (Opta LEDs 1-4), 0 if none
VREF = 3.3

try:
    from machine import Pin, ADC

    Pin(BOARD.OUTPUTS[0][0])  # raises if this is not that board's firmware
    REAL = True
except Exception:
    REAL = False


class IO:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sim = not REAL
        self.relays = [False] * NUM_RELAYS
        # What the status LEDs show right now (also used by the dashboard).
        self.led_on = {"red": False, "green": False, "user": False, "q": [False] * NUM_QLEDS}
        self.q_follow = True  # LEDs 1-4 mirror the relays (False during animations)
        if self.sim:
            self.sim_voltages = [0.0] * NUM_INPUTS
            self.sim_button = False
            return
        b = BOARD
        self._relay_pins = [Pin(n, Pin.OUT, value=0) for n, _ in b.OUTPUTS]
        self._relay_leds = [Pin(n, Pin.OUT, value=0) for n in b.RELAY_LED_PINS]
        self._inputs = []
        for name, _ in b.INPUTS:
            try:
                self._inputs.append(("a", ADC(Pin(name))))
            except Exception:
                # Fall back to a plain digital read if the pin has no ADC.
                self._inputs.append(("d", Pin(name, Pin.IN)))
        if b.BUTTON is None:
            import pyb

            self._switch = pyb.Switch()
            self._button = None
        else:
            name, pull, self._pressed = b.BUTTON
            self._button = Pin(name, Pin.IN, Pin.PULL_UP if pull == "up" else Pin.PULL_DOWN)
        self._leds = {}
        for k, name in b.STATUS_LEDS.items():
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
        if self.q_follow and idx < NUM_QLEDS:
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
            return round(raw * VREF / 65535 / BOARD.DIVIDER, 2)
        return BOARD.INPUT_MAX_V if dev.value() else 0.0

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
        if self._button is None:
            return bool(self._switch.value())
        return self._button.value() == self._pressed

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
        for i in range(NUM_QLEDS):
            self.q_led(i, self.relays[i] if states is None else states[i])


def unique_id():
    try:
        import machine
        import binascii

        return binascii.hexlify(machine.unique_id()).decode()
    except Exception:
        return "00000000sim0"
