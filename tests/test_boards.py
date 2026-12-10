"""One codebase, several boards. Each board exposes only its own hardware:
the Opta 4 relays + 8 inputs with Ethernet, RS-485 and expansions; the GIGA
(simulated with CAMPO_BOARD=giga) 12 digital outputs D2-D13 + 12 analog
inputs A0-A11 and nothing else. Checked over REST, OPC UA, Modbus and MQTT."""
import asyncio
import importlib
import json
import os
import struct
import sys
import time

import pytest
from asyncua import Client

from conftest import SRC
from test_features import FakeBroker, Modbus

FIELDS = ("NAME", "MODEL", "SHORT", "UPSTREAM_BOARD", "OUTPUT_KIND", "OUTPUTS", "RELAY_LED_PINS", "INPUTS",
          "INPUT_KIND", "DIVIDER", "INPUT_RANGE_V", "INPUT_MAX_V", "BUTTON", "BUTTON_NAME", "STATUS_LEDS",
          "STATUS_LED", "ETHERNET", "RS485", "EXPANSIONS", "DEFAULTS")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GIGA = {"CAMPO_BOARD": "giga"}


@pytest.fixture(scope="module")
def boards():
    sys.path.insert(0, SRC)
    try:
        yield importlib.import_module("app.boards")
    finally:
        sys.path.remove(SRC)


@pytest.fixture
def giga(device_factory):
    return device_factory(_env=GIGA)


@pytest.mark.parametrize("name", ["opta", "giga"])
def test_profile_complete(boards, name):
    p = boards.load(name)
    for f in FIELDS:
        assert hasattr(p, f), "%s.py lacks %s" % (name, f)
    assert p.NAME == name and p.OUTPUT_KIND in ("relay", "digital")
    assert len(p.RELAY_LED_PINS) in (0, len(p.OUTPUTS))
    assert set(p.STATUS_LEDS) == {"red", "green", "user"}
    assert len({lbl for _, lbl in p.OUTPUTS}) == len(p.OUTPUTS) and len(p.OUTPUTS) <= 16  # bitmask fits a register
    # every profile has a firmware build next to it
    env = open(os.path.join(ROOT, "boards", name, "board.env")).read()
    assert "UPSTREAM=%s" % p.UPSTREAM_BOARD in env
    assert os.path.isfile(os.path.join(ROOT, "boards", name, "manifest.py"))


def test_giga_pins_exist_in_micropython(boards):
    """Every GIGA pin name is in MicroPython's ARDUINO_GIGA pins.csv."""
    csv = os.path.join(ROOT, ".tools", "%s-%s" % (os.uname().sysname, os.uname().machine), "micropython-fw",
                       "ports", "stm32", "boards", "ARDUINO_GIGA", "pins.csv")
    if not os.path.isfile(csv):
        pytest.skip("no MicroPython checkout (make firmware BOARD=giga fetches it)")
    names = {line.split(",")[0] for line in open(csv)}
    p = boards.load("giga")
    pins = [pin for pin, _ in p.OUTPUTS + p.INPUTS] + list(p.STATUS_LEDS.values())
    assert [x for x in pins if x not in names] == []


def test_unknown_board(boards):
    with pytest.raises(ValueError):
        boards.load("uno")


# ---- Opta -----------------------------------------------------------------
def test_opta(device):
    b = device.get("/api/board")[1]
    assert b["id"] == "opta" and b["model"] == "Arduino Opta WiFi"
    assert b["outputs"]["count"] == 4 and b["outputs"]["kind"] == "relay" and b["outputs"]["labels"] == ["Q1", "Q2", "Q3", "Q4"]
    assert b["inputs"]["count"] == 8 and b["inputs"]["labels"][0] == "I1" and b["inputs"]["range_v"] == 10.0
    assert b["peripherals"] == {"wifi": True, "bluetooth": True, "ethernet": True, "rs485": True, "expansions": True}
    assert b["button"] == "USER" and b["status_led"] == "front" and b["relay_leds"]
    assert b["modbus"]["counter_registers"] == [8, 23] and b["modbus"]["uptime_registers"] == [24, 25]
    assert device.get("/api/status")[1]["device"]["board"] == b
    io = device.get("/api/io")[1]
    assert [o["label"] for o in io["outputs"]] == ["Q1", "Q2", "Q3", "Q4"] and len(io["inputs"]) == 8
    assert "q" in io["leds"] and io["leds"]["panel"] == "front"
    cfg = device.get("/api/config")[1]
    assert cfg["input_threshold"] == 5.0 and "ethernet" in cfg and cfg["relay_names"][0] == "Relay 1"
    s = device.get("/api/status")[1]
    assert "ethernet" in s["network"] and "rtu" in s["services"]["modbus"] and "expansions" in s["services"]
    assert device.get("/api/expansions")[0] == 200


