#!/usr/bin/env bash
# Devcontainer post-create: toolchain for building, testing and flashing.
set -euo pipefail
cd "$(dirname "$0")/.."

sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  build-essential git pkg-config python3-venv python3-pip dfu-util curl >/dev/null
# For `make firmware-build` (building the Opta firmware from source):
#   sudo apt-get install -y gcc-arm-none-eabi libnewlib-arm-none-eabi

# arduino-cli (kept from the original devcontainer)
if ! command -v arduino-cli >/dev/null; then
  curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | BINDIR="$HOME/.local/bin" sh
fi

make venv
make emulator
echo "ready: run 'make test' (emulator tests) or 'make sim' (run the firmware locally)"
