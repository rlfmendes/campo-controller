# Development

Building, testing and releasing Campo Controller. No board is needed for anything except flashing.

## Setup

Open the folder in the devcontainer. It installs everything: `dfu-util`, a Python venv with pytest/asyncua/mpremote, and builds the MicroPython unix-port **emulator** at the version pinned in [`MICROPYTHON_VERSION`](../MICROPYTHON_VERSION). On a Mac/Linux host the same `make` targets work.

```bash
make test         # full test suite, firmware running in the MicroPython emulator
make sim          # run the firmware locally: http://localhost:8080, opc.tcp://localhost:4840
make sim-portal   # same, starting in setup-portal mode
make test-cpython # tests with the firmware under CPython (no emulator build needed)
make sim SIM_HTTP=18080 SIM_OPCUA=14840   # other ports, e.g. if 8080 is taken
make sim BOARD=giga  # simulate the GIGA profile (3.3 V inputs, no Ethernet/RS-485)
```

### Simulator

`make sim` runs the real firmware with simulated relays, inputs and USER button. In the devcontainer, VS Code forwards the web port (8080) and the OPC UA port (4840) to your machine, so you can open the dashboard in your browser and connect any OPC UA client (UaExpert, Node-RED…) to `opc.tcp://localhost:4840`. If VS Code picks a different local port, use that one: the server answers with whatever address the client connected to.

In the emulator the dashboard shows a **Simulator** panel with a voltage slider per input and a hold-to-press USER button (hold 5 s to see the setup portal). The same controls are available over REST:

```bash
curl -X POST -d '{"voltages":[9.5,0,24]}' localhost:8080/api/sim/inputs
curl -X POST -d '{"pressed":true}'        localhost:8080/api/sim/button
```

The emulator can pretend an Ethernet cable is plugged in: `CAMPO_SIM_ETHERNET=1 make sim`. `CAMPO_HISTORY_STEP=5` records history every 5 s instead of 5 min. The GIGA profile also runs in the emulator (`make sim BOARD=giga`, `tests/test_boards.py`).

Emulator builds live in `.tools/<os>-<arch>/`, so the Mac host and the Linux devcontainer keep separate builds of the shared folder.

> **USB in the devcontainer:** USB pass-through (for `make flash`) works with Docker on Linux. Docker Desktop on macOS/Windows can't pass USB devices through: build in the container (`make firmware`), flash on the host (`brew install dfu-util`, then `make flash`).

## Firmware

`make firmware [BOARD=opta|giga]` builds MicroPython (version in [`MICROPYTHON_VERSION`](../MICROPYTHON_VERSION)) from the stock `ARDUINO_OPTA` or `ARDUINO_GIGA` board with these changes (see [scripts/build-firmware.sh](../scripts/build-firmware.sh)):

- **Filesystem on the MCU's internal flash** (about 110 KB) instead of the external QSPI chip. On some Optas MicroPython's QSPI driver corrupts stored data (seen on v1.25–v1.29; files come back with flipped bits). The GIGA uses the same driver and gets the same layout.
- **App and web pages frozen into the firmware.** [scripts/stage.py](../scripts/stage.py) turns `src/www` into `app/assets.py`. The filesystem only holds `config.json` and a one-line `main.py`, which a frozen boot hook ([boards/common/campo_boot.py](../boards/common/campo_boot.py)) writes on every boot. A generated `campo_board` module tells the app which board profile to use.
- **USB serial only:** the filesystem is never exposed as a USB drive.
- **Web pages and logos stored gzip-compressed** (about 11 KB in total) and sent compressed; logos are SVG.
- **No OpenAMP** (the M4 core RPC isn't used), to make room. Bluetooth (NimBLE) stays. About 1140 of 1280 KB used on either board.

Without `arm-none-eabi-gcc` the build runs in Docker (image `campo-controller-builder`, from [scripts/firmware.Dockerfile](../scripts/firmware.Dockerfile)), so nothing gets installed on the host. The devcontainer has the compiler.

```bash
make firmware        # -> firmware/campo-controller-opta-<version>.dfu (BOARD=giga for the GIGA)
make firmware-all    # every board
make flash           # flash it (double-press RESET); settings on the board are kept
make deploy          # both
make test-stage      # tests against the firmware-shaped tree (pages from app/assets.py)
make repl            # Opta log / REPL
make flash-test      # ERASES the Opta's settings, then tests its storage
```

### Upgrading MicroPython

```bash
make firmware-latest              # newest stable release
make firmware-version             # what the Opta runs now
make upgrade VERSION=v1.30.0      # pin it, rebuild the emulator, run the tests, build + flash
```

To go back, run `make upgrade` with the old version.

## Releases

`make firmware` needs `git`, `make`, `python3` and `arm-none-eabi-gcc` with newlib (`sudo apt install gcc-arm-none-eabi libnewlib-arm-none-eabi`), or only Docker. The [Build workflow](../.github/workflows/build.yml) runs the tests and builds the firmware on every push and pull request, one firmware per board, as a build matrix. Pushing a tag such as `v1.0.0` publishes a GitHub release with one `.dfu` per board, `SHA256SUMS.txt`, the third-party notices, install steps and generated release notes.

To release: set `VERSION` in [src/app/version.py](../src/app/version.py), merge to `main`, then

```bash
git tag v1.2.0 && git push origin v1.2.0
```

## Layout

```
src/                 the shared firmware, the same on every board (frozen into it)
  main.py, boot.py
  app/core.py        boot logic, WiFi/portal modes, USER button, LEDs
  app/version.py     firmware version + the git commit it was built from (page footers)
  app/boards/        board profiles: pins and optional hardware per board
    opta.py            Arduino Opta WiFi
    giga.py            Arduino GIGA R1 WiFi
  app/hw.py          board I/O (outputs, inputs, button, LEDs) from the profile + simulation
  app/wifi.py        station / access point (CYW43)
  app/dns.py         captive-portal DNS
  app/http.py        tiny asyncio HTTP server
  app/web.py         pages + REST API
  app/opcua.py       OPC UA binary server
  app/modbus.py      Modbus TCP + RTU (RS-485) server
  app/mqtt.py        MQTT client + Home Assistant discovery
  app/ble.py         Bluetooth LE GATT service
  app/automation.py  schedules and rules
  app/leds.py        status codes on the front LEDs
  app/metrics.py     pulse counters and 24 h history
  app/expansion.py   Opta expansion modules
  app/config.py      config.json handling
  www/               dashboard and setup portal pages (Campo Alegro design, SVG logos)
tests/               pytest suite against the emulator (asyncua as OPC UA client)
boards/              per-board firmware builds (see boards/README.md)
  common/            frozen boot hook shared by every board
  opta/, giga/       board.env (MicroPython board it is built from) + manifest.py
docs/                getting started, flashing, interfaces, automation, development, per-board guides (docs/boards/), screenshots
scripts/             build-emulator, build-firmware (+ Dockerfile), stage, firmware (flash), flash_test
```
