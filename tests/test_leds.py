"""Status codes on the six front LEDs, as reported by the emulator."""
import time


def leds(device):
    return device.get("/api/leds")[1]


def test_online_and_relay_leds(device):
    st, io = device.get("/api/io")
    assert io["leds"]["reset"] == {"color": "green", "pattern": "solid"}
    l = leds(device)
    assert l["user"]["pattern"] in ("off", "flash") and l["q"]["mode"] == "relays"
    assert "Online via WiFi 'SimNet'" in l["text"]
    device.put("/api/outputs/2", {"state": True})
    device.put("/api/outputs/4", {"state": True})
    assert device.wait_for(lambda: leds(device)["now"]["q"] == [False, True, False, True], 2)
    now = leds(device)["now"]
    assert now["green"] and not now["red"]


def test_portal_blinks_user_led(device_factory):
    dev = device_factory(wifi={"ssid": "", "password": ""})
    l = leds(dev)
    assert l["user"]["pattern"] == "blink" and l["reset"] == {"color": "red", "pattern": "solid"}
    assert "Setup mode" in l["text"]
    # the physical LED really blinks
    seen = set()
    for _ in range(15):
        seen.add(leds(dev)["now"]["user"])
        time.sleep(0.1)
    assert seen == {True, False}


def test_button_hold_countdown(device):
    device.post("/api/sim/button", {"pressed": True})
    try:
        assert device.wait_for(lambda: leds(device)["q"]["mode"] == "countdown", 2)
        l = leds(device)
        assert l["user"]["pattern"] == "solid" and "USER button held" in l["text"]
        time.sleep(1.5)
        assert leds(device)["q"]["lit"] >= 2
    finally:
        device.post("/api/sim/button", {"pressed": False})
    assert device.wait_for(lambda: leds(device)["q"]["mode"] == "relays", 2)


def test_identify(device):
    st, l = device.post("/api/identify", {"seconds": 1})
    assert st == 200 and l["q"]["mode"] == "identify" and l["user"]["pattern"] == "blink"
    assert device.wait_for(lambda: leds(device)["q"]["mode"] == "relays", 3)
    assert device.post("/api/identify", {"seconds": "x"})[0] == 400


def test_ethernet_text(device_factory):
    dev = device_factory(_env={"CAMPO_SIM_ETHERNET": "1"})
    assert leds(dev)["text"].startswith("Online via Ethernet")
