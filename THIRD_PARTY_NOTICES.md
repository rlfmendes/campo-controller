# Third-party notices

The code in this repository is under the [MIT License](LICENSE). The firmware it builds (the `.dfu` file on the Releases page) also contains MicroPython and the libraries MicroPython compiles in for the Arduino Opta and GIGA R1 WiFi. Each keeps its own license. This file is attached to every release.

Versions are those pinned by MicroPython **v1.29.0** (see [`MICROPYTHON_VERSION`](MICROPYTHON_VERSION)); the licence texts are in each project's source at the commit shown.

| Component | Used for | License | Source (commit) |
|-----------|----------|---------|-----------------|
| [MicroPython](https://github.com/micropython/micropython) | runtime, `ports/stm32` | MIT | tag `v1.29.0` |
| [cyw43-driver](https://github.com/georgerobotics/cyw43-driver) | WiFi and Bluetooth radio | **George Robotics non-commercial license** (see below) | `055d642` |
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

The WiFi/Bluetooth driver pinned by MicroPython v1.29.0 is:

> Copyright (C) 2019-2022 George Robotics Pty Ltd
>
> Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
>
> 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
> 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
> 3. Any redistribution, use, or modification in source or binary form is done solely for personal benefit and not for any commercial purpose or for monetary gain.
>
> THIS SOFTWARE IS PROVIDED BY THE LICENSOR AND COPYRIGHT OWNER "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE LICENSOR OR COPYRIGHT OWNER BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

So **the prebuilt firmware may be used and redistributed only for personal, non-commercial purposes.** The driver's upstream relicensed it under MIT on 2 September 2026 (cyw43-driver commit `1828b5a`). Once MicroPython pins that version or later, this restriction goes away and this section will be updated.

## Trademarks

Arduino, Opta and GIGA are trademarks of Arduino S.r.l. This project is not affiliated with or endorsed by Arduino.
