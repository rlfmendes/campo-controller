# Frozen modules for the CAMPO_CONTROLLER firmware (stock ARDUINO_OPTA manifest
# minus the M4 RPC, plus this project's app). Bluetooth uses the built-in
# `bluetooth` module directly (no aioble needed).
include("$(PORT_DIR)/boards/manifest.py")

require("bundle-networking")
require("time")
require("logging")

add_library("arduino-lib", "$(ARDUINO_LIB_DIR)")
require("opta", library="arduino-lib")

# This project: boot hook + the staged app (scripts/stage.py), which the
# build copies into the generated board directory.
module("opta_boot.py", base_path="$(BOARD_DIR)")
package("app", base_path="$(BOARD_DIR)")