# ---- GIGA -----------------------------------------------------------------
def test_giga_board_and_io(giga):
    b = giga.get("/api/board")[1]
    assert b["id"] == "giga" and b["model"] == "Arduino GIGA R1 WiFi"
    assert b["outputs"] == {"count": 12, "kind": "digital", "labels": ["D%d" % i for i in range(2, 14)],
                            "pins": ["D%d" % i for i in range(2, 14)]}
    assert b["inputs"]["count"] == 12 and b["inputs"]["labels"] == ["A%d" % i for i in range(12)]
    assert b["inputs"]["range_v"] == 3.3 and b["inputs"]["max_v"] == 3.3
    assert b["peripherals"] == {"wifi": True, "bluetooth": True, "ethernet": False, "rs485": False, "expansions": False}
    assert b["button"] == "BOOT0" and b["status_led"] == "rgb" and not b["relay_leds"]
    assert b["opcua"]["outputs"][0] == "Output1" and b["mqtt"]["outputs"] == "output"

    io = giga.get("/api/io")[1]
    assert [o["label"] for o in io["outputs"]] == ["D%d" % i for i in range(2, 14)]
    assert [i["label"] for i in io["inputs"]] == ["A%d" % i for i in range(12)]
    assert io["outputs"][0]["name"] == "Output 1" and io["inputs"][11]["name"] == "Input 12"
    assert len(io["counters"]) == 12
    # no LEDs 1-4 on the GIGA: the LED state has no "q"
    assert "q" not in io["leds"] and "q" not in io["leds"]["now"] and io["leds"]["panel"] == "rgb"

    assert giga.put("/api/outputs/12", {"state": True})[1]["state"] is True
    assert giga.put("/api/outputs/13", {"state": True})[0] == 404
    assert giga.get("/api/inputs/12")[1]["label"] == "A11"
    assert giga.get("/api/inputs/13")[0] == 404
    outs = giga.put("/api/outputs", {"states": [True] * 12})[1]
    assert all(o["state"] for o in outs)

    # 3.3 V inputs: the default ON threshold is half of that
    giga.post("/api/sim/inputs", {"voltages": [2.0, 1.0] + [0] * 9 + [3.1]})
    assert giga.wait_for(lambda: [i["state"] for i in giga.get("/api/io")[1]["inputs"]][::11] == [True, True], 3)
    assert giga.get("/api/inputs/2")[1]["state"] is False


def test_giga_hides_what_it_lacks(giga):
    cfg = giga.get("/api/config")[1]
    assert cfg["input_threshold"] == 1.65 and "ethernet" not in cfg
    assert len(cfg["relay_names"]) == 12 and len(cfg["input_names"]) == 12 and len(cfg["counter_scale"]) == 12
    s = giga.get("/api/status")[1]
    assert "ethernet" not in s["network"]
    assert "rtu" not in s["services"]["modbus"] and "expansions" not in s["services"]
    assert giga.get("/api/expansions")[0] == 404
    assert giga.put("/api/expansions/1", {"outputs": 1})[0] == 404
    assert giga.put("/api/config", {"ethernet": True})[0] == 400
    assert giga.put("/api/config", {"modbus": {"rtu": True}})[0] == 400
    assert giga.put("/api/config", {"relay_names": ["x"] * 4})[0] == 400
    assert giga.put("/api/config", {"relay_names": ["x"] * 12})[0] == 200
    # automation addresses the GIGA's own outputs and inputs
    assert giga.put("/api/rules", [{"input": 12, "relay": 12, "mode": "follow"}])[0] == 200
    assert giga.put("/api/rules", [{"input": 13, "relay": 1, "mode": "follow"}])[0] == 400


def test_giga_config_from_an_opta_is_fitted(device_factory):
    # a config.json with the Opta's 4/8 names: padded to the GIGA's 12/12
    dev = device_factory(_env=GIGA, relay_names=["Pump", "Fan", "Light", "Gate"], input_names=["Rain"] * 8,
                         counter_scale=[0.2] * 8, ethernet=True, modbus={"tcp": True, "port": 0, "rtu": True})
    cfg = dev.get("/api/config")[1]
    assert cfg["relay_names"][:4] == ["Pump", "Fan", "Light", "Gate"] and cfg["relay_names"][4] == "Output 5"
    assert len(cfg["input_names"]) == 12 and cfg["counter_scale"][8:] == [1.0] * 4
    assert cfg["modbus"]["rtu"] is False and "ethernet" not in cfg


