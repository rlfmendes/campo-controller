# Third-party notices

The code in this repository is under the [MIT License](LICENSE). The firmware it builds (the `.dfu` file on the Releases page) also contains MicroPython and the libraries MicroPython compiles in for the Arduino Opta and GIGA R1 WiFi. Each keeps its own license. This file is attached to every release.

Versions are those pinned by MicroPython **v1.29.0** (see [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION)), except the CYW43 driver, which the build moves to v2.0.0 (see [`scripts/build-firmware.sh`](scripts/build-firmware.sh)). The licence texts are in each project's source at the commit shown.

| Component | Used for | License | Source (commit) |
|-----------|----------|---------|-----------------|
| [MicroPython](https://github.com/micropython/micropython) | runtime, `ports/stm32` | MIT | tag `v1.29.0` |
| [cyw43-driver](https://github.com/georgerobotics/cyw43-driver) | WiFi and Bluetooth radio, including the radio's firmware | MIT (see below) | v2.0.0 + fixes (`fa9627e`) |
| [lwIP](https://savannah.nongnu.org/projects/lwip/) | TCP/IP stack | BSD-3-Clause | `77dcd25` |
| [Apache Mynewt NimBLE](https://github.com/apache/mynewt-nimble) | Bluetooth LE host | Apache-2.0 | `4284956` |
| [Mbed TLS](https://github.com/Mbed-TLS/mbedtls) | TLS / crypto (`ssl`, `hashlib`) | Apache-2.0 | `0bebf8b` |
| [STM32 HAL / stm32lib](https://github.com/micropython/stm32lib) | MCU drivers | BSD-3-Clause | `0761975` |
| [CMSIS 6](https://github.com/ARM-software/CMSIS_6) | Cortex-M headers | Apache-2.0 | as pinned |
| [TinyUSB](https://github.com/hathach/tinyusb) | USB device stack | MIT | `b549ac1` |
| [libhydrogen](https://github.com/jedisct1/libhydrogen) | random numbers | ISC | as pinned |
| [oofatfs](https://github.com/micropython/oofatfs) / littlefs | filesystem | BSD-1-Clause / BSD-3-Clause | as pinned |
| [arduino-lib-mpy](https://github.com/arduino/arduino-lib-mpy) | `opta` module (expansion modules), frozen in unmodified | MPL-2.0 | `8312406` |
| [micropython-lib](https://github.com/micropython/micropython-lib) | `time`, `logging`, networking bundle | MIT (per module) | as pinned |

The dashboard loads the Fraunces and Nunito Sans fonts (SIL OFL 1.1) from Google Fonts when the browser is online; they are not part of the firmware.

MPL-2.0 files (arduino-lib-mpy) are used unmodified; their source is available at the link above.

## CYW43 driver

MicroPython v1.29.0 pins an older version of this driver (`055d642`) whose license allows use and redistribution only for personal, non-commercial purposes. This project's firmware doesn't use that version: the build switches to **v2.0.0**, which George Robotics released under the MIT License (relicensed in commit `1828b5a`, 2 September 2026), and adapts MicroPython's stm32 SDIO code to it (`boards/common/patches/`). Its license:

> The MIT License (MIT)
>
> Copyright (C) 2019-2026 George Robotics Pty Ltd
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

The WiFi and Bluetooth firmware that the driver loads into the radio chip (`firmware/` in the driver's repository) is Infineon (Cypress) firmware, distributed as part of the driver.

Firmware built from a version of this repository before the switch (or by building MicroPython v1.29.0 without the patch) contains the non-commercial driver.

## Trademarks

Arduino, Opta and GIGA are trademarks of Arduino S.r.l. This project is not affiliated with or endorsed by Arduino.
