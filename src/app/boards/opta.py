# Arduino Opta WiFi (AFX00002): STM32H747 + Murata 1DX (CYW4343W) WiFi/BLE.
#   4 relays (10 A), 8 inputs (0-10 V analog / 24 V digital), USER button,
#   six front LEDs, Ethernet, RS-485, AUX bus for expansion modules.
NAME = "opta"
MODEL = "Arduino Opta WiFi"
SHORT = "Opta"
UPSTREAM_BOARD = "ARDUINO_OPTA"  # MicroPython board the firmware is built from

# Outputs: relay coil drivers, active high.
RELAY_PINS = ("RELAY_1", "RELAY_2", "RELAY_3", "RELAY_4")
# Green LEDs 1-4 above the relays, active high.
RELAY_LED_PINS = ("LED_RELAY1", "LED_RELAY2", "LED_RELAY3", "LED_RELAY4")

# Inputs: resistor divider in front of the ADC, V_in = V_adc / 0.3034
# (from Arduino's Opta documentation).
INPUT_PINS = ("IN_1", "IN_2", "IN_3", "IN_4", "IN_5", "IN_6", "IN_7", "IN_8")
DIVIDER = 0.3034
INPUT_MAX_V = 24.0

# USER button: pulled up, pressed = low. Holding it at power-up opens the portal.
BUTTON = ("USER_BUTTON", "up", 0)

# Status LEDs, all active low: reset LED red + green, USER LED blue.
STATUS_LEDS = {"red": "LEDR", "green": "LEDG", "user": "LEDB"}
STATUS_LED = "front"  # separate reset (red/green) and USER (blue) LEDs

ETHERNET = True
# Modbus RTU: UART3 through the RS-485 transceiver (DE = PB14, /RE = PB13).
RS485 = {"uart": 3, "de": "UART3_DE", "re": "UART3_RE"}
EXPANSIONS = True  # Opta digital/analog expansion modules on the AUX bus

# Config defaults that differ from app/config.py.
DEFAULTS = {}
