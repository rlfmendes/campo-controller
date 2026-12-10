# Factory reset: POST /api/factory-reset wipes every saved setting and puts
# the device back in setup (captive portal) mode, on every board.
import json
import os

import pytest

CONFIRM = {"confirm": "factory-reset"}


def _reset_and_wait(dev, **kw):
    st, r = dev.post("/api/factory-reset", CONFIRM, **kw)
    assert st == 200 and r["ok"], r
    assert r["setup_network"].startswith("CampoController-")
    assert dev.wait_for(lambda: dev.get("/api/status")[1]["portal_reason"] == "factory_reset", 8)
    return r


@pytest.mark.parametrize("board", ["opta", "giga"])
def test_factory_reset_wipes_settings_and_opens_portal(device_factory, board):
    dev = device_factory(_env={"CAMPO_BOARD": board}, hostname="pump-house", ap={"ssid": "MySetup", "password": ""},
                         mqtt={"enabled": False, "host": "10.0.0.5", "user": "u", "password": "p"},
                         schedules=[{"relay": 1, "on": "06:00", "off": "07:00", "days": []}])
    assert dev.get("/api/status")[1]["network"]["mode"] == "sta"
    dev.post("/api/outputs/1", {"state": True})
    dev.put("/api/counters/1", {"count": 42})

    _reset_and_wait(dev)

    st, s = dev.get("/api/status")
    assert s["network"]["mode"] == "portal"
    assert s["network"]["ssid"].startswith("CampoController-")  # custom setup network name gone too
    cfg = dev.get("/api/config")[1]
    assert cfg["hostname"] == "campo-controller"
    assert cfg["wifi_ssid"] == ""
    assert cfg["mqtt"]["host"] == "" and cfg["mqtt"]["password"] is False
    assert cfg["schedules"] == [] and cfg["api_key"] is False
    assert dev.get("/api/outputs/1")[1]["state"] is False
    assert dev.get("/api/counters")[1][0]["count"] == 0
    # the saved files are gone from flash
    assert not os.path.exists(dev.config_path)
    assert not os.path.exists(os.path.join(dev.dir, "counters.json"))
    # the setup page works without a key, as on a new device
    assert b"Connect your Campo Controller" in dev.get("/", raw=True)[2]
    assert dev.post("/api/wifi", {"ssid": "SimNet", "password": "good"})[0] == 200
    assert dev.wait_for(lambda: dev.get("/api/status")[1]["network"]["mode"] == "sta")
    with open(dev.config_path) as f:
        assert json.load(f)["wifi"]["ssid"] == "SimNet"


def test_factory_reset_needs_explicit_confirmation(device):
    for body in (None, {}, {"confirm": True}, {"confirm": "yes"}, ["factory-reset"]):
        assert device.post("/api/factory-reset", body)[0] == 400, body
    assert device.get("/api/status")[1]["network"]["mode"] == "sta"
    assert os.path.exists(device.config_path)


def test_factory_reset_needs_api_key(device_factory):
    dev = device_factory(api_key="k3y")
    assert dev.post("/api/factory-reset", CONFIRM)[0] == 401
    assert dev.post("/api/factory-reset", CONFIRM, headers={"X-API-Key": "nope"})[0] == 401
    assert dev.get("/api/status")[1]["network"]["mode"] == "sta"
    _reset_and_wait(dev, headers={"X-API-Key": "k3y"})
    assert dev.get("/api/config")[1]["api_key"] is False


def test_factory_reset_refuses_cross_site(device):
    st, _ = device.post("/api/factory-reset", CONFIRM, headers={"Origin": "http://evil.example"})
    assert st == 403
    assert device.get("/api/status")[1]["network"]["mode"] == "sta"


def test_factory_reset_flag_opens_portal_at_boot(device_factory):
    """On hardware the reset reboots; the flag it leaves on flash makes the
    next boot open the portal even with Ethernet plugged in."""
    eth = {"CAMPO_SIM_ETHERNET": "1"}
    plain = device_factory(_env=eth, wifi={"ssid": "", "password": ""})
    assert plain.get("/api/status")[1]["network"]["mode"] != "portal"  # Ethernet: no portal needed
    dev = device_factory(_env=eth, _files={"portal.flag": "factory_reset"}, wifi={"ssid": "", "password": ""})
    st, s = dev.get("/api/status")
    assert s["network"]["mode"] == "portal" and s["portal_reason"] == "factory_reset"
    assert not os.path.exists(os.path.join(dev.dir, "portal.flag"))
