# Web UI, captive-portal handling and the REST API.
from . import config
from .compat import asyncio
from .hw import NUM_RELAYS, NUM_INPUTS
from . import boards
from .boards import BOARD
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


def _same(a, b):
    """Compare a secret without returning early on the first wrong character."""
    if not isinstance(a, str):
        return False
    a, b = a.encode(), b.encode()
    diff = len(a) ^ len(b)
    for i in range(len(a)):
        diff |= a[i] ^ b[i % len(b)] if b else 1
    return diff == 0


def _hostname(v):
    """A DNS label: letters, digits and '-', 1-32 characters, no leading/trailing '-'.
    It is used in mDNS, DHCP, MQTT topics and Bluetooth advertising."""
    v = str(v).strip().lower()
    ok = 1 <= len(v) <= 32 and v[0] != "-" and v[-1] != "-"
    for c in v:
        if not ("a" <= c <= "z" or "0" <= c <= "9" or c == "-"):
            ok = False
    if not ok:
        raise HTTPError(400, "hostname: 1-32 letters, digits or '-'")
    return v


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
        return {"id": i + 1, "label": BOARD.OUTPUTS[i][1], "name": cfg["relay_names"][i], "state": io.get_relay(i)}

    def inp(i, v=None, s=None):
        if v is None:
            v = io.voltage(i)
            s = io.input_state(i, v)
        return {"id": i + 1, "label": BOARD.INPUTS[i][1], "name": cfg["input_names"][i], "voltage": v, "state": s}

    def inputs():
        return [inp(i, v, s) for i, (v, s) in enumerate(io.inputs())]

    def require_key(req):
        key = cfg["api_key"]
        if key and not _same(req.headers.get("x-api-key", req.query.get("key")), key):
            raise HTTPError(401, "missing or wrong X-API-Key")

    def opcua_url():
        return "opc.tcp://%s:%d" % (app.wifi.ip(), cfg["opcua_port"])

    # CORS: off by default, so a web page on another site can't read the
    # device or drive it from a visitor's browser. Set cors_origin to an
    # origin (https://dash.example) or "*" to let other web apps call the API.
    def cors_allowed(origin):
        allow = cfg["cors_origin"]
        return bool(origin) and bool(allow) and (allow == "*" or origin == allow)

    def extra_headers(req):
        origin = req.headers.get("origin")
        if cors_allowed(origin):
            return {"Access-Control-Allow-Origin": cfg["cors_origin"] if cfg["cors_origin"] == "*" else origin, "Vary": "Origin"}
        return None

    srv.extra_headers = extra_headers

    # -- captive portal hook -----------------------------------------
    def before(req):
        if req.method == "OPTIONS":
            if not cors_allowed(req.headers.get("origin")):
                return Response(b"", 204)
            return Response(
                b"",
                204,
                headers={
                    "Access-Control-Allow-Methods": "GET, PUT, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, X-API-Key",
                },
            )
        if req.method not in ("GET", "HEAD"):
            # Cross-site request forgery: browsers send Origin with every
            # cross-site POST/PUT, even a plain HTML form. Refuse writes from
            # a page on another site unless cors_origin allows it. Clients
            # without a browser (curl, scripts) send no Origin and pass.
            origin = req.headers.get("origin")
            if origin and origin.split("://", 1)[-1] != req.headers.get("host", "") and not cors_allowed(origin):
                return (403, {"error": "cross-site request refused (see cors_origin)"})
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
        modbus = {
            "tcp": mb["tcp"],
            "port": mb["port"],
            "unit": mb["unit"],
            "clients": app.modbus_tcp.clients if app.modbus_tcp else 0,
            "requests": app.modbus.requests,
            "map": boards.modbus_map(BOARD),
        }
        if BOARD.RS485:
            modbus["rtu"] = mb["rtu"]
            modbus["rtu_active"] = app.modbus_rtu is not None and app.modbus_rtu.uart is not None
            modbus["baud"] = mb["baud"]
            modbus["parity"] = mb["parity"]
        out = {
            "mqtt": app.mqtt.status(),
            "modbus": modbus,
            "ble": app.ble.status(),
            "automation": app.auto.status(),
            "watchdog": app.wdt is not None,
        }
        if BOARD.EXPANSIONS:
            out["expansions"] = len(app.expansions.items)
        return out

    @srv.route("GET", "/api/board")
    def get_board(req):
        return boards.describe(BOARD)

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
        try:
            count = int(body.get("count", 0)) if isinstance(body, dict) else 0
        except (TypeError, ValueError):
            raise HTTPError(400, "count must be a number")
        app.metrics.reset(i, count)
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
    def no_expansions():
        if not BOARD.EXPANSIONS:
            raise HTTPError(404, "the %s has no expansion port" % BOARD.MODEL)

    @srv.route("GET", "/api/expansions")
    def get_expansions(req):
        no_expansions()
        return {"items": app.expansions.list(), "error": app.expansions.error}

    @srv.route("PUT", "/api/expansions/<n>")
    def set_expansion(req):
        no_expansions()
        require_key(req)
        k = _index(req.params["n"], len(app.expansions.items) or 1)
        if k >= len(app.expansions.items):
            raise HTTPError(404, "no expansion %d" % (k + 1))
        body = req.json()
        if not isinstance(body, dict):
            raise HTTPError(400, "expected an object")
        try:
            app.expansions.set_digital(k, body.get("outputs", 0))
        except (TypeError, ValueError) as e:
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
            # hostname: mDNS (<name>.local), DHCP and Bluetooth pick it up at boot
            if k in ("hostname", "modbus", "ble", "ethernet", "watchdog") and cfg[k] != v:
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
            if k == "modbus" and v.get("rtu") and not BOARD.RS485:
                raise HTTPError(400, "the %s has no RS-485 port for Modbus RTU" % BOARD.MODEL)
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
            if k == "mqtt":
                for ch in "#+\0":
                    if ch in cur["prefix"]:
                        raise HTTPError(400, "mqtt.prefix may not contain # or +")
                if not 1 <= cur["port"] <= 65535:
                    raise HTTPError(400, "mqtt.port must be 1..65535")
            return cur
        if k == "hostname":
            return _hostname(v)
        if k == "ap":
            if not isinstance(v, dict):
                raise HTTPError(400, "ap must be an object")
            cur = dict(cfg["ap"])
            for kk, vv in v.items():
                if kk not in cur:
                    raise HTTPError(400, "unknown key ap.%s" % kk)
                if kk == "password" and isinstance(vv, bool):
                    continue  # "is set" flag echoed back
                cur[kk] = str(vv)
            if len(cur["ssid"]) > 32:
                raise HTTPError(400, "ap.ssid: up to 32 characters")
            if cur["password"] and not 8 <= len(cur["password"]) <= 63:
                raise HTTPError(400, "ap.password: 8 to 63 characters (WPA2), or empty for an open setup network")
            return cur
        if k == "cors_origin":
            v = str(v).strip().rstrip("/")
            if v and v != "*" and "://" not in v:
                raise HTTPError(400, "cors_origin: an origin such as https://dash.example, * or empty")
            return v[:128]
        # api_key, opcua_user, opcua_password
        v = str(v)
        if len(v) > 64:
            raise HTTPError(400, "%s: up to 64 characters" % k)
        return v

    # -- wifi ---------------------------------------------------------
    @srv.route("GET", "/api/wifi/scan")
    def scan(req):
        if app.wifi.mode == "portal" and not req.query.get("refresh"):
            return app.wifi.scan_cache
        return app.wifi.scan()

    @srv.route("POST", "/api/wifi")
    def set_wifi(req):
        if app.wifi.mode != "portal" or app.portal_reason == "connect_failed":
            # Reconfiguring from the LAN needs the key. So does the portal
            # that opens by itself when the saved WiFi is down (e.g. a router
            # outage): anyone in range could join it. The portal opened with
            # the USER button (someone at the device) or on a new device
            # stays open.
            require_key(req)
        body = req.json()
        ssid = (body.get("ssid") or "").strip() if isinstance(body, dict) else ""
        if not ssid or len(ssid) > 32:
            raise HTTPError(400, "ssid is required (up to 32 characters)")
        password = body.get("password") or ""
        if not isinstance(password, str) or len(password) > 64:
            raise HTTPError(400, "password must be a string of up to 64 characters")
        if body.get("hostname"):
            cfg["hostname"] = _hostname(body["hostname"])
        asyncio.create_task(app.apply_wifi(ssid, password))
        return {"ok": True, "message": "Saved. The device is joining '%s'." % ssid, "hostname": cfg["hostname"]}

    @srv.route("POST", "/api/reboot")
    def reboot(req):
        require_key(req)

        async def later():
            await asyncio.sleep(1)
            app.reboot()

        asyncio.create_task(later())
        return {"ok": True}

    @srv.route("POST", "/api/factory-reset")
    def factory_reset(req):
        # Same protection as every other setting (API key, cross-site check
        # in before()), plus an explicit confirmation in the body so a stray
        # or replayed POST can't wipe the device.
        require_key(req)
        body = req.json()
        if not isinstance(body, dict) or body.get("confirm") != "factory-reset":
            raise HTTPError(400, 'send {"confirm": "factory-reset"} to erase all settings')

        async def later():
            await asyncio.sleep(1)  # let the response go out first
            app.factory_reset()

        asyncio.create_task(later())
        return {
            "ok": True,
            "message": "Erasing all settings. The device restarts into setup mode: join the %s WiFi network." % app.wifi.default_ap_ssid,
            "setup_network": app.wifi.default_ap_ssid,
        }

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
