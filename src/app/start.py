# Entry point. In the custom firmware this module is frozen and the
# filesystem's main.py is just `from app.start import main; main()`.
import sys

from .compat import asyncio
from .core import App


def main():
    try:
        asyncio.run(App().run())
    except KeyboardInterrupt:
        print("stopped")
    except Exception as e:
        try:
            import machine

            reset = machine.reset
        except (ImportError, AttributeError):
            raise e  # emulator / host: just crash
        sys.print_exception(e)
        # On the device, reboot after a crash instead of sitting dead:
        # red fast blink on the reset LED for 5 s first (see leds.py).
        import time

        try:
            from machine import Pin

            red, green, user = Pin("LEDR", Pin.OUT), Pin("LEDG", Pin.OUT), Pin("LEDB", Pin.OUT)
            green.value(1)  # active low: off
            user.value(1)
            for k in range(25):
                red.value(k % 2)
                time.sleep(0.2)
        except Exception:
            time.sleep(5)
        try:
            from app.core import _leave_wifi

            _leave_wifi()
        except Exception:
            pass
        reset()
