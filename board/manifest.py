# Frozen modules for the OPTA_IO firmware (stock ARDUINO_OPTA manifest
# minus Bluetooth/RPC, plus this project's app).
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
