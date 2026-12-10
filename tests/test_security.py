# Security behaviour of the REST API: CSRF, CORS, the setup portal and input checks.


def test_cross_site_writes_are_refused(device):
    st, _ = device.post("/api/outputs/1", {"state": True}, headers={"Origin": "http://evil.example"})
    assert st == 403
    assert device.get("/api/outputs/1")[1]["state"] is False
    # the dashboard itself (same origin) and clients without a browser still work
    host = "127.0.0.1:%d" % device.http_port
    assert device.post("/api/outputs/1", {"state": True}, headers={"Origin": "http://" + host})[0] == 200
    assert device.post("/api/outputs/1", {"state": False})[0] == 200


def test_cors_off_by_default_and_configurable(device):
    st, hdrs, _ = device.request("GET", "/api/io", headers={"Origin": "http://dash.example"}, raw=True)
    assert "access-control-allow-origin" not in {k.lower() for k in hdrs}
    assert device.put("/api/config", {"cors_origin": "http://dash.example"})[0] == 200
    st, hdrs, _ = device.request("GET", "/api/io", headers={"Origin": "http://dash.example"}, raw=True)
    assert {k.lower(): v for k, v in hdrs.items()}["access-control-allow-origin"] == "http://dash.example"
    assert device.post("/api/outputs/2", {"state": True}, headers={"Origin": "http://dash.example"})[0] == 200
    assert device.post("/api/outputs/2", {"state": True}, headers={"Origin": "http://other.example"})[0] == 403
    assert device.put("/api/config", {"cors_origin": "not an origin"})[0] == 400


def test_api_key(device):
    assert device.put("/api/config", {"api_key": "s3cret-key"})[0] == 200
    assert device.put("/api/outputs/1", {"state": True})[0] == 401
    assert device.put("/api/outputs/1", {"state": True}, headers={"X-API-Key": "s3cret-kez"})[0] == 401
    assert device.put("/api/outputs/1", {"state": True}, headers={"X-API-Key": "s3cret"})[0] == 401
    assert device.put("/api/outputs/1", {"state": True}, headers={"X-API-Key": "s3cret-key"})[0] == 200
    cfg = device.get("/api/config")[1]
    assert cfg["api_key"] is True  # never sent back


def test_portal_after_wifi_failure_needs_key(device_factory):
    dev = device_factory(wifi={"ssid": "bad-network", "password": "x"}, api_key="k3y")
    assert dev.get("/api/status")[1]["portal_reason"] == "connect_failed"
    assert dev.post("/api/wifi", {"ssid": "SimNet", "password": "good"})[0] == 401
    assert dev.post("/api/wifi", {"ssid": "SimNet", "password": "good"}, headers={"X-API-Key": "k3y"})[0] == 200


def test_new_device_portal_needs_no_key(device_factory):
    dev = device_factory(wifi={"ssid": "", "password": ""}, api_key="k3y")
    assert dev.post("/api/wifi", {"ssid": "SimNet", "password": "good"})[0] == 200


def test_input_validation(device):
    for bad in ("<script>", "a b", "-x", "x" * 40, ""):
        assert device.put("/api/config", {"hostname": bad})[0] == 400, bad
    assert device.put("/api/config", {"hostname": "Pump-House-2"})[1]["hostname"] == "pump-house-2"
    assert device.put("/api/config", {"mqtt": {"prefix": "farm/#"}})[0] == 400
    assert device.put("/api/config", {"api_key": "x" * 65})[0] == 400
    assert device.put("/api/config", {"ap": {"password": "short"}})[0] == 400
    st, cfg = device.put("/api/config", {"ap": {"password": "longenough"}})
    assert st == 200 and cfg["ap"]["password"] is True
    assert device.put("/api/counters/1", {"count": "x"})[0] == 400


def test_header_flood_is_refused(device):
    hdrs = {"X-Pad-%d" % i: "x" for i in range(60)}
    assert device.request("GET", "/api/io", headers=hdrs)[0] == 400
