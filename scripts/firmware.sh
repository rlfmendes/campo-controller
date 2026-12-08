#!/usr/bin/env bash
# Manage the MicroPython firmware on the Arduino Opta.
#
#   scripts/firmware.sh latest                 show newest stable release on micropython.org
#   scripts/firmware.sh download [vX.Y.Z]      download the official .dfu into firmware/
#   scripts/firmware.sh build [vX.Y.Z|branch]  build it from source (needs gcc-arm-none-eabi)
#   scripts/firmware.sh flash <file.dfu>       flash a .dfu with dfu-util
#   scripts/firmware.sh device-version         print the version running on the Opta
#   scripts/firmware.sh upgrade [vX.Y.Z]       download + flash + redeploy the app, then
#                                              pin the version in ./MICROPYTHON_VERSION
#
# Without a version, download/upgrade use the newest stable release and
# build uses ./MICROPYTHON_VERSION.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FW="$ROOT/firmware"
BOARD=ARDUINO_OPTA
PAGE="https://micropython.org/download/$BOARD/"
mkdir -p "$FW"

die() { echo "error: $*" >&2; exit 1; }
pinned() { tr -d '[:space:]' < "$ROOT/MICROPYTHON_VERSION"; }

# All stable .dfu paths on the download page, oldest first.
releases() {
  curl -fsSL "$PAGE" | grep -oE "/resources/firmware/$BOARD-[0-9]+-v[0-9.]+\.dfu" | sort -u -t- -k2,2n
}

latest() { releases | tail -1 | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+'; }

download() {
  local ver="${1:-$(latest)}" path
  path="$(releases | grep -- "-$ver.dfu" | tail -1)" || true
  [ -n "$path" ] || die "no official $BOARD firmware $ver on $PAGE"
  local out="$FW/$(basename "$path")"
  if [ ! -s "$out" ]; then
    echo ">> downloading https://micropython.org$path" >&2
    curl -fL --progress-bar -o "$out.part" "https://micropython.org$path"
    mv "$out.part" "$out"
  fi
  echo "$out"
}

build() {
  local ver="${1:-$(pinned)}" src="$ROOT/.tools/micropython-stm32"
  command -v arm-none-eabi-gcc >/dev/null || die "arm-none-eabi-gcc missing (apt install gcc-arm-none-eabi libnewlib-arm-none-eabi)"
  rm -rf "$src"
  git clone -q --depth 1 --branch "$ver" https://github.com/micropython/micropython.git "$src"
  make -s -C "$src/mpy-cross" -j"$(nproc 2>/dev/null || echo 2)" >&2
  make -s -C "$src/ports/stm32" BOARD=$BOARD submodules >&2
  make -s -C "$src/ports/stm32" BOARD=$BOARD -j"$(nproc 2>/dev/null || echo 2)" >&2
  local out="$FW/$BOARD-$ver-custom.dfu"
  cp "$src/ports/stm32/build-$BOARD/firmware.dfu" "$out"
  echo "$out"
}

flash() {
  local file="${1:-}"
  [ -f "$file" ] || die "usage: $0 flash <file.dfu>"
  command -v dfu-util >/dev/null || die "dfu-util missing (apt install dfu-util / brew install dfu-util)"
  echo ">> put the Opta in bootloader mode: double-press the RESET button"
  echo "   (the green LED starts fading in and out). Waiting for it…"
  local dev=""
  for _ in $(seq 60); do
    dev="$(dfu-util -l 2>/dev/null | grep -oE '\[2341:[0-9a-f]{4}\]' | head -1 | tr -d '[]')" || true
    [ -n "$dev" ] && break
    sleep 1
  done
  [ -n "$dev" ] || die "no Arduino DFU device found (is USB passed through to this container?)"
  echo ">> flashing $(basename "$file") to $dev"
  dfu-util -w -a 0 -d "$dev" -D "$file"
  echo ">> done. The Opta restarts into the new firmware; your files on flash are kept."
}

device_version() {
  command -v mpremote >/dev/null || die "mpremote missing (pip install mpremote)"
  mpremote exec "import sys,os;print('v%d.%d.%d'%sys.implementation.version[:3], os.uname().machine)"
}

upgrade() {
  local ver="${1:-$(latest)}" file
  file="$(download "$ver")"
  flash "$file"
  echo ">> waiting for the Opta to come back on USB…"
  for _ in $(seq 30); do mpremote exec "pass" >/dev/null 2>&1 && break; sleep 1; done
  "$ROOT/scripts/deploy.sh"
  echo "$ver" > "$ROOT/MICROPYTHON_VERSION"
  echo ">> pinned $ver in MICROPYTHON_VERSION — run 'make emulator' so tests use the same version"
}

cmd="${1:-}"; shift || true
case "$cmd" in
  latest) latest ;;
  download) download "${1:-}" ;;
  build) build "${1:-}" ;;
  flash) flash "${1:-}" ;;
  device-version) device_version ;;
  upgrade) upgrade "${1:-}" ;;
  *) sed -n '2,13p' "$0"; exit 1 ;;
esac
