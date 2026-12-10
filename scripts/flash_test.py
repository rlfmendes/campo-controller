# Storage self-test, run on the board with: mpremote run scripts/flash_test.py
# ERASES the board's filesystem (app + config.json), formats it, then writes
# and re-reads 256 KB through the filesystem and 64 consecutive raw blocks.
import os
import pyb

os.chdir("/")
try:
    os.umount("/flash")
except OSError:
    pass
fl = pyb.Flash(start=0)

# raw: consecutive blocks in the same 4 KB sectors (the pattern that failed)
bs = 512
buf = bytearray(bs)
rd = bytearray(bs)
for b in range(4000, 4064):
    for i in range(bs):
        buf[i] = (i * 7 + b) & 0xFF
    fl.writeblocks(b, buf)
fl.ioctl(3, 0)
raw_bad = 0
for b in range(4000, 4064):
    for i in range(bs):
        buf[i] = (i * 7 + b) & 0xFF
    fl.readblocks(b, rd)
    raw_bad += rd != buf

# filesystem
os.VfsFat.mkfs(fl)
os.mount(fl, "/flash")
os.chdir("/flash")
pat = bytes(range(256)) * 4
with open("t.bin", "wb") as f:
    for _ in range(256):
        f.write(pat)
fs_bad = [0, 0]
for rnd in range(2):
    with open("t.bin", "rb") as f:
        for _ in range(256):
            fs_bad[rnd] += f.read(1024) != pat
os.remove("t.bin")

print("raw consecutive blocks bad: %d of 64" % raw_bad)
print("filesystem 1KB blocks bad: %d / %d of 256 (two reads)" % tuple(fs_bad))
print("RESULT:", "PASS - storage is reliable" if raw_bad == 0 and fs_bad == [0, 0] else "FAIL - storage corrupts data")
