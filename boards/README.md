# Boards

Campo Controller is one firmware (`src/`) that runs on several boards. A board is two small pieces:

1. **A profile**, `src/app/boards/<board>.py`: which pins are outputs 1–4, inputs 1–8, the button and the status LEDs, the input scaling, and which optional hardware the board has (Ethernet, RS-485, expansion modules). It also sets config defaults that differ (e.g. the input threshold). Everything else (REST, OPC UA, Modbus, MQTT, Bluetooth, automation, dashboard) is shared and doesn't know which board it runs on.
2. **A firmware build**, `boards/<board>/`:
   - `board.env`: the MicroPython board it is built from (`UPSTREAM`), its display name and flash budget.
   - `manifest.py`: the frozen modules (always `campo_boot.py`, `campo_board.py` and the `app` package, plus any board library).

`scripts/build-firmware.sh <board>` copies MicroPython's `ports/stm32/boards/$UPSTREAM`, applies the same changes to every board (internal-flash filesystem, frozen app and boot hook from `boards/common/`, no OpenAMP) and writes `campo_board.py` with the board's name, which is how the app picks the profile on the device. In the emulator `CAMPO_BOARD=<board>` does the same (`make sim BOARD=giga`).

| Board | Profile | Build | MicroPython board |
|---|---|---|---|
| Arduino Opta WiFi | [src/app/boards/opta.py](../src/app/boards/opta.py) | [opta/](opta) | `ARDUINO_OPTA` |
| Arduino GIGA R1 WiFi | [src/app/boards/giga.py](../src/app/boards/giga.py) | [giga/](giga) | `ARDUINO_GIGA` |

## Adding a board

1. Copy `src/app/boards/giga.py` to `<board>.py`, fill in the pins, and add it to `load()` and `NAMES` in [src/app/boards/\_\_init\_\_.py](../src/app/boards/__init__.py).
2. Copy `boards/giga/` to `boards/<board>/` and set `UPSTREAM`.
3. Add `<board>` to the `board` matrix in [.github/workflows/build.yml](../.github/workflows/build.yml) and to the release notes there, and to the parametrized test in [tests/test_boards.py](../tests/test_boards.py).
4. `make test`, `make sim BOARD=<board>`, `make firmware BOARD=<board>`.

The build script is written for MicroPython's **stm32** port boards that have WiFi (CYW43) and `MICROPY_HW_ENABLE_INTERNAL_FLASH_STORAGE`, such as the Portenta H7 or Nicla Vision. A board on another port (ESP32, RP2040 Pico W) needs its own build steps; the app itself only uses `machine`, `network`, `bluetooth` and `asyncio`, plus `pyb` for the USB mode and the GIGA's button, both optional.
