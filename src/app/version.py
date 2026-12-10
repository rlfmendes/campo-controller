# Firmware version and the git commit it was built from.
#
# VERSION is bumped by hand for a release. The commit comes from
#   - on a device (or build/stage): app/build_info.py, which
#     scripts/stage.py writes when the firmware is built
#   - in the emulator (make sim): $CAMPO_COMMIT, $CAMPO_COMMIT_DATE and
#     $CAMPO_DIRTY, which the Makefile sets from git
# Without either (a copy of src/ outside git), the commit is unknown.
from .compat import getenv

VERSION = "1.2.0"

try:
    from .build_info import COMMIT, COMMIT_DATE, DIRTY
except ImportError:
    COMMIT = getenv("CAMPO_COMMIT", "") or ""
    COMMIT_DATE = getenv("CAMPO_COMMIT_DATE", "") or ""
    DIRTY = getenv("CAMPO_DIRTY", "") in ("1", "true", "yes")


def build():
    """What the web pages show in their footer and REST clients get in
    /api/status and /api/board: {"version", "commit", "commit_date", "dirty"}.
    commit is a short hash, or None when unknown."""
    return {
        "version": VERSION,
        "commit": COMMIT or None,
        "commit_date": COMMIT_DATE or None,
        "dirty": bool(COMMIT) and DIRTY,
    }


def label():
    """One line for logs and OPC UA's BuildNumber: 1.2.0+abc1234[-dirty]."""
    if not COMMIT:
        return VERSION
    return VERSION + "+" + COMMIT + ("-dirty" if DIRTY else "")
