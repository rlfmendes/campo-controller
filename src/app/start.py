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
        # On the device, reboot after a crash instead of sitting dead.
        import time

        time.sleep(5)
        reset()
