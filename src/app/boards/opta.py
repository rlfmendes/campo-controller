# Arduino Opta WiFi (AFX00002): STM32H747 + Murata 1DX (CYW4343W) WiFi/BLE.
#   4 relays (10 A), 8 inputs (0-10 V analog / 24 V digital), USER button,
#   six front LEDs, Ethernet, RS-485, AUX bus for expansion modules.
NAME = "opta"
MODEL = "Arduino Opta WiFi"
SHORT = "Opta"
UPSTREAM_BOARD = "ARDUINO_OPTA"  # MicroPython board the firmware is built from

# Outputs: (MicroPython pin, label printed on / used for the board).
# Relay coil drivers, active high.
OUTPUT_KIND = "relay"  # "relay": relay contacts; "digital": a 3.3 V logic pin
OUTPUTS = (("RELAY_1", "Q1"), ("RELAY_2", "Q2"), ("RELAY_3", "Q3"), ("RELAY_4", "Q4"))
# Green LEDs 1-4 above the relays, active high (one per output, or none).
RELAY_LED_PINS = ("LED_RELAY1", "LED_RELAY2", "LED_RELAY3", "LED_RELAY4")

# Inputs: resistor divider in front of the ADC, V_in = V_adc / 0.3034
# (from Arduino's Opta documentation). The ADC tops out around 10.9 V, so
# 24 V signals read as ">10" and as ON.
INPUTS = tuple(("IN_%d" % i, "I%d" % i) for i in range(1, 9))
INPUT_KIND = "0-10 V analog / 24 V digital"
DIVIDER = 0.3034
INPUT_RANGE_V = 10.0  # what the ADC can measure
INPUT_MAX_V = 24.0  # what the terminals accept

# USER button: pulled up, pressed = low. Holding it at power-up opens the portal.
BUTTON = ("USER_BUTTON", "up", 0)
BUTTON_NAME = "USER"

# Status LEDs, all active low: reset LED red + green, USER LED blue.
STATUS_LEDS = {"red": "LEDR", "green": "LEDG", "user": "LEDB"}
STATUS_LED = "front"  # separate reset (red/green) and USER (blue) LEDs

ETHERNET = True
# Modbus RTU: UART3 through the RS-485 transceiver (DE = PB14, /RE = PB13).
RS485 = {"uart": 3, "de": "UART3_DE", "re": "UART3_RE"}
EXPANSIONS = True  # Opta digital/analog expansion modules on the AUX bus

# Config defaults that differ from app/config.py.
DEFAULTS = {"input_threshold": 5.0}
