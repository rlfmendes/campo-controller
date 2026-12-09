"""One codebase, several boards: the board profiles and the GIGA build
(simulated with CAMPO_BOARD=giga), next to the default Opta."""
import importlib
import os
import sys

import pytest

from conftest import SRC

FIELDS = ("NAME", "MODEL", "SHORT", "UPSTREAM_BOARD", "RELAY_PINS", "RELAY_LED_PINS", "INPUT_PINS",
          "DIVIDER", "INPUT_MAX_V", "BUTTON", "STATUS_LEDS", "STATUS_LED", "ETHERNET", "RS485",
          "EXPANSIONS", "DEFAULTS")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def boards():
    sys.path.insert(0, SRC)
    try:
        yield importlib.import_module("app.boards")
    finally:
        sys.path.remove(SRC)


@pytest.mark.parametrize("name", ["opta", "giga"])
def test_profile_complete(boards, name):
    p = boards.load(name)
    for f in FIELDS:
        assert hasattr(p, f), "%s.py lacks %s" % (name, f)
    assert p.NAME == name
    assert len(p.RELAY_PINS) == 4 and len(p.INPUT_PINS) == 8
    assert len(p.RELAY_LED_PINS) in (0, 4)
    assert set(p.STATUS_LEDS) == {"red", "green", "user"}
    # every profile has a firmware build next to it
    env = open(os.path.join(ROOT, "boards", name, "board.env")).read()
    assert "UPSTREAM=%s" % p.UPSTREAM_BOARD in env
    assert os.path.isfile(os.path.join(ROOT, "boards", name, "manifest.py"))


def test_unknown_board(boards):
    with pytest.raises(ValueError):
        boards.load("uno")


def test_opta_is_default(device):
    b = device.get("/api/status")[1]["device"]["board"]
    assert b["id"] == "opta" and b["ethernet"] and b["rs485"] and b["relay_leds"]
    assert device.get("/api/config")[1]["input_threshold"] == 5.0


def test_giga(device_factory):
    dev = device_factory(_env={"CAMPO_BOARD": "giga"})
    b = dev.get("/api/status")[1]["device"]["board"]
    assert b == {"id": "giga", "model": "Arduino GIGA R1 WiFi", "short": "GIGA", "input_max_v": 3.3,
                 "relay_leds": False, "status_led": "rgb", "ethernet": False, "rs485": False,
                 "expansions": False}
    # 3.3 V inputs: the default ON threshold is half of that
    cfg = dev.get("/api/config")[1]
    assert cfg["input_threshold"] == 1.65 and cfg["ethernet"] is False
    dev.post("/api/sim/inputs", {"voltages": [2.0, 1.0]})
    assert dev.wait_for(lambda: [i["state"] for i in dev.get("/api/io")[1]["inputs"][:2]] == [True, False], 3)
    # same API as the Opta: 4 outputs, 8 inputs
    assert dev.put("/api/outputs/4", {"state": True})[0] == 200
    io = dev.get("/api/io")[1]
    assert len(io["outputs"]) == 4 and len(io["inputs"]) == 8 and io["outputs"][3]["state"]


def test_giga_has_no_ethernet(device_factory):
    # even with a "cable" in the emulator, the GIGA has no Ethernet port
    dev = device_factory(_env={"CAMPO_BOARD": "giga", "CAMPO_SIM_ETHERNET": "1"}, wifi={"ssid": "", "password": ""})
    assert dev.get("/api/status")[1]["network"]["mode"] == "portal"
