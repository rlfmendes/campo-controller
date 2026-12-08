# Runs before main.py. Keep it minimal so a broken main.py can still be
# fixed over USB (mpremote).
import gc

# USB serial only: don't expose the flash as a USB drive. If the computer
# mounts it while MicroPython writes to it (mpremote, config.json), the
# FAT filesystem gets corrupted.
try:
    import pyb

    pyb.usb_mode("VCP")
except Exception:
    pass

gc.collect()
