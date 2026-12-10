# Board profiles: what differs between the devices Campo Controller runs on.
#
# Every board exposes the same logical I/O (4 outputs, 8 inputs, a button
# and status LEDs) so REST, OPC UA, Modbus, MQTT, Bluetooth, automation and
# the dashboard are identical everywhere. A profile only says which pins
# those are and which optional hardware (Ethernet, RS-485, expansions) the
# board has.
#
# Which profile is used:
#   - on a device: the frozen `campo_board` module that the firmware build
#     writes (scripts/build-firmware.sh, boards/<name>/board.env)
#   - in the emulator / under CPython: $CAMPO_BOARD, default "opta"
from ..compat import getenv

NAMES = ("opta", "giga")


def _selected():
    try:
        import campo_board  # frozen into the firmware

        return campo_board.NAME
    except ImportError:
        return getenv("CAMPO_BOARD", "opta") or "opta"


def load(name=None):
    name = name or _selected()
    if name == "giga":
        from . import giga as profile
    elif name == "opta":
        from . import opta as profile
    else:
        raise ValueError("unknown board %r (known: %s)" % (name, ", ".join(NAMES)))
    return profile


def output_word(p):
    """'relay' or 'output': used in OPC UA node ids and MQTT topics."""
    return "relay" if p.OUTPUT_KIND == "relay" else "output"


def modbus_map(p):
    """Modbus addresses (0-based) for this board's I/O counts."""
    no, ni = len(p.OUTPUTS), len(p.INPUTS)
    return {
        "coils": [0, no - 1],
        "discrete_inputs": [0, ni - 1],
        "button": ni,
        "voltage_registers": [0, ni - 1],
        "counter_registers": [ni, ni + 2 * ni - 1],
        "uptime_registers": [3 * ni, 3 * ni + 1],
        "holding_bitmask": 0,
    }


def describe(p):
    """The board's hardware, as the dashboard and REST clients see it."""
    word = output_word(p)
    word = word[0].upper() + word[1:]  # no str.capitalize() in MicroPython
    return {
        "id": p.NAME,
        "model": p.MODEL,
        "short": p.SHORT,
        "outputs": {
            "count": len(p.OUTPUTS),
            "kind": p.OUTPUT_KIND,
            "labels": [lbl for _, lbl in p.OUTPUTS],
            "pins": [pin for pin, _ in p.OUTPUTS],
        },
        "inputs": {
            "count": len(p.INPUTS),
            "kind": p.INPUT_KIND,
            "labels": [lbl for _, lbl in p.INPUTS],
            "pins": [pin for pin, _ in p.INPUTS],
            "range_v": p.INPUT_RANGE_V,
            "max_v": p.INPUT_MAX_V,
        },
        "button": p.BUTTON_NAME,
        "status_led": p.STATUS_LED,
        "relay_leds": bool(p.RELAY_LED_PINS),
        "peripherals": {
            "wifi": True,
            "bluetooth": True,
            "ethernet": p.ETHERNET,
            "rs485": p.RS485 is not None,
            "expansions": p.EXPANSIONS,
        },
        "opcua": {"outputs": ["%s%d" % (word, i + 1) for i in range(len(p.OUTPUTS))],
                  "inputs": ["Input%d" % (i + 1) for i in range(len(p.INPUTS))]},
        "mqtt": {"outputs": output_word(p)},
        "modbus": modbus_map(p),
    }


BOARD = load()
