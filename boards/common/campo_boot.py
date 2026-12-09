# Frozen boot hook (MICROPY_BOARD_FROZEN_BOOT_FILE), shared by every board:
# runs on every boot,
# before boot.py. The app itself is frozen into the firmware; the small
# internal-flash filesystem only holds config.json and a one-line main.py
# that starts the frozen app.
import pyb

# USB serial only: never expose the filesystem as a USB drive (a computer
# writing to it while MicroPython does corrupts it).
try:
    pyb.usb_mode("VCP")
except Exception:
    pass

MAIN = "from app.start import main\n\nmain()\n"
try:
    with open("main.py") as f:
        current = f.read()
except OSError:
    current = None
if current != MAIN:
    with open("main.py", "w") as f:
        f.write(MAIN)
del MAIN, current
