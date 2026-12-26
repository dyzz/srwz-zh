import hashlib
import os
import sys
import time
from pathlib import Path

from bench import cases, cw, vw, windows
from checkshot import shot
from common import serial
from sweep import frames, pack


def test(k):
    first, num, nom, sha = windows()[k]
    items = [20, 21]
    if k in cases:
        items.append(19)
    if k in vw:
        items.append(0)
    if k in cw:
        items.append(4)
    if os.getenv("FOCUS"):
        items = [0, 19, 20]
    p = vw.get(k) or cw[k]
    assert hashlib.sha256(p.read_bytes()).hexdigest() == sha
    for ver in items:
        if (d / f"{k}_{ver}.actors.gz").exists() and (d / f"{k}_{ver}.bin").is_file():
            continue
        prefix = shot(k, ver, d, first, num, write=True, sim=sim)
        if (d / f"{k}_{ver}.bin").stat().st_size != num * 640 * 448 * 4:
            raise ValueError((k, ver))
        assert len(frames(prefix)) == num
        pack(prefix)
    return k


if __name__ == "__main__":
    d = Path(sys.argv[1])
    d.mkdir(exist_ok=True)
    sim = os.getenv("SIM", "./sim")
    jobs = sys.argv[2:] or list(windows())
    start = time.time()
    for i, k in enumerate(serial(test, jobs)):
        if i % 20 == 0:
            print(i, k, round(time.time() - start, 1), flush=True)
    print("done", len(jobs), time.time() - start)