def test_giga_has_no_ethernet(device_factory):
    # even with a "cable" in the emulator, the GIGA has no Ethernet port
    dev = device_factory(_env=dict(GIGA, CAMPO_SIM_ETHERNET="1"), wifi={"ssid": "", "password": ""})
    assert dev.get("/api/status")[1]["network"]["mode"] == "portal"


def test_giga_opcua(giga):
    async def go():
        async with Client(giga.opcua_url) as c:
            root = await c.nodes.objects.get_child(["1:CampoController"])
            outs = await root.get_child(["1:Outputs"])
            names = [(await n.read_browse_name()).Name for n in await outs.get_children()]
            assert names == ["Output%d" % i for i in range(1, 13)]
            ins = await root.get_child(["1:Inputs"])
            assert len(await ins.get_children()) == 24  # state + voltage for A0-A11
            assert await c.get_node("ns=1;s=Model").read_value() == "Arduino GIGA R1 WiFi"
            await c.get_node("ns=1;s=Output12").write_value(True)
            assert await c.get_node("ns=1;s=Output12").read_value() is True
            with pytest.raises(Exception):
                await c.get_node("ns=1;s=Relay1").read_value()

    asyncio.run(go())
    assert giga.get("/api/outputs/12")[1]["state"] is True


def test_giga_modbus(giga):
    mb = Modbus(giga.modbus_port)
    # coils 0-11 = D2-D13
    mb.call(struct.pack(">BHH", 5, 11, 0xFF00))
    assert giga.get("/api/outputs/12")[1]["state"] is True
    assert mb.call(struct.pack(">BHH", 1, 0, 12)) == bytes([1, 2, 0, 0b1000])
    assert mb.call(struct.pack(">BHH", 1, 0, 13)) == bytes([0x81, 2])  # no 13th output
    # holding register 0: all 12 outputs as a bitmask
    mb.call(struct.pack(">BHH", 6, 0, 0x0FFF))
    assert all(o["state"] for o in giga.get("/api/outputs")[1])
    # input registers: 12 voltages, 12 counters (24 regs), then uptime at 36-37
    giga.post("/api/sim/inputs", {"voltages": [0] * 11 + [3.0]})
    time.sleep(0.2)
    res = mb.call(struct.pack(">BHH", 4, 0, 38))
    regs = struct.unpack(">38H", res[2:])
    assert regs[11] == 3000
    assert mb.call(struct.pack(">BHH", 4, 0, 39))[0] == 0x84
    # discrete inputs: 12 inputs, then BOOT0 at 12
    assert mb.call(struct.pack(">BHH", 2, 0, 13)) == bytes([2, 2, 0, 0b1000])


def test_giga_mqtt(device_factory):
    broker = FakeBroker()
    dev = device_factory(_env=GIGA, hostname="giga-test",
                         mqtt={"enabled": True, "host": "127.0.0.1", "port": broker.port, "prefix": "farm"})
    base = "farm/giga-test"
    assert dev.wait_for(lambda: base + "/input/12/count" in broker.messages, 5), dev.output()
    assert broker.messages[base + "/output/12"] == "OFF" and base + "/relay/1" not in broker.messages
    assert base + "/output/+/set" in broker.subs
    sw = json.loads(broker.messages["homeassistant/switch/campo_controller_00000000sim0/output12/config"])
    assert sw["command_topic"] == base + "/output/12/set" and sw["device"]["model"] == "Campo Controller (Arduino GIGA R1 WiFi)"
    broker.send(base + "/output/3/set", "ON")
    assert dev.wait_for(lambda: dev.get("/api/outputs/3")[1]["state"], 3)


@pytest.mark.parametrize("env", [{}, GIGA], ids=["opta", "giga"])
def test_hostname_change_needs_restart(device_factory, env):
    # <name>.local is registered with mDNS when the network comes up: a new
    # name takes effect after a restart, on every board, and the API says so
    dev = device_factory(_env=env)
    assert dev.put("/api/config", {"hostname": "barn"})[1]["restart_required"] is True
    assert dev.put("/api/config", {"hostname": "barn"})[1]["restart_required"] is False
