# Arduino GIGA R1 WiFi (ABX00063): the same STM32H747 and Murata 1DX
# (CYW4343W) WiFi/BLE module as the Opta WiFi, on a Mega-sized dev board.
# It has no relays, no 0-10 V inputs, no Ethernet and no RS-485, so its
# I/O is its own header pins:
#   - outputs: digital pins D2-D13 (12 outputs, 3.3 V logic). D4, D7, D8
#     and D12 are the coils of the Arduino 4 Relays Shield, which fits the
#     GIGA's Uno headers; any relay module driven by a 3.3 V high works.
#     D0/D1 (Serial1) are left free.
#   - inputs: analog pins A0-A11 (12 inputs, 0-3.3 V, never more). A8-A11
#     are the analog-only pins. For 12/24 V signals use an opto-isolated
#     input board, or a divider and set DIVIDER.
#   - the button is BOOT0 (pressed = high). Don't hold it while powering up
#     or resetting: that starts the STM32's own ROM bootloader. Hold it for
#     5 s while running to open the setup portal.
#   - the status LED is the one RGB LED: red/green for the network, blue
#     for setup mode / commands (colours mix when both are on).
NAME = "giga"
MODEL = "Arduino GIGA R1 WiFi"
SHORT = "GIGA"
UPSTREAM_BOARD = "ARDUINO_GIGA"

OUTPUT_KIND = "digital"
OUTPUTS = tuple(("D%d" % i, "D%d" % i) for i in range(2, 14))
RELAY_LED_PINS = ()

INPUTS = tuple(("A%d" % i, "A%d" % i) for i in range(12))
INPUT_KIND = "0-3.3 V analog"
DIVIDER = 1.0  # change if you add a divider: V_in = V_adc / DIVIDER
INPUT_RANGE_V = 3.3
INPUT_MAX_V = 3.3

# None = read it through pyb.Switch(), which knows the board's button
# (PC13, pulled down, pressed = high).
BUTTON = None
BUTTON_NAME = "BOOT0"

STATUS_LEDS = {"red": "LEDR", "green": "LEDG", "user": "LEDB"}  # RGB LED, active low
STATUS_LED = "rgb"

ETHERNET = False
RS485 = None
EXPANSIONS = False

DEFAULTS = {"input_threshold": 1.65}
