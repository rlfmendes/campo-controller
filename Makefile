VENV      := .venv
PY        := $(VENV)/bin/python
MPY       := .tools/micropython
SIM_DIR   := .sim
SIM_HTTP  ?= 8080
SIM_OPCUA ?= 4840
export PATH := $(CURDIR)/$(VENV)/bin:$(PATH)

.PHONY: help venv emulator sim sim-portal test test-cpython deploy deploy-mpy repl \
        firmware-latest firmware-download firmware-build firmware-flash firmware-version upgrade clean

help:
	@echo "make venv               Python venv with pytest, asyncua, mpremote"
	@echo "make emulator           build MicroPython unix port at \$$(cat MICROPYTHON_VERSION)"
	@echo "make sim                run the firmware in the emulator (http://localhost:$(SIM_HTTP), opc.tcp://localhost:$(SIM_OPCUA))"
	@echo "make sim-portal         same, starting in WiFi setup (captive portal) mode"
	@echo "make test               run the test suite against the emulator"
	@echo "make deploy             copy the app to the Opta over USB (deploy-mpy: precompiled)"
	@echo "make repl               open the Opta's REPL / log"
	@echo "make firmware-latest    newest MicroPython release for the Opta"
	@echo "make upgrade [VERSION=vX.Y.Z]   download + flash MicroPython, redeploy app"
	@echo "make firmware-build [VERSION=..]  build Opta firmware from source"
	@echo "make firmware-flash FILE=firmware/xxx.dfu"

$(PY):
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
	@test -f $(SIM_DIR)/config.json || echo '{"http_port":$(SIM_HTTP),"opcua_port":$(SIM_OPCUA),"dns_port":5353,"wifi":{"ssid":"SimNet","password":"sim"}}' > $(SIM_DIR)/config.json
	cd src && OPTA_CONFIG=$(CURDIR)/$(SIM_DIR)/config.json ../$(MPY) main.py

sim-portal: $(MPY)
	@mkdir -p $(SIM_DIR)
	@echo '{"http_port":$(SIM_HTTP),"opcua_port":$(SIM_OPCUA),"dns_port":5353}' > $(SIM_DIR)/config.json
	cd src && OPTA_CONFIG=$(CURDIR)/$(SIM_DIR)/config.json ../$(MPY) main.py

test: $(PY) $(MPY)
	OPTA_PY=$(CURDIR)/$(MPY) $(PY) -m pytest tests

# Same tests with the firmware running under CPython (no emulator build needed).
test-cpython: $(PY)
	OPTA_PY=python3 $(PY) -m pytest tests

deploy:
	scripts/deploy.sh

deploy-mpy: $(MPY)
	scripts/deploy.sh --mpy

repl:
	mpremote repl

firmware-latest:
	@scripts/firmware.sh latest

firmware-download:
	scripts/firmware.sh download $(VERSION)

firmware-build:
	scripts/firmware.sh build $(VERSION)

firmware-flash:
	scripts/firmware.sh flash $(FILE)

firmware-version:
	scripts/firmware.sh device-version

upgrade:
	scripts/firmware.sh upgrade $(VERSION)

clean:
	rm -rf $(SIM_DIR) .pytest_cache tests/__pycache__ src/app/__pycache__
