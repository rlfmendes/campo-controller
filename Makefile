# Venv dir. The devcontainer sets VENV=.venv-container so it never touches a
# host-made .venv in the same (bind-mounted) folder.
VENV      ?= .venv
export VENV
PY        := $(VENV)/bin/python
PLATFORM  := $(shell uname -s)-$(shell uname -m)
TOOLS     := .tools/$(PLATFORM)
MPY       := $(TOOLS)/micropython
SIM_DIR   := .sim
SIM_HTTP  ?= 8080
SIM_OPCUA ?= 4840
export PATH := $(CURDIR)/$(VENV)/bin:$(PATH)
# macOS make 3.81 ignores the PATH above for simple commands: call it directly.
MPREMOTE  := $(if $(wildcard $(VENV)/bin/mpremote),$(VENV)/bin/mpremote,mpremote)

# Target board: opta or giga (see boards/). make firmware BOARD=giga
BOARD     ?= opta
BOARDS    := $(filter-out common,$(notdir $(wildcard boards/*)))
VERSION_PIN := $(shell tr -d '[:space:]' < MICROPYTHON_VERSION)
FIRMWARE  := firmware/campo-controller-$(BOARD)-$(VERSION_PIN).dfu
# Git commit for the version footer of the web pages in the emulator (src/app/version.py).
BUILD_ENV  = $(shell python3 scripts/stage.py --env)

.PHONY: help venv emulator sim sim-portal test test-stage test-cpython firmware firmware-all flash deploy upgrade \
        repl flash-test firmware-latest firmware-version clean

help:
	@echo "make venv               Python venv with pytest, asyncua, mpremote"
	@echo "make emulator           build MicroPython unix port at $(VERSION_PIN)"
	@echo "make sim                run the firmware in the emulator (http://localhost:$(SIM_HTTP), opc.tcp://localhost:$(SIM_OPCUA))"
	@echo "make sim-portal         same, starting in WiFi setup (captive portal) mode"
	@echo "make test               run the test suite against the emulator (test-stage: firmware-shaped tree)"
	@echo "make firmware           build MicroPython $(VERSION_PIN) with the app built in -> $(FIRMWARE)"
	@echo "make firmware-all       same for every board ($(BOARDS))"
	@echo "make flash              flash $(FIRMWARE) (double-press RESET)"
	@echo "                        BOARD=giga for the Arduino GIGA R1 WiFi (default: opta)"
	@echo "make deploy             firmware + flash"
	@echo "make upgrade VERSION=vX.Y.Z   switch MicroPython version: emulator, tests, firmware, flash"
	@echo "make repl               open the board's REPL / log"
	@echo "make firmware-latest    newest MicroPython release (Opta)"
	@echo "make firmware-version   MicroPython version running on the board"
	@echo "make flash-test         ERASE the board's filesystem (incl. settings) and test its storage"

# A venv made on another OS (e.g. macOS .venv seen from the devcontainer) has
# a dangling python symlink: make treats it as missing, and `python3 -m venv`
# can't overwrite it, so start from scratch.
$(PY):
	rm -rf $(VENV)
	python3 -m venv $(VENV)
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements-dev.txt

venv: $(PY)

emulator:
	scripts/build-emulator.sh $(VERSION)

$(MPY):
	scripts/build-emulator.sh

sim: $(MPY)
	@mkdir -p $(SIM_DIR)
	@test -f $(SIM_DIR)/config.json || echo '{"http_port":$(SIM_HTTP),"opcua_port":$(SIM_OPCUA),"dns_port":5353,"modbus":{"port":1502},"wifi":{"ssid":"SimNet","password":"sim"}}' > $(SIM_DIR)/config.json
	cd src && $(BUILD_ENV) CAMPO_BOARD=$(BOARD) CAMPO_CONFIG=$(CURDIR)/$(SIM_DIR)/config.json ../$(MPY) main.py

sim-portal: $(MPY)
	@mkdir -p $(SIM_DIR)
	@echo '{"http_port":$(SIM_HTTP),"opcua_port":$(SIM_OPCUA),"dns_port":5353,"modbus":{"port":1502}}' > $(SIM_DIR)/config.json
	cd src && $(BUILD_ENV) CAMPO_BOARD=$(BOARD) CAMPO_CONFIG=$(CURDIR)/$(SIM_DIR)/config.json ../$(MPY) main.py

test: $(PY) $(MPY)
	CAMPO_PY=$(CURDIR)/$(MPY) $(PY) -m pytest tests

# Same tests against the tree that gets frozen into the firmware.
test-stage: $(PY) $(MPY)
	python3 scripts/stage.py build/stage
	CAMPO_SRC=$(CURDIR)/build/stage CAMPO_PY=$(CURDIR)/$(MPY) $(PY) -m pytest tests

# Same tests with the firmware running under CPython (no emulator build needed).
test-cpython: $(PY)
	CAMPO_PY=python3 $(PY) -m pytest tests

firmware:
	scripts/build-firmware.sh $(BOARD)

firmware-all:
	scripts/build-firmware.sh all

flash:
	scripts/firmware.sh flash $(or $(FILE),$(FIRMWARE))

deploy: firmware flash

# Pin a new MicroPython version, check the app on it, then build and flash.
upgrade:
	@test -n "$(VERSION)" || { echo "usage: make upgrade VERSION=vX.Y.Z (see make firmware-latest)"; exit 1; }
	echo "$(VERSION)" > MICROPYTHON_VERSION
	scripts/build-emulator.sh $(VERSION)
	CAMPO_PY=$(CURDIR)/$(MPY) $(PY) -m pytest -q tests
	$(MAKE) deploy

repl:
	$(MPREMOTE) repl

# ERASES the board's filesystem (settings too), then checks its flash stores data correctly.
flash-test:
	$(MPREMOTE) run scripts/flash_test.py

firmware-latest:
	@scripts/firmware.sh latest

firmware-version:
	@scripts/firmware.sh device-version

clean:
	rm -rf $(SIM_DIR) build .pytest_cache tests/__pycache__ src/app/__pycache__
