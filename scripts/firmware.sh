#!/usr/bin/env bash
# Firmware helpers (the build itself is scripts/build-firmware.sh).
#
#   scripts/firmware.sh latest            newest stable MicroPython release (Opta download page)
#   scripts/firmware.sh flash <file.dfu>  flash a .dfu with dfu-util (double-press RESET)
#   scripts/firmware.sh device-version    MicroPython version running on the board
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BOARD=ARDUINO_OPTA
PAGE="https://micropython.org/download/$BOARD/"

die() { echo "error: $*" >&2; exit 1; }

# All stable .dfu paths on the download page, oldest first.
releases() {
  curl -fsSL "$PAGE" | grep -oE "/resources/firmware/$BOARD-[0-9]+-v[0-9.]+\.dfu" | sort -u -t- -k2,2n
}

latest() { releases | tail -1 | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+'; }

flash() {
  local file="${1:-}"
  [ -f "$file" ] || die "usage: $0 flash <file.dfu>"
  command -v dfu-util >/dev/null || die "dfu-util missing (apt install dfu-util / brew install dfu-util)"
  # A running MicroPython board can be sent to the bootloader over USB.
  local mpr="mpremote"
  [ -x "$(dirname "$0")/../${VENV:-.venv}/bin/mpremote" ] && mpr="$(dirname "$0")/../${VENV:-.venv}/bin/mpremote"
  if command -v "$mpr" >/dev/null && ! dfu-util -l 2>/dev/null | grep -q '\[2341:'; then
    "$mpr" connect auto exec "import machine; machine.bootloader()" >/dev/null 2>&1 &
    sleep 3
  fi
  echo ">> waiting for the board in bootloader mode. If nothing happens, double-press"
  echo "   the RESET button (the green LED starts fading in and out; on the GIGA, double-press its blue RESET button)."
  local dev=""
  for _ in $(seq 120); do
    dev="$(dfu-util -l 2>/dev/null | grep -oE '\[2341:[0-9a-f]{4}\]' | head -1 | tr -d '[]')" || true
    [ -n "$dev" ] && break
    sleep 1
  done
  [ -n "$dev" ] || die "no board in bootloader mode after 2 minutes (double-press RESET; in a container, USB must be passed through)"
  echo ">> flashing $(basename "$file") to $dev"
  # ":leave" makes the bootloader jump to the new firmware when done.
  local log
  log="$(mktemp)"
  dfu-util -w -a 0 -d "$dev" -s :leave -D "$file" 2>&1 | tee "$log" || true
  # dfu-util may report an error as the board detaches; only the download matters.
  grep -q "Download done" "$log" || { rm -f "$log"; die "flashing failed (see output above)"; }
  rm -f "$log"
  echo ">> flashed. Settings (config.json) on the board are kept."
  echo "   If the green LED keeps fading, press RESET once to start the new firmware."
}

device_version() {
  command -v mpremote >/dev/null || die "mpremote missing (pip install mpremote)"
  mpremote exec "import sys,os;print('v%d.%d.%d'%sys.implementation.version[:3], os.uname().machine)"
}

cmd="${1:-}"; shift || true
case "$cmd" in
  latest) latest ;;
  flash) flash "${1:-}" ;;
  device-version) device_version ;;
  *) sed -n '2,6p' "$0"; exit 1 ;;
esac
