# Arduino Opta WiFi — I/O web dashboard, REST API, OPC UA server and
# WiFi captive setup portal.
import sys

from app.compat import asyncio
from app.core import App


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


main()
