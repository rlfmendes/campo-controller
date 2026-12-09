# Frozen modules for the Campo Controller firmware on the Arduino GIGA R1
# WiFi (stock ARDUINO_GIGA manifest minus aioble, senml and the M4 RPC,
# plus this project's app).
include("$(PORT_DIR)/boards/manifest.py")

require("bundle-networking")
require("time")
require("logging")

module("campo_boot.py", base_path="$(BOARD_DIR)")
module("campo_board.py", base_path="$(BOARD_DIR)")
package("app", base_path="$(BOARD_DIR)")
