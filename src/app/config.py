# Persistent JSON configuration stored on the device's flash.
import json
import os

from .compat import getenv, file_exists

# Relative paths: the firmware runs with the flash filesystem as cwd
# (/flash on the Opta). The emulator points OPTA_CONFIG at a temp dir.
PATH = getenv("OPTA_CONFIG", "config.json")
PORTAL_FLAG = (PATH.rsplit("/", 1)[0] + "/" if "/" in PATH else "") + "portal.flag"

DEFAULTS = {
    "hostname": "opta",
    "wifi": {"ssid": "", "password": ""},
    # Access point used by the setup portal. Empty ssid -> "Opta-XXXX".
    # Empty password -> open network (typical for captive portals).
    "ap": {"ssid": "", "password": ""},
    "connect_timeout": 20,  # seconds to wait for the WiFi join
    "portal_timeout": 600,  # retry the saved WiFi after this many idle seconds in portal (0 = never)
    "http_port": 80,
    "opcua_port": 4840,
    "dns_port": 53,
    # When set, every state-changing REST call needs header X-API-Key.
    "api_key": "",
    # When set, OPC UA requires this username/password instead of anonymous.
    "opcua_user": "",
    "opcua_password": "",
    "input_threshold": 5.0,  # volts above which an input reads as ON
    "relay_names": ["Relay 1", "Relay 2", "Relay 3", "Relay 4"],
    "input_names": ["Input %d" % i for i in range(1, 9)],
}

# Keys the REST API may change via PUT /api/config.
EDITABLE = (
    "hostname",
    "api_key",
    "opcua_user",
    "opcua_password",
    "input_threshold",
    "relay_names",
    "input_names",
    "portal_timeout",
    "connect_timeout",
)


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
    return _merge(DEFAULTS, data)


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
    out["wifi_ssid"] = cfg["wifi"]["ssid"]
    return out
