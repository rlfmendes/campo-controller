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


def describe(p):
    """What the dashboard and REST clients need to know about the board."""
    return {
        "id": p.NAME,
        "model": p.MODEL,
        "short": p.SHORT,
        "input_max_v": p.INPUT_MAX_V,
        "relay_leds": bool(p.RELAY_LED_PINS),
        "status_led": p.STATUS_LED,
        "ethernet": p.ETHERNET,
        "rs485": p.RS485 is not None,
        "expansions": p.EXPANSIONS,
    }


BOARD = load()
