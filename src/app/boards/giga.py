# Arduino GIGA R1 WiFi (ABX00063): the same STM32H747 and Murata 1DX
# (CYW4343W) WiFi/BLE module as the Opta WiFi, on a Mega-sized dev board.
# It has no relays, no 0-10 V inputs, no Ethernet and no RS-485, so:
#   - outputs 1-4 are digital pins D4, D7, D8, D12: the pins of the Arduino
#     4 Relays Shield (fits the GIGA's Uno headers). Any relay module
#     driven by a 3.3 V logic high works on these pins.
#   - inputs 1-8 are analog pins A0-A7 and read 0-3.3 V directly. Never
#     put more than 3.3 V on them: use a divider (and set DIVIDER) or an
#     opto-isolated input board for 24 V signals.
#   - the button is the BOOT0 button (pressed = high). Don't hold it while
#     powering up or resetting: that starts the STM32's own ROM bootloader.
#     Hold it for 5 s while running to open the setup portal.
#   - the status LED is the one RGB LED: red/green for the network, blue
#     for setup mode / commands (colours mix when both are on).
NAME = "giga"
MODEL = "Arduino GIGA R1 WiFi"
SHORT = "GIGA"
UPSTREAM_BOARD = "ARDUINO_GIGA"

RELAY_PINS = ("D4", "D7", "D8", "D12")
RELAY_LED_PINS = ()

INPUT_PINS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7")
DIVIDER = 1.0  # change if you add a divider: V_in = V_adc / DIVIDER
INPUT_MAX_V = 3.3

# None = read it through pyb.Switch(), which knows the board's button
# (PC13, pulled down, pressed = high).
BUTTON = None

STATUS_LEDS = {"red": "LEDR", "green": "LEDG", "user": "LEDB"}  # RGB LED, active low
STATUS_LED = "rgb"

ETHERNET = False
RS485 = None
EXPANSIONS = False

DEFAULTS = {"input_threshold": 1.65, "ethernet": False}
