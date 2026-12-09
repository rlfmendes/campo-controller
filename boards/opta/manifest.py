# Frozen modules for the Campo Controller firmware on the Arduino Opta WiFi
# (stock ARDUINO_OPTA manifest minus the M4 RPC, plus this project's app).
# Bluetooth uses the built-in `bluetooth` module directly (no aioble needed).
include("$(PORT_DIR)/boards/manifest.py")

require("bundle-networking")
require("time")
require("logging")

# Opta expansion modules (AUX bus).
add_library("arduino-lib", "$(ARDUINO_LIB_DIR)")
require("opta", library="arduino-lib")

# This project: shared boot hook, board id and the staged app
# (scripts/stage.py), which the build copies into the generated board dir.
module("campo_boot.py", base_path="$(BOARD_DIR)")
module("campo_board.py", base_path="$(BOARD_DIR)")
package("app", base_path="$(BOARD_DIR)")
