#!/usr/bin/env bash
# Copy the firmware app to the Opta over USB with mpremote.
#
#   scripts/deploy.sh          copy .py sources
#   scripts/deploy.sh --mpy    precompile app/*.py to .mpy first (faster boot,
#                              less RAM); needs mpy-cross matching the device
#
# config.json on the device is never overwritten.
# Set MPREMOTE_PORT=/dev/ttyACM0 to pick a specific device.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/src"
MP=(mpremote)
[ -n "${MPREMOTE_PORT:-}" ] && MP+=(connect "$MPREMOTE_PORT")
command -v mpremote >/dev/null || { echo "mpremote missing: pip install mpremote" >&2; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -r "$SRC/app" "$SRC/www" "$SRC/main.py" "$SRC/boot.py" "$STAGE/"
find "$STAGE" -name '__pycache__' -prune -exec rm -rf {} +

if [ "${1:-}" = "--mpy" ]; then
  CROSS="$(command -v mpy-cross || echo "$ROOT/.tools/mpy-cross")"
  [ -x "$CROSS" ] || { echo "mpy-cross not found (make emulator builds one)" >&2; exit 1; }
  for f in "$STAGE"/app/*.py; do
    [ "$(basename "$f")" = "__init__.py" ] && continue
    "$CROSS" -march=armv7emdp "$f" && rm "$f"
  done
fi

echo ">> stopping running program"
"${MP[@]}" exec "pass" >/dev/null 2>&1 || true
echo ">> removing old app files"
"${MP[@]}" exec "
import os
def rm(p):
    try:
        if os.stat(p)[0] & 0x4000:
            for f in os.listdir(p): rm(p+'/'+f)
            os.rmdir(p)
        else: os.remove(p)
    except OSError: pass
rm('app'); rm('www')
" || true
echo ">> copying"
cd "$STAGE"
"${MP[@]}" cp -r app www main.py boot.py :
echo ">> resetting"
"${MP[@]}" reset
echo ">> deployed. Watch the log with: mpremote repl"
