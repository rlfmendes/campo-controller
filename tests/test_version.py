"""Firmware version and git commit: in the REST API and the web pages' footer."""
import os
import re
import subprocess
import sys

from conftest import ROOT, SRC

BUILD = {"CAMPO_COMMIT": "abc1234", "CAMPO_COMMIT_DATE": "2026-12-10", "CAMPO_DIRTY": "1"}
STAGED = os.path.isfile(os.path.join(SRC, "app", "build_info.py"))  # make test-stage


def test_build_in_status(device_factory):
    dev = device_factory(_env=BUILD)
    d = dev.get("/api/status")[1]["device"]
    b = d["build"]
    assert b["version"] == d["version"] and re.match(r"^\d+\.\d+\.\d+$", b["version"])
    if not STAGED:  # the emulator takes the commit from the environment (make sim)
        assert b == {"version": d["version"], "commit": "abc1234", "commit_date": "2026-12-10", "dirty": True}
    assert ("firmware " + d["version"]) in dev.output()


def test_unknown_commit(device_factory):
    dev = device_factory(_env={"CAMPO_COMMIT": "", "CAMPO_COMMIT_DATE": "", "CAMPO_DIRTY": "1"})
    b = dev.get("/api/status")[1]["device"]["build"]
    if not STAGED:
        assert b["commit"] is None and b["commit_date"] is None and b["dirty"] is False


def test_pages_have_a_version_footer(device):
    body = device.get("/dashboard", raw=True)[2]
    assert b'id="ver"' in body and b"fmtBuild(d)" in body
    body = device.get("/", raw=True)[2]  # setup page (portal.html) in STA mode too
    assert b'id="ver"' in body and b"Firmware v" in body


def _stage(tmp_path, env):
    out = tmp_path / "stage"
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "stage.py"), str(out)],
                   check=True, capture_output=True, env=env)
    ns = {}
    exec((out / "app" / "build_info.py").read_text(), ns)
    return ns


def test_stage_writes_build_info(tmp_path):
    ns = _stage(tmp_path, dict(os.environ, **BUILD))
    assert (ns["COMMIT"], ns["COMMIT_DATE"], ns["DIRTY"]) == ("abc1234", "2026-12-10", True)


def test_stage_reads_git(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CAMPO_")}
    ns = _stage(tmp_path, env)
    head = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    if head.returncode:  # not a git checkout (e.g. a source tarball)
        assert ns["COMMIT"] == ""
    else:
        assert ns["COMMIT"] == head.stdout.strip()
        assert re.match(r"^\d{4}-\d\d-\d\d$", ns["COMMIT_DATE"])
