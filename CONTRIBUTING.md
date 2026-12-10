# Contributing

Thanks for helping. Bug reports, hardware test results and pull requests are all welcome.

## Reporting bugs

Open an [issue](../../issues/new/choose) with the firmware version and commit (bottom of the dashboard or setup page), what you did, what you expected and what happened. The serial log helps a lot: `make repl` with the board on USB.

Security problems go through a private report instead, see [SECURITY.md](SECURITY.md).

Hardware reports are especially useful: the board pages list what has not been checked on real hardware yet: [Opta](docs/boards/opta.md#tested-on-hardware) (relays under load, Ethernet, RS-485, expansion modules…) and [GIGA R1 WiFi](docs/boards/giga.md) (outputs and inputs on real wiring, relay shield).

## Development setup

Open the repository in the devcontainer, or on macOS/Linux:

```bash
make venv emulator   # Python tools + the MicroPython unix-port emulator
make test            # the full suite, firmware running in the emulator
make sim             # the firmware with simulated I/O: http://localhost:8080
```

No board is needed for anything except flashing. See [Development](docs/development.md) for details.

## Pull requests

- Keep the firmware MicroPython-compatible: no f-strings with `=`, no `dataclasses`, `typing` or other CPython-only modules. `make test` runs it in the real MicroPython, which catches most of it.
- Add or update a test in `tests/` for every behaviour change. Tests talk to the emulated device over HTTP, OPC UA, Modbus or MQTT, like a real client.
- Watch the firmware size: about 1130 of 1280 KB are used. `make firmware` prints the size.
- Keep the web pages small; they are gzip-compressed into the firmware.
- Update the docs ([docs/](docs/), and the README for headline features) when you change an API, a config key or behaviour visible to users.
- CI runs the tests and builds the firmware on every pull request.

By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).

## Code of conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).
