"""Start the firmware in the emulator (MicroPython unix port, or CPython as a
fallback) with a temporary config and free ports, then test it over the
network exactly like a client would talk to a real Opta."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# CAMPO_SRC=build/stage tests the firmware-shaped tree (pages embedded in app/assets.py)
SRC = os.path.abspath(os.environ.get("CAMPO_SRC") or os.path.join(ROOT, "src"))


def interpreter():
    """CAMPO_PY overrides; otherwise prefer MicroPython so tests match the device."""
    env = os.environ.get("CAMPO_PY")
    if env:
        return env
    for cand in ("micropython", os.path.join(ROOT, ".tools", "%s-%s" % (os.uname().sysname, os.uname().machine), "micropython")):
        path = shutil.which(cand) or (cand if os.path.isfile(cand) else None)
        if path:
            return path
    return sys.executable


def free_port(kind=socket.SOCK_STREAM):
    s = socket.socket(socket.AF_INET, kind)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Device:
    def __init__(self, _env=None, _files=None, **cfg):
        # free_port() releases the port before the device binds it, so
        # another socket (e.g. a test's outgoing connection) can take it in
        # between. Start again on fresh ports when that happens.
        for attempt in range(3):
            try:
                self._start(_env, _files, cfg)
                return
            except RuntimeError as e:
                if "EADDRINUSE" not in str(e) or attempt == 2:
                    raise
                self.log.close()

    def _start(self, _env, _files, cfg):
        self.dir = tempfile.mkdtemp(prefix="campo-sim-")
        self.http_port = free_port()
        self.opcua_port = free_port()
        self.dns_port = free_port(socket.SOCK_DGRAM)
        self.modbus_port = free_port()
        conf = {
            "modbus": {"tcp": True, "port": self.modbus_port, "rtu": False, "baud": 19200, "parity": "E", "unit": 1},
            "http_port": self.http_port,
            "opcua_port": self.opcua_port,
            "dns_port": self.dns_port,
            "connect_timeout": 2,
            "wifi": {"ssid": "SimNet", "password": "secret"},
        }
        conf.update(cfg)
        self.config_path = os.path.join(self.dir, "config.json")
        with open(self.config_path, "w") as f:
            json.dump(conf, f)
        for name, text in (_files or {}).items():  # other files on the device's flash
            with open(os.path.join(self.dir, name), "w") as f:
                f.write(text)
        self.log_path = os.path.join(self.dir, "device.log")
        self.log = open(self.log_path, "w")
        env = dict(os.environ, CAMPO_CONFIG=self.config_path, MICROPYPATH=SRC + ":.frozen", CAMPO_HISTORY_STEP="1")
        env.update(_env or {})
        self.proc = subprocess.Popen(
            [interpreter(), "main.py"], cwd=SRC, env=env, stdout=self.log, stderr=subprocess.STDOUT
        )
        self.base = "http://127.0.0.1:%d" % self.http_port
        self.opcua_url = "opc.tcp://127.0.0.1:%d" % self.opcua_port
        self._wait()

    def _wait(self):
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError("device exited:\n" + self.output())
            try:
                with socket.create_connection(("127.0.0.1", self.opcua_port), 0.2):
                    return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("device did not start:\n" + self.output())

    def output(self):
        self.log.flush()
        with open(self.log_path) as f:
            return f.read()

    def request(self, method, path, body=None, headers=None, raw=False):
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(req, timeout=5) as r:
                status, hdrs, payload = r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            status, hdrs, payload = e.code, dict(e.headers), e.read()
        if raw:
            return status, hdrs, payload
        try:
            return status, json.loads(payload) if payload else None
        except ValueError:
            return status, payload

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def put(self, path, body, **kw):
        return self.request("PUT", path, body, **kw)

    def post(self, path, body, **kw):
        return self.request("POST", path, body, **kw)

    def wait_for(self, pred, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            time.sleep(0.1)
        return False

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()
        shutil.rmtree(self.dir, ignore_errors=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


@pytest.fixture
def device_factory():
    devs = []

    def make(_env=None, _files=None, **cfg):
        d = Device(_env, _files, **cfg)
        devs.append(d)
        return d

    yield make
    for d in devs:
        d.stop()


@pytest.fixture
def device(device_factory):
    return device_factory()


def pytest_report_header(config):
    return "firmware interpreter: " + interpreter()
