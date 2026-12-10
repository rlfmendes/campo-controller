# Campo Controller — Campo Alegro Land Automation firmware for Arduino Opta WiFi and GIGA R1 WiFi

[![Build](https://github.com/rlfmendes/campo-controller/actions/workflows/build.yml/badge.svg)](https://github.com/rlfmendes/campo-controller/actions/workflows/build.yml)
[![Latest release](https://img.shields.io/github/v/release/rlfmendes/campo-controller?sort=semver)](https://github.com/rlfmendes/campo-controller/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Campo Controller** is a Campo Alegro Land Automation product: MicroPython firmware that turns an **Arduino Opta WiFi** (AFX00002) PLC, or an **Arduino GIGA R1 WiFi** (ABX00063) board with a relay shield, into a connected field controller. One codebase, one firmware per board.

## Supported boards

| | [Arduino Opta WiFi](docs/boards/opta.md) | [Arduino GIGA R1 WiFi](docs/boards/giga.md) |
|---|---|---|
| Firmware file | `campo-controller-opta-….dfu` | `campo-controller-giga-….dfu` |
| Outputs | 4 built-in 10 A relays, Q1–Q4 | 12 digital outputs (3.3 V), D2–D13: drive relay modules or the Arduino 4 Relays Shield (D4, D7, D8, D12) |
| Inputs | 8, I1–I8, 0–10 V / 24 V digital | 12 analog, A0–A11, **0–3.3 V only** |
| Button | USER | BOOT0 (hold 5 s while running) |
| Status LEDs | six front LEDs | one RGB LED |
| Ethernet, RS-485 (Modbus RTU), expansion modules | yes | no |
| WiFi, Bluetooth LE, dashboard, REST, OPC UA, Modbus TCP, MQTT, automation | yes | yes |
| Tested on hardware | partly (see [Notes](#notes)) | **not yet**: builds and runs in the emulator only |

Both boards use the same STM32H747 microcontroller and the same Murata WiFi/Bluetooth module, and MicroPython supports both, so the app is shared. Each board has a profile ([src/app/boards/](src/app/boards)) listing its own outputs, inputs, button, LEDs and peripherals, and everything follows it: the dashboard, REST API, OPC UA, Modbus, MQTT and Bluetooth expose only that board's I/O and hide what it lacks (Ethernet, RS-485 and expansions on the GIGA). `GET /api/board` describes the board. The rest of this README describes the Opta; the [GIGA guide](docs/boards/giga.md) covers what is different there. [boards/README.md](boards/README.md) explains how to add another board.

- **WiFi setup portal**: a captive access point (`CampoController-XXXX`) opens automatically when no WiFi is configured, when the saved network can't be joined, or when the **USER button is held for 5 seconds**. Phones and laptops get the setup page as a sign-in popup.
- **Web dashboard** (`http://<device-ip>/`) in the Campo Alegro design: toggle the 4 relays and watch the 8 inputs (voltage + digital state) live, in a light or dark theme. Works on phones.
- **REST API** (JSON) for the same I/O, with an optional API key.
- **OPC UA server** (`opc.tcp://<device-ip>:4840`) with browse, read, write and subscriptions. Tested with asyncua; written to work with UaExpert, Node-RED, Ignition and similar clients.
- **Modbus TCP** (port 502) and **Modbus RTU on the RS-485 port**, same register map.
- **MQTT** with **Home Assistant discovery**: relays appear as switches, inputs as binary sensors plus voltage and counter sensors.
- **Bluetooth LE** service: read inputs, switch relays and set up WiFi from a phone.
- **Automation without a network**: time schedules (with day-of-week) and input → output rules (follow, invert, toggle, timed pulse).
- **Pulse counters** on every input (rain gauges, flow and energy meters up to about 10 pulses/s) with scaling and units, and a **24 h history** chart.
- **Ethernet** (DHCP) next to WiFi: with a cable plugged in, no WiFi setup is needed.
- **Hardware watchdog**, and support for **Opta expansion modules** (digital and analog).
- **Emulator**: the firmware runs unchanged on MicroPython's unix port with simulated I/O, so everything is tested without hardware.

![Campo Controller dashboard](docs/images/dashboard.png)

**New here?** The [Getting started guide](docs/getting-started.md) walks through flashing, WiFi setup and the dashboard with screenshots. Before you connect it to anything that matters, read [SECURITY.md](SECURITY.md).

## Front LEDs

The six LEDs on the front report the status. The dashboard shows them live under **Front panel**, with an **Identify** button that blinks all six for 10 s so you can find the Opta in a cabinet (`POST /api/identify`, state in `GET /api/leds`).

| LED | Shows | Meaning |
|-----|-------|---------|
| Reset (green/red) | green, solid | online: WiFi joined or Ethernet cable connected |
| | green, blinking | joining WiFi |
| | red, solid | no network |
| | red, fast blinking | the app hit an error and restarts in 5 s |
| USER (blue) | slow blink | setup mode: join the `CampoController-XXXX` WiFi to configure |
| | solid | USER button held |
| | short flash | a command switched an output (web, REST, Modbus, MQTT, OPC UA, Bluetooth) |
| 1–4 (green) | relay states | normally |
| | running light | starting up |
| | filling 1 → 4 | USER button held; at 4 (5 s) the setup portal opens |
| | all blinking with the others | Identify |

## Flashing a prebuilt release

You don't need a compiler to install Campo Controller. You need:

- an **Arduino Opta WiFi** (AFX00002; the RS485 and Lite models have no WiFi/Bluetooth radio), or an **Arduino GIGA R1 WiFi** (see the [GIGA guide](docs/boards/giga.md) first),
- a **USB-C data cable** (some cables only charge),
- **dfu-util** 0.10 or newer: `brew install dfu-util` (macOS), `sudo apt install dfu-util` (Debian/Ubuntu), or the Windows build from [dfu-util.sourceforge.net](https://dfu-util.sourceforge.net/) (Windows may also need the WinUSB driver for the Opta's bootloader, installable with [Zadig](https://zadig.akeo.ie/)).

Then:

1. Download `campo-controller-<board>-<version>-micropython-<mp>.dfu` for your board (`opta` or `giga`) from the [latest release](../../releases/latest) (or the `campo-controller-firmware-<board>` artifact of any [Build](../../actions/workflows/build.yml) run). Each release also has `SHA256SUMS.txt` to check the download: `sha256sum -c SHA256SUMS.txt`.
2. Connect the board over USB and **double-press its RESET button**. The green LED starts fading in and out: it is in the bootloader.
3. Flash it:
   ```bash
   dfu-util -w -a 0 -d 2341: -s :leave -D campo-controller-<board>-<version>-micropython-<mp>.dfu
   ```
   An error message as the board detaches at the end is normal, as long as `Download done` appears. Press RESET once if the green LED keeps fading.
4. Join the `CampoController-XXXX` WiFi from a phone and pick your network (see below). No passwords, keys or other settings are built into the firmware: everything is entered on the device and stored in its `config.json`, which flashing a new version keeps.

With a clone of this repository, `make flash FILE=<file.dfu>` does steps 2 and 3 for you.

## Quick start

The app is built into a custom MicroPython firmware, one per board, see [Firmware](#firmware) for why.

```bash
make deploy              # build the Opta firmware (in Docker if there's no ARM compiler) and flash it
make deploy BOARD=giga   # same for the GIGA R1 WiFi
```

If the Opta is already running this firmware, `make flash` switches it to the bootloader over USB. Otherwise double-press its RESET button when asked (the green LED fades in and out). Then join the `CampoController-XXXX` WiFi network from a phone. The setup page opens. Pick your network and enter its password. The device restarts and joins it. With an Ethernet cable plugged in, the dashboard is reachable right away and the WiFi step can be skipped. Open `http://campo-controller.local` (mDNS, if your network supports it) or the IP address shown in your router.

## Development

Open the folder in the devcontainer. It installs everything: `dfu-util`, a Python venv with pytest/asyncua/mpremote, and builds the MicroPython unix-port **emulator** at the version pinned in [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION). On a Mac/Linux host the same `make` targets work.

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

Emulator builds live in `.tools/<os>-<arch>/`, so the Mac host and the Linux devcontainer keep separate builds of the shared folder.

> **USB in the devcontainer:** USB pass-through (for `make flash`) works with Docker on Linux. Docker Desktop on macOS/Windows can't pass USB devices through: build in the container (`make firmware`), flash on the host (`brew install dfu-util`, then `make flash`).

## Firmware

`make firmware [BOARD=opta|giga]` builds MicroPython (version in [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION)) from the stock `ARDUINO_OPTA` or `ARDUINO_GIGA` board with these changes (see [scripts/build-firmware.sh](scripts/build-firmware.sh)):

- **Filesystem on the MCU's internal flash** (about 110 KB) instead of the external QSPI chip. On some Optas MicroPython's QSPI driver corrupts stored data (seen on v1.25–v1.29; files come back with flipped bits). The GIGA uses the same driver and gets the same layout.
- **App and web pages frozen into the firmware.** [scripts/stage.py](scripts/stage.py) turns `src/www` into `app/assets.py`. The filesystem only holds `config.json` and a one-line `main.py`, which a frozen boot hook ([boards/common/campo_boot.py](boards/common/campo_boot.py)) writes on every boot. A generated `campo_board` module tells the app which board profile to use.
- **USB serial only:** the filesystem is never exposed as a USB drive.
- **Web pages and logos stored gzip-compressed** (about 11 KB in total) and sent compressed; logos are SVG.
- **No OpenAMP** (the M4 core RPC isn't used), to make room. Bluetooth (NimBLE) stays. About 1140 of 1280 KB used on either board.

Without `arm-none-eabi-gcc` the build runs in Docker (image `campo-controller-builder`, from [scripts/firmware.Dockerfile](scripts/firmware.Dockerfile)), so nothing gets installed on the host. The devcontainer has the compiler.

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

## REST API

All bodies are JSON. If `api_key` is set, write calls need `X-API-Key: <key>` (or `?key=`); reads stay open. Writes from a web page on another site are refused; to call the API from your own web app, set `cors_origin` to its origin (e.g. `https://dash.example`, or `*` for any).

| Method & path                | Description |
|------------------------------|-------------|
| `GET /api/board`             | the board: model, outputs and inputs (count, kind, pin labels, voltage range), button, LEDs, peripherals, OPC UA node names, MQTT topic word, Modbus map |
| `GET /api/io`                | outputs, inputs, button, uptime and counters in one call |
| `GET /api/outputs[/<n>]`     | output state(s): `{"id","label","name","state"}`, label = Q1–Q4 (Opta) or D2–D13 (GIGA) |
| `PUT /api/outputs/<n>`       | `{"state": true \| false \| "toggle"}` (also `?state=on`) |
| `PUT /api/outputs`           | `{"states": [true, null, "toggle", false]}` (`null` = unchanged) |
| `GET /api/inputs[/<n>]`      | `{"id","label","name","voltage","state"}`; state = voltage ≥ `input_threshold`; label = I1–I8 or A0–A11 |
| `GET /api/status`            | device, network, OPC UA and service info |
| `GET /api/services`          | MQTT, Modbus, Bluetooth, automation, watchdog status |
| `GET /api/counters`          | pulse counters: `{"count","value","unit"}` (value = count × scale) |
| `PUT /api/counters/<1-8>`    | `{"count": 0}` set one counter; `POST /api/counters/reset` resets all |
| `GET /api/history`           | last 24 h every 5 min: `t`, `voltages[8][]`, relay and input bitmasks |
| `GET /api/automation`        | clock, schedules, rules, last action |
| `PUT /api/schedules`         | `[{"relay":1,"on":"06:30","off":"07:15","days":[0,1,2,3,4]}]` (0 = Monday, `[]` = every day) |
| `PUT /api/rules`             | `[{"input":1,"relay":2,"mode":"follow\|invert\|toggle\|pulse","seconds":5,"threshold":7.5}]` |
| `GET /api/expansions`        | Opta only (404 elsewhere): detected expansion modules; `PUT /api/expansions/<n>` `{"outputs": 0b1010}` |
| `GET /api/config` / `PUT /api/config` | names, hostname, threshold, api_key, `cors_origin`, `ap{ssid,password}` (setup network; password 8–63 chars makes it WPA2), opcua_user/password, timeouts, `tz_offset`, `ethernet` (Opta), `watchdog`, `counter_scale`/`counter_unit`/`counter_save_minutes`, `modbus{}`, `mqtt{}`, `ble{}` (`restart_required` in the reply says when a restart is needed) |
| `POST /api/factory-reset`    | `{"confirm": "factory-reset"}` erases all settings and restarts into the setup portal (needs the API key if one is set) |
| `GET /api/wifi/scan`         | nearby networks |
| `POST /api/wifi`             | `{"ssid","password","hostname"?}`: save and join |
| `POST /api/reboot`           | restart |

```bash
curl http://campo-controller.local/api/io
curl -X PUT -d '{"state":true}' http://campo-controller.local/api/outputs/1
```

## OPC UA

Endpoint `opc.tcp://<ip>:4840`, SecurityPolicy **None**. Anonymous by default. Set `opcua_user` / `opcua_password` in the config to require a username instead (the password is sent unencrypted, so use it only on a trusted network).

| Node                                  | Type    | Access |
|---------------------------------------|---------|--------|
| `ns=1;s=Relay1` … `Relay4` (Opta) / `Output1` … `Output12` (GIGA) | Boolean | read/write |
| `ns=1;s=Input1` … `Input8` (Opta) / … `Input12` (GIGA) | Boolean | read |
| `ns=1;s=Input1_Voltage` … | Float (V) | read |
| `ns=1;s=UserButton` (USER on the Opta, BOOT0 on the GIGA) | Boolean | read |
| `ns=1;s=Uptime`                       | UInt32 (s) | read |
| `ns=1;s=Model`                        | String | read |

Namespace 1 is `urn:campoalegro:campo-controller`. Browse path: `Objects/CampoController/{Outputs,Inputs}`. Display names follow the names set in the dashboard.

## Modbus

TCP on port 502 (`modbus.tcp`, `modbus.port`) and, on the Opta when `modbus.rtu` is on, RTU on the RS-485 port (`baud`, `parity` N/E/O, 8 data bits, 1 stop bit, unit id `modbus.unit`). Addresses are 0-based and follow the board's I/O (`GET /api/board` → `modbus`):

| Table              | Opta    | GIGA    | Content |
|--------------------|---------|---------|---------|
| Coils              | 0–3     | 0–11    | outputs (read/write) |
| Discrete inputs    | 0–7, 8  | 0–11, 12 | inputs, then the button |
| Input registers    | 0–7     | 0–11    | input voltage in mV |
|                    | 8–23    | 12–35   | pulse counters, 32 bit, high word first |
|                    | 24–25   | 36–37   | uptime in seconds, 32 bit |
| Holding registers  | 0       | 0       | outputs as a bitmask (bit 0 = output 1, read/write) |

Function codes 1, 2, 3, 4, 5, 6, 15 and 16.

## MQTT and Home Assistant

Settings › MQTT: broker host/port, user/password, topic prefix. Topics (`<base>` = `<prefix>/<hostname>`, by default `campo/campo-controller`):

| Topic | Payload |
|-------|---------|
| `<base>/status` | `online` / `offline` (retained, last will) |
| `<base>/relay/<n>` | `ON` / `OFF` (retained); `<base>/output/<n>` on the GIGA |
| `<base>/relay/<n>/set` | send `ON`, `OFF` or `TOGGLE`; `<base>/output/<n>/set` on the GIGA |
| `<base>/input/<n>` | `ON` / `OFF` (retained) |
| `<base>/input/<n>/voltage` | volts |
| `<base>/input/<n>/count` | scaled counter |

Changes go out immediately, and everything again every `mqtt.interval` seconds (60). With discovery on, Home Assistant lists the board as a device with one switch per output and a binary sensor, voltage and counter per input (Opta: 4 and 8; GIGA: 12 and 12). QoS 0, no TLS: use it on a local broker.

## Bluetooth LE

The Opta advertises with its hostname. Service `6f700000-0c5a-4b3e-9e15-0a1c5a1e0001`; characteristics differ in the first group (`6f70XXXX-…`):

| UUID prefix | Access | Content |
|-------------|--------|---------|
| `6f700002`  | read/write/notify | outputs bitmask, little-endian (Opta 1 byte, GIGA 2 bytes) |
| `6f700003`  | read/notify | inputs: N × uint16 mV (little-endian) + state bitmask (Opta 8 + 1 byte, GIGA 12 + 2 bytes) |
| `6f700004`  | write | WiFi setup: `{"ssid":"…","password":"…"}` |
| `6f700005`  | write | API key, when one is set (unlocks writes for this connection) |
| `6f700006`  | read | `{"name","ip","version","board","outputs","inputs"}` |

Any generic BLE app (nRF Connect, LightBlue) can use it.

## Automation, counters and history

- **Schedules** switch a relay on at `on` and off at `off` (a window may cross midnight). They need the clock, which is set over NTP once the Opta is online; set `tz_offset` (minutes from UTC) in Settings. Manual switching in between is kept until the next start or end.
- **Rules** act on an input (optionally with their own voltage threshold): `follow`, `invert`, `toggle` on each rising edge, or `pulse` the relay for N seconds. They run on the Opta, with or without a network.
- **Counters** count rising edges on every input, sampled every 50 ms (up to about 10 pulses/s). Set a scale and unit per input (e.g. 0.2 mm per rain-gauge tip). They are saved to flash every `counter_save_minutes` (default 6 h) and before a restart from the API. The internal flash wears out after about 10 000 writes, so keep this coarse.
- **History** keeps one sample of every input voltage and the relay states every 5 minutes for 24 hours, in RAM (lost on restart).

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
docs/                getting started, per-board guides (docs/boards/), screenshots
scripts/             build-emulator, build-firmware (+ Dockerfile), stage, firmware (flash), flash_test
```

## Notes

- The GIGA R1 WiFi build has not been run on a physical GIGA yet: it compiles in CI and its profile runs in the emulator (`make sim BOARD=giga`, `tests/test_boards.py`).
- Input voltage uses the Opta's divider factor (`V = Vadc / 0.3034`). The ADC tops out around 10.9 V, so 24 V signals show as `>10` and read as ON.
- Outputs start OFF after every boot.
- The setup portal retries the saved WiFi every `portal_timeout` seconds (default 600) if nobody is using it, so a router outage at power-up doesn't strand the device.
- The emulator can pretend an Ethernet cable is plugged in: `CAMPO_SIM_ETHERNET=1 make sim`. `CAMPO_HISTORY_STEP=5` records history every 5 s instead of 5 min.
- Checked on a physical Opta WiFi: boot, setup portal, WiFi join (retried up to 3 times; the first try sometimes fails), NTP clock, storage, the dashboard and LED state, and the startup of Modbus TCP, Bluetooth advertising and the watchdog. Relays, inputs, the physical LED colours, Ethernet, RS-485, MQTT against a real broker, a phone over Bluetooth and expansion modules are not yet checked on hardware.

## Building

`make firmware` needs `git`, `make`, `python3` and `arm-none-eabi-gcc` with newlib (`sudo apt install gcc-arm-none-eabi libnewlib-arm-none-eabi`), or only Docker. The [Build workflow](.github/workflows/build.yml) runs the tests and builds the firmware on every push and pull request, one firmware per board, as a build matrix. Pushing a tag such as `v1.0.0` publishes a GitHub release with one `.dfu` per board, `SHA256SUMS.txt`, the third-party notices, install steps and generated release notes.

To release: set `VERSION` in [src/app/version.py](src/app/version.py), merge to `main`, then

```bash
git tag v1.2.0 && git push origin v1.2.0
```

## Security

Campo Controller is meant for a trusted local network: set an API key, don't expose it to the internet, and turn off the protocols you don't use. [SECURITY.md](SECURITY.md) has the details and how to report a vulnerability privately.

## Contributing

Issues and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The code in this repository is under the [MIT License](LICENSE).

The firmware it builds (`.dfu`) also contains [MicroPython](https://github.com/micropython/micropython) (MIT) and the libraries MicroPython compiles in for the Opta and the GIGA, each under its own license: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which is attached to every release. All of them permit commercial use and redistribution, provided their notices are kept.

- The **CYW43 WiFi/Bluetooth driver** (Copyright (C) 2019-2026 George Robotics Pty Ltd) is built at v2.0.0, which is under the MIT License. MicroPython v1.29.0 pins an older version whose license is non-commercial only; the build replaces it (see `scripts/build-firmware.sh`).

Arduino, Opta and GIGA are trademarks of Arduino S.r.l.; this project is not affiliated with Arduino.
