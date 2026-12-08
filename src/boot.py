# Runs before main.py. Keep it minimal so a broken main.py can still be
# fixed over USB (mpremote / Arduino Lab for MicroPython).
import gc

gc.collect()
