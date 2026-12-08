# Web UI, captive-portal handling and the REST API.
from . import config
from .compat import asyncio
from .hw import NUM_RELAYS, NUM_INPUTS
from .http import Server, File, HTTPError, Response, redirect

WWW = "www"  # relative to the firmware root (cwd)

# URLs operating systems probe to detect a captive portal.
CAPTIVE_PROBES = (
    "/generate_204",
    "/gen_204",
    "/hotspot-detect.html",
    "/library/test/success.html",
    "/connecttest.txt",
    "/ncsi.txt",
    "/redirect",
    "/canonical.html",
    "/success.txt",
    "/fwlink",
)


try:
    from .assets import FILES as ASSETS  # frozen firmware: pages built in
except ImportError:
    ASSETS = None  # emulator / file deploy: serve from www/


def _gunzip(body):
    import io
    import deflate

    with deflate.DeflateIO(io.BytesIO(body), deflate.GZIP) as f:
        return f.read()


def _www(req, name, cache=False):
    if ASSETS is None:
        return File(WWW + "/" + name, cache=cache)
    if name not in ASSETS:
        raise HTTPError(404)
    ctype, gz, body = ASSETS[name]
    hdrs = {"Cache-Control": "max-age=300" if cache else "no-store"}
    if gz:
        hdrs["Vary"] = "Accept-Encoding"
        if "gzip" in req.headers.get("accept-encoding", ""):
            hdrs["Content-Encoding"] = "gzip"
        else:
            try:
                body = _gunzip(body)
            except Exception:  # no deflate module: every browser takes gzip anyway
                hdrs["Content-Encoding"] = "gzip"
    return Response(body, 200, ctype, hdrs)


def _index(raw, count):
    try:
        i = int(raw)
    except ValueError:
        raise HTTPError(400, "index must be a number")
    if not 1 <= i <= count:
        raise HTTPError(404, "index out of range 1..%d" % count)
    return i - 1


_SKIP = object()


def _parse_state(value, current):
    if value == "toggle":
        return not current
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        v = value.lower()
        if v in ("1", "on", "true", "high"):
            return True
        if v in ("0", "off", "false", "low"):
            return False
    raise HTTPError(400, "state must be true/false/'toggle'")


