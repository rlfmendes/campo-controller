# Persistent JSON configuration stored on the device's flash.
import json
import os

from .compat import getenv, file_exists
from .boards import BOARD

# Relative paths: the firmware runs with the flash filesystem as cwd
# (/flash on the device). The emulator points CAMPO_CONFIG at a temp dir.
PATH = getenv("CAMPO_CONFIG", "config.json")
PORTAL_FLAG = (PATH.rsplit("/", 1)[0] + "/" if "/" in PATH else "") + "portal.flag"

DEFAULTS = {
    "hostname": "campo-controller",
    "wifi": {"ssid": "", "password": ""},
    # Access point used by the setup portal. Empty ssid -> "CampoController-XXXX".
    # Empty password -> open network (typical for captive portals).
    "ap": {"ssid": "", "password": ""},
    "connect_timeout": 20,  # seconds to wait for the WiFi join
    "portal_timeout": 600,  # retry the saved WiFi after this many idle seconds in portal (0 = never)
    "http_port": 80,
    "opcua_port": 4840,
    "dns_port": 53,
    # When set, every state-changing REST call needs header X-API-Key.
    "api_key": "",
    # Web origin allowed to call the REST API from a browser (CORS), e.g.
    # "https://dash.example", or "*" for any. Empty: same origin only.
    "cors_origin": "",
    # When set, OPC UA requires this username/password instead of anonymous.
    "opcua_user": "",
    "opcua_password": "",
    "input_threshold": 5.0,  # volts above which an input reads as ON
    # One name per output / input of this board (app/boards/<board>.py).
    # The pin label (Q1, D2, A0...) is shown next to the name anyway.
    "relay_names": [("Relay %d" if BOARD.OUTPUT_KIND == "relay" else "Output %d") % (i + 1)
                    for i in range(len(BOARD.OUTPUTS))],
    "input_names": ["Input %d" % (i + 1) for i in range(len(BOARD.INPUTS))],
    # Reset the board if the app stops responding (hardware watchdog).
    "watchdog": True,
    # Wired Ethernet: DHCP when a cable is plugged in. With a link the
    # portal isn't needed even if WiFi was never set up.
    "ethernet": True,
    # Minutes from UTC for schedules (e.g. -480 for PST, 60 for CET).
    "tz_offset": 0,
    # Pulse counters on the inputs: saved to flash every N minutes
    # (the internal flash wears out; keep this coarse). 0 = never.
    "counter_save_minutes": 360,
    "counter_scale": [1.0] * len(BOARD.INPUTS),  # units per pulse (e.g. 0.2 mm per rain-gauge tip)
    "counter_unit": [""] * len(BOARD.INPUTS),
    "modbus": {"tcp": True, "port": 502, "rtu": False, "baud": 19200, "parity": "E", "unit": 1},
    "mqtt": {
        "enabled": False,
        "host": "",
        "port": 1883,
        "user": "",
        "password": "",
        "prefix": "campo",  # topics: <prefix>/<hostname>/...
        "discovery": True,  # Home Assistant MQTT discovery
        "interval": 60,  # seconds between full state publishes
    },
    "ble": {"enabled": True},
    # [{"relay": 1, "on": "06:30", "off": "07:15", "days": [0, 1, 2, 3, 4]}]  (0 = Monday)
    "schedules": [],
    # [{"input": 1, "relay": 2, "mode": "follow|invert|toggle|pulse", "seconds": 5, "threshold": 5.0}]
    "rules": [],
}

DEFAULTS.update(BOARD.DEFAULTS)  # per-board defaults (e.g. 3.3 V inputs on the GIGA)
if not BOARD.ETHERNET:
    del DEFAULTS["ethernet"]

# Lists with one entry per output / input: fixed length on every board.
PER_OUTPUT = ("relay_names",)
PER_INPUT = ("input_names", "counter_scale", "counter_unit")

# Keys the REST API may change via PUT /api/config.
EDITABLE = (
    "hostname",
    "api_key",
    "cors_origin",
    "ap",
    "opcua_user",
    "opcua_password",
    "input_threshold",
    "relay_names",
    "input_names",
    "portal_timeout",
    "connect_timeout",
    "watchdog",
    "ethernet",  # removed below on boards without Ethernet
    "tz_offset",
    "counter_save_minutes",
    "counter_scale",
    "counter_unit",
    "modbus",
    "mqtt",
    "ble",
    "schedules",
    "rules",
)


if not BOARD.ETHERNET:
    EDITABLE = tuple(k for k in EDITABLE if k != "ethernet")


def _fit(cfg):
    """A config.json from another board (or older firmware) may have lists
    of another length: cut or pad them to this board's I/O."""
    for keys, n in ((PER_OUTPUT, len(BOARD.OUTPUTS)), (PER_INPUT, len(BOARD.INPUTS))):
        for k in keys:
            v = cfg[k] if isinstance(cfg[k], list) else []
            cfg[k] = v[:n] + DEFAULTS[k][len(v):n]
    if not BOARD.RS485:
        cfg["modbus"]["rtu"] = False
    if not BOARD.ETHERNET:
        cfg.pop("ethernet", None)
    return cfg


def _merge(base, over):
    out = {}
    for k, v in base.items():
        if k in over:
            if isinstance(v, dict) and isinstance(over[k], dict):
                out[k] = _merge(v, over[k])
            else:
                out[k] = over[k]
        else:
            out[k] = v.copy() if isinstance(v, (dict, list)) else v
    return out


def load():
    data = {}
    if file_exists(PATH):
        try:
            with open(PATH) as f:
                data = json.load(f)
        except Exception as e:
            print("config: unreadable, using defaults:", e)
    return _fit(_merge(DEFAULTS, data))


def save(cfg):
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f)
    try:
        os.remove(PATH)
    except OSError:
        pass
    os.rename(tmp, PATH)


def public(cfg):
    """Config without secrets, for the REST API."""
    out = {}
    for k in EDITABLE:
        out[k] = cfg[k]
    out["api_key"] = bool(cfg["api_key"])
    out["opcua_password"] = bool(cfg["opcua_password"])
    ap = dict(cfg["ap"])
    ap["password"] = bool(ap["password"])
    out["ap"] = ap
    mq = dict(cfg["mqtt"])
    mq["password"] = bool(mq["password"])
    out["mqtt"] = mq
    out["wifi_ssid"] = cfg["wifi"]["ssid"]
    return out
