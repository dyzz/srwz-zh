"""Paths, endian loads and conservative single-worker scheduling for SP experiments."""

import csv
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parents[2]
DOCS = R / "docs/battle-wide-offline"
RE1 = R / "docs/battle-wide-re1"
sys.path.extend((str(RE1), str(R / "decomp/sp/matching"), str(R / "tools")))
if not __debug__:
    raise RuntimeError("Use Python with assertions enabled")
for name in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "N",
):
    os.environ[name] = "1"
os.environ.setdefault("MEDIA", "v4media")
os.environ.setdefault("ROUTES_DIR", "clocked")
os.environ.setdefault("INPUTS", "inputs.json")
os.environ.setdefault("SIM", "./sim")


def guard():
    """No new job under memory pressure. Stop before exhausting disk space."""
    while True:
        if shutil.disk_usage(".").free < 10 * 1024**3:
            raise RuntimeError("Low space. Resume later from the last complete weapon.")
        if Path("pause-offline").exists():
            raise SystemExit("pause-offline is set. Stopped at the last checkpoint.")
        pause = False
        if sys.platform == "darwin":
            pressure = int(
                subprocess.check_output(
                    ["sysctl", "-n", "kern.memorystatus_vm_pressure_level"]
                )
            )
            pause |= pressure > 1
        if not pause:
            return
        print(
            "Waiting for memory pressure to clear",
            time.ctime(),
            flush=True,
        )
        time.sleep(30)


def fmt(b, a, f="I"):
    return struct.unpack_from("<" + f, b, a)


def get(b, a, f="I"):
    return fmt(b, a, f)[0]


def sha256(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load(p):
    return json.loads(Path(p).read_bytes())


def save(p, data):
    p = Path(p)
    temp = p.with_name(p.name + ".pending")
    temp.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
    temp.replace(p)


def table(path, rows, cols=None):
    rows = iter(rows)
    if cols is None:
        first = next(rows)
        cols = list(first)
    else:
        first = None
    with Path(path).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n")
        w.writeheader()
        if first is not None:
            w.writerow(first)
        w.writerows(rows)


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def csvs(name):
    return csv_rows(R / ("docs/battle-wide-sp-" + name))


def serial(fn, items):
    for it in items:
        guard()
        yield fn(it)
