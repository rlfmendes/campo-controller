def test_io_snapshot(device):
    st, io = device.get("/api/io")
    assert st == 200
    assert [o["id"] for o in io["outputs"]] == [1, 2, 3, 4]
    assert len(io["inputs"]) == 8
    assert io["button"] is False


def test_set_single_output(device):
    st, out = device.put("/api/outputs/2", {"state": True})
    assert st == 200 and out == {"id": 2, "label": "Q2", "name": "Relay 2", "state": True}
    assert device.get("/api/outputs/2")[1]["state"] is True
    st, out = device.post("/api/outputs/2", {"state": "toggle"})
    assert out["state"] is False
    st, out = device.put("/api/outputs/2?state=on", None)
    assert out["state"] is True


def test_set_all_outputs(device):
    st, outs = device.put("/api/outputs", {"states": [True, None, "toggle", 0]})
    assert st == 200
    assert [o["state"] for o in outs] == [True, False, True, False]


def test_output_validation(device):
    assert device.put("/api/outputs/9", {"state": True})[0] == 404
    assert device.put("/api/outputs/x", {"state": True})[0] == 400
    assert device.put("/api/outputs/1", {"state": "maybe"})[0] == 400
    assert device.put("/api/outputs/1", b"{nope")[0] == 400
    assert device.request("DELETE", "/api/outputs/1")[0] == 405
    assert device.get("/api/nothing")[0] == 404


def test_inputs_and_threshold(device):
    device.post("/api/sim/inputs", {"voltages": [0, 3.2, 7.5, 10, None, 0, 0, 24]})
    st, ins = device.get("/api/inputs")
    assert [i["voltage"] for i in ins][:4] == [0.0, 3.2, 7.5, 10.0]
    assert [i["state"] for i in ins] == [False, False, True, True, False, False, False, True]
    device.put("/api/config", {"input_threshold": 3.0})
    assert device.get("/api/inputs/2")[1]["state"] is True


def test_config_and_names(device):
    st, cfg = device.put("/api/config", {"relay_names": ["Pump", "Fan", "Light", "Valve"]})
    assert st == 200 and cfg["relay_names"][0] == "Pump"
    assert device.get("/api/outputs/1")[1]["name"] == "Pump"
    assert device.put("/api/config", {"wifi": {}})[0] == 400  # not editable here
    assert device.put("/api/config", {"relay_names": ["only one"]})[0] == 400


def test_api_key(device):
    device.put("/api/config", {"api_key": "s3cret"})
    st, cfg = device.get("/api/config")
    assert cfg["api_key"] is True  # never leaks the value
    assert device.put("/api/outputs/1", {"state": True})[0] == 401
    assert device.put("/api/outputs/1", {"state": True}, headers={"X-API-Key": "s3cret"})[0] == 200
    assert device.put("/api/outputs/1?key=s3cret", {"state": False})[0] == 200
    assert device.get("/api/io")[0] == 200  # reads stay open


def test_status(device):
    st, s = device.get("/api/status")
    assert s["network"]["mode"] == "sta"
    assert s["device"]["simulated"] is True
    assert s["opcua"]["url"].endswith(":%d" % device.opcua_port)


def test_pages_and_cors(device):
    st, hdrs, body = device.get("/", raw=True)
    assert st == 200 and b"Campo Controller" in body and hdrs["Content-Type"].startswith("text/html")
    st, hdrs, body = device.get("/setup", raw=True)
    assert b"Connect your Campo Controller" in body
    st, hdrs, body = device.request("OPTIONS", "/api/outputs/1", raw=True)
    assert st == 204 and "Access-Control-Allow-Methods" not in hdrs  # CORS is off by default
    device.put("/api/config", {"cors_origin": "*"})
    st, hdrs, body = device.request("OPTIONS", "/api/outputs/1", headers={"Origin": "http://x.example"}, raw=True)
    assert st == 204 and "PUT" in hdrs["Access-Control-Allow-Methods"]
    assert device.get("/favicon.ico", raw=True)[1]["Content-Type"] == "image/svg+xml"
    st, hdrs, body = device.get("/static/logo.svg", raw=True)
    assert st == 200 and b"LAND AUTOMATION" in body  # plain for clients without gzip


def test_gzip_pages(device):
    import gzip

    st, hdrs, body = device.get("/", raw=True, headers={"Accept-Encoding": "gzip, deflate"})
    assert st == 200
    if hdrs.get("Content-Encoding") == "gzip":  # firmware tree: pages stored compressed
        body = gzip.decompress(body)
    assert b"Campo Controller" in body
    assert device.get("/static/..%2Fmain.py", raw=True)[0] == 404