def build_server(app):
    srv = Server()
    io = app.io
    cfg = app.cfg

    # -- helpers ------------------------------------------------------
    def output(i):
        return {"id": i + 1, "name": cfg["relay_names"][i], "state": io.get_relay(i)}

    def inp(i, v=None, s=None):
        if v is None:
            v = io.voltage(i)
            s = io.input_state(i, v)
        return {"id": i + 1, "name": cfg["input_names"][i], "voltage": v, "state": s}

    def inputs():
        return [inp(i, v, s) for i, (v, s) in enumerate(io.inputs())]

    def require_key(req):
        key = cfg["api_key"]
        if key and req.headers.get("x-api-key", req.query.get("key")) != key:
            raise HTTPError(401, "missing or wrong X-API-Key")

    def opcua_url():
        return "opc.tcp://%s:%d" % (app.wifi.ip(), cfg["opcua_port"])

    # CORS so other web apps / dashboards can call the REST API.
    srv.default_headers = {"Access-Control-Allow-Origin": "*"}

    # -- captive portal hook -----------------------------------------
    def before(req):
        if req.method == "OPTIONS":
            return Response(
                b"",
                204,
                headers={
                    "Access-Control-Allow-Methods": "GET, PUT, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, X-API-Key",
                },
            )
        if app.wifi.mode != "portal":
            return None
        app.portal_touched = app.portal_touched or req.path.startswith("/api/wifi")
        ip = app.wifi.ip()
        host = req.host
        if req.path in CAPTIVE_PROBES or (
            host and host not in (ip, cfg["hostname"], cfg["hostname"] + ".local", "localhost", "127.0.0.1")
        ):
            return redirect("http://%s/" % ip)
        return None

    srv.before = before

    # -- pages --------------------------------------------------------
    @srv.route("GET", "/")
    def index(req):
        return _www(req, "portal.html" if app.wifi.mode == "portal" else "index.html")

    @srv.route("GET", "/dashboard")
    def dashboard(req):
        return _www(req, "index.html")

    @srv.route("GET", "/setup")
    def setup(req):
        return _www(req, "portal.html")

    @srv.route("GET", "/favicon.ico")
    def favicon(req):
        return _www(req, "mark.svg", cache=True)

    @srv.route("GET", "/static/<name>")
    def static(req):
        name = req.params["name"]
        if "/" in name or name.startswith("."):
            raise HTTPError(404)
        return _www(req, name, cache=True)

    # -- status -------------------------------------------------------
    @srv.route("GET", "/api/status")
    def status(req):
        return {
            "device": app.device_info(),
            "network": app.wifi.status(),
            "portal_reason": app.portal_reason if app.wifi.mode == "portal" else "",
            "opcua": {
                "url": opcua_url(),
                "sessions": app.opcua.session_count() if app.opcua else 0,
                "auth": "username" if cfg["opcua_user"] else "anonymous",
            },
            "auth_required": bool(cfg["api_key"]),
            "services": services(),
        }

    def services():
        mb = cfg["modbus"]
        return {
            "mqtt": app.mqtt.status(),
            "modbus": {
                "tcp": mb["tcp"],
                "port": mb["port"],
                "unit": mb["unit"],
                "clients": app.modbus_tcp.clients if app.modbus_tcp else 0,
                "rtu": mb["rtu"],
                "rtu_active": app.modbus_rtu is not None and app.modbus_rtu.uart is not None,
                "baud": mb["baud"],
                "parity": mb["parity"],
                "requests": app.modbus.requests,
            },
            "ble": app.ble.status(),
            "automation": app.auto.status(),
            "expansions": len(app.expansions.items),
            "watchdog": app.wdt is not None,
        }

    @srv.route("GET", "/api/services")
    def get_services(req):
        return services()

    @srv.route("GET", "/api/io")
    def all_io(req):
        return {
            "outputs": [output(i) for i in range(NUM_RELAYS)],
            "inputs": inputs(),
            "button": io.button(),
            "uptime": app.uptime(),
            "counters": [app.metrics.counter(i) for i in range(NUM_INPUTS)],
            "leds": app.leds.state(),
        }

    # -- front LEDs ---------------------------------------------------
    @srv.route("GET", "/api/leds")
    def get_leds(req):
        return app.leds.state()

    @srv.route("POST", "/api/identify")
    def identify(req):
        require_key(req)
        body = req.json()
        secs = body.get("seconds", 10) if isinstance(body, dict) else 10
        try:
            secs = max(0, min(120, float(secs)))
        except (TypeError, ValueError):
            raise HTTPError(400, "seconds must be a number")
        app.leds.identify(secs)
        return app.leds.state()

    # -- outputs ------------------------------------------------------
    @srv.route("GET", "/api/outputs")
    def get_outputs(req):
        return [output(i) for i in range(NUM_RELAYS)]

    @srv.route("GET", "/api/outputs/<n>")
    def get_output(req):
        return output(_index(req.params["n"], NUM_RELAYS))

    def set_output(req):
        require_key(req)
        i = _index(req.params["n"], NUM_RELAYS)
        body = req.json()
        if isinstance(body, dict):
            value = body.get("state", req.query.get("state"))
        else:
            value = body
        if value is None:
            value = req.query.get("state")
        if value is None:
            raise HTTPError(400, "missing 'state'")
        app.set_relay(i, _parse_state(value, io.get_relay(i)))
        return output(i)

    srv.route("PUT", "/api/outputs/<n>")(set_output)
    srv.route("POST", "/api/outputs/<n>")(set_output)

    def set_outputs(req):
        require_key(req)
        body = req.json()
        states = body.get("states") if isinstance(body, dict) else body
        if not isinstance(states, list) or len(states) > NUM_RELAYS:
            raise HTTPError(400, "expected {'states': [..up to %d values..]}" % NUM_RELAYS)
        new = [_parse_state(v, io.get_relay(i)) if v is not None else io.get_relay(i) for i, v in enumerate(states)]
        for i, s in enumerate(new):
            app.set_relay(i, s)
        return [output(i) for i in range(NUM_RELAYS)]

    srv.route("PUT", "/api/outputs")(set_outputs)
    srv.route("POST", "/api/outputs")(set_outputs)

    # -- inputs -------------------------------------------------------
    @srv.route("GET", "/api/inputs")
    def get_inputs(req):
        return inputs()

    @srv.route("GET", "/api/inputs/<n>")
    def get_input(req):
        return inp(_index(req.params["n"], NUM_INPUTS))

    # -- counters & history -------------------------------------------
    @srv.route("GET", "/api/counters")
    def get_counters(req):
        return [dict(app.metrics.counter(i), id=i + 1, name=cfg["input_names"][i]) for i in range(NUM_INPUTS)]

    @srv.route("PUT", "/api/counters/<n>")
    def set_counter(req):
        require_key(req)
        i = _index(req.params["n"], NUM_INPUTS)
        body = req.json()
        app.metrics.reset(i, int(body.get("count", 0)) if isinstance(body, dict) else 0)
        app.mqtt.notify("counter:%d" % i)
        return app.metrics.counter(i)

    @srv.route("POST", "/api/counters/reset")
    def reset_counters(req):
        require_key(req)
        app.metrics.reset()
        for i in range(NUM_INPUTS):
            app.mqtt.notify("counter:%d" % i)
        return get_counters(req)

    @srv.route("GET", "/api/history")
    def history(req):
        return app.metrics.history()

    # -- automation ---------------------------------------------------
    @srv.route("GET", "/api/automation")
    def get_automation(req):
        st = app.auto.status()
        st["tz_offset"] = cfg["tz_offset"]
        st["schedules"] = cfg["schedules"]
        st["rules"] = cfg["rules"]
        return st

    def put_list(key, validate):
        def handler(req):
            require_key(req)
            try:
                cfg[key] = validate(req.json())
            except (ValueError, KeyError, TypeError) as e:
                raise HTTPError(400, str(e))
            config.save(cfg)
            app.auto.reset()
            return cfg[key]

        return handler

    from .automation import validate_schedules, validate_rules

    srv.route("PUT", "/api/schedules")(put_list("schedules", validate_schedules))
    srv.route("PUT", "/api/rules")(put_list("rules", validate_rules))

    # -- expansions ---------------------------------------------------
    @srv.route("GET", "/api/expansions")
    def get_expansions(req):
        return {"items": app.expansions.list(), "error": app.expansions.error}

    @srv.route("PUT", "/api/expansions/<n>")
    def set_expansion(req):
        require_key(req)
        k = _index(req.params["n"], len(app.expansions.items) or 1)
        if k >= len(app.expansions.items):
            raise HTTPError(404, "no expansion %d" % (k + 1))
        body = req.json()
        try:
            app.expansions.set_digital(k, body.get("outputs", 0))
        except ValueError as e:
            raise HTTPError(400, str(e))
        return app.expansions.list()[k]

    # -- configuration ------------------------------------------------
    @srv.route("GET", "/api/config")
    def get_config(req):
        return config.public(cfg)

    @srv.route("PUT", "/api/config")
    def put_config(req):
        require_key(req)
        body = req.json()
        if not isinstance(body, dict):
            raise HTTPError(400, "expected an object")
        restart = False
        for k, v in body.items():
            if k not in config.EDITABLE:
                raise HTTPError(400, "unknown or read-only key: %s" % k)
            try:
                v = _clean(k, v)
            except HTTPError:
                raise
            except Exception as e:
                raise HTTPError(400, "%s: %s" % (k, e))
            if v is _SKIP:
                continue
            if k in ("modbus", "ble", "ethernet", "watchdog") and cfg[k] != v:
                restart = True
            cfg[k] = v
        config.save(cfg)
        if "mqtt" in body:
            app.mqtt.restart()
        if "schedules" in body or "rules" in body:
            app.auto.reset()
        out = config.public(cfg)
        out["restart_required"] = restart
        return out

    def _clean(k, v):
        if k in ("relay_names", "input_names"):
            n = NUM_RELAYS if k == "relay_names" else NUM_INPUTS
            if not isinstance(v, list) or len(v) != n:
                raise HTTPError(400, "%s needs %d names" % (k, n))
            return [str(x)[:32] for x in v]
        if k == "input_threshold":
            return float(v)
        if k in ("portal_timeout", "connect_timeout", "tz_offset", "counter_save_minutes"):
            return int(v)
        if k in ("watchdog", "ethernet"):
            return bool(v)
        if k == "counter_scale":
            if not isinstance(v, list) or len(v) != NUM_INPUTS:
                raise HTTPError(400, "counter_scale needs %d numbers" % NUM_INPUTS)
            return [float(x) for x in v]
        if k == "counter_unit":
            if not isinstance(v, list) or len(v) != NUM_INPUTS:
                raise HTTPError(400, "counter_unit needs %d strings" % NUM_INPUTS)
            return [str(x)[:8] for x in v]
        if k == "schedules":
            from .automation import validate_schedules

            return validate_schedules(v)
        if k == "rules":
            from .automation import validate_rules

            return validate_rules(v)
        if k in ("modbus", "mqtt", "ble"):
            if not isinstance(v, dict):
                raise HTTPError(400, "%s must be an object" % k)
            cur = dict(cfg[k])
            for kk, vv in v.items():
                if kk not in cur:
                    raise HTTPError(400, "unknown key %s.%s" % (k, kk))
                if kk == "password" and isinstance(vv, bool):
                    continue  # the UI echoes the "is set" flag: keep the stored one
                old = cur[kk]
                cur[kk] = bool(vv) if isinstance(old, bool) else int(vv) if isinstance(old, int) else str(vv)[:64]
            if k == "modbus":
                if cur["parity"] not in ("N", "E", "O"):
                    raise HTTPError(400, "modbus.parity must be N, E or O")
                if not 1 <= cur["unit"] <= 247:
                    raise HTTPError(400, "modbus.unit must be 1..247")
            return cur
        return str(v)

    # -- wifi ---------------------------------------------------------
    @srv.route("GET", "/api/wifi/scan")
    def scan(req):
        if app.wifi.mode == "portal" and not req.query.get("refresh"):
            return app.wifi.scan_cache
        return app.wifi.scan()

    @srv.route("POST", "/api/wifi")
    def set_wifi(req):
        if app.wifi.mode != "portal":
            require_key(req)  # reconfiguring from the LAN needs the key
        body = req.json()
        ssid = (body.get("ssid") or "").strip() if isinstance(body, dict) else ""
        if not ssid:
            raise HTTPError(400, "ssid is required")
        if body.get("hostname"):
            cfg["hostname"] = str(body["hostname"])[:32]
        asyncio.create_task(app.apply_wifi(ssid, body.get("password") or ""))
        return {"ok": True, "message": "Saved. The device is joining '%s'." % ssid, "hostname": cfg["hostname"]}

    @srv.route("POST", "/api/reboot")
    def reboot(req):
        require_key(req)

        async def later():
            await asyncio.sleep(1)
            app.reboot()

        asyncio.create_task(later())
        return {"ok": True}

    # -- emulator only ------------------------------------------------
    if app.sim:

        @srv.route("POST", "/api/sim/inputs")
        def sim_inputs(req):
            body = req.json()
            for i, v in enumerate(body.get("voltages", [])[:NUM_INPUTS]):
                if v is not None:
                    io.sim_voltages[i] = float(v)
            return inputs()

        @srv.route("POST", "/api/sim/button")
        def sim_button(req):
            io.sim_button = bool(req.json().get("pressed"))
            return {"button": io.sim_button}

    return srv
