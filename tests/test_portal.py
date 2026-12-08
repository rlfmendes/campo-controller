import socket
import struct
import time


def dns_query(port, name, qtype=1):
    q = struct.pack(">HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    for part in name.split("."):
        q += bytes([len(part)]) + part.encode()
    q += b"\x00" + struct.pack(">HH", qtype, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(3)
    s.sendto(q, ("127.0.0.1", port))
    data, _ = s.recvfrom(512)
    s.close()
    return data


def test_unconfigured_device_starts_portal(device_factory):
    dev = device_factory(wifi={"ssid": "", "password": ""})
    st, s = dev.get("/api/status")
    assert s["network"]["mode"] == "portal"
    assert s["portal_reason"] == "not_configured"
    assert s["network"]["ssid"].startswith("CampoController-")
    st, hdrs, body = dev.get("/", raw=True)
    assert b"Connect your Campo Controller" in body
    # the dashboard stays reachable in setup mode
    assert b"Campo Controller" in dev.get("/dashboard", raw=True)[2]
    assert len(dev.get("/api/wifi/scan")[1]) > 0


def test_captive_redirects(device_factory):
    dev = device_factory(wifi={"ssid": "", "password": ""})
    for path in ("/generate_204", "/hotspot-detect.html", "/connecttest.txt"):
        st, hdrs, _ = dev.get(path, raw=True)
        assert st == 302 and hdrs["Location"] == "http://192.168.4.1/"
    st, hdrs, _ = dev.get("/anything", raw=True, headers={"Host": "captive.apple.com"})
    assert st == 302


def test_captive_dns(device_factory):
    dev = device_factory(wifi={"ssid": "", "password": ""})
    r = dns_query(dev.dns_port, "connectivitycheck.gstatic.com")
    assert r[:2] == b"\x12\x34" and r[6:8] == b"\x00\x01"
    assert r[-4:] == bytes([192, 168, 4, 1])
    r = dns_query(dev.dns_port, "example.com", qtype=28)  # AAAA -> no answers
    assert r[6:8] == b"\x00\x00"


def test_wrong_wifi_opens_portal_and_recovers(device_factory):
    dev = device_factory(wifi={"ssid": "bad-network", "password": "x"})
    st, s = dev.get("/api/status")
    assert s["network"]["mode"] == "portal" and s["portal_reason"] == "connect_failed"
    assert "bad-network" in s["network"]["last_error"]
    st, r = dev.post("/api/wifi", {"ssid": "SimNet", "password": "good", "hostname": "line-3"})
    assert st == 200 and r["ok"]
    assert dev.wait_for(lambda: dev.get("/api/status")[1]["network"]["mode"] == "sta")
    assert dev.get("/api/config")[1]["hostname"] == "line-3"


def test_portal_rejects_empty_ssid(device_factory):
    dev = device_factory(wifi={"ssid": "", "password": ""})
    assert dev.post("/api/wifi", {"ssid": "  "})[0] == 400


def test_long_press_opens_portal(device):
    assert device.get("/api/status")[1]["network"]["mode"] == "sta"
    device.post("/api/sim/button", {"pressed": True})
    time.sleep(2)
    assert device.get("/api/status")[1]["network"]["mode"] == "sta"  # short press: nothing
    device.post("/api/sim/button", {"pressed": False})
    device.post("/api/sim/button", {"pressed": True})
    assert device.wait_for(lambda: device.get("/api/status")[1]["network"]["mode"] == "portal", 8)
    device.post("/api/sim/button", {"pressed": False})
    assert device.get("/api/status")[1]["portal_reason"] == "button"
