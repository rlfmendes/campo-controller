# Small shims so the firmware runs on the Opta, the MicroPython unix port
# (emulator) and CPython (test host) without changes.
import sys
import time

MICROPYTHON = sys.implementation.name == "micropython"

try:
    from time import ticks_ms, ticks_diff
except ImportError:  # CPython

    def ticks_ms():
        return int(time.monotonic() * 1000)

    def ticks_diff(a, b):
        return a - b


try:
    import asyncio
except ImportError:  # very old MicroPython
    import uasyncio as asyncio  # noqa: F401


async def sleep_ms(ms):
    await asyncio.sleep(ms / 1000)


def getenv(name, default=None):
    try:
        import os

        v = os.getenv(name)
        return default if v is None else v
    except Exception:
        return default


# Seconds between 1970-01-01 and this port's time.time() epoch
# (the stm32 port counts from 2000-01-01, unix/CPython from 1970).
_EPOCH = 946684800 if time.gmtime(0)[0] == 2000 else 0


def unix_time():
    """Unix time as float seconds (ms resolution when available)."""
    try:
        return time.time_ns() / 1e9 + _EPOCH
    except AttributeError:
        return time.time() + _EPOCH


def file_exists(path):
    import os

    try:
        os.stat(path)
        return True
    except OSError:
        return False


def remove(path):
    import os

    try:
        os.remove(path)
    except OSError:
        pass
