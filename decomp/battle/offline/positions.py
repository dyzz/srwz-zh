import csv
import gzip
import json
import os
import struct
import subprocess

from bench import R
from common import fmt, get


def asfloat(a):
    return struct.unpack("<f", struct.pack("<I", a))[0]


def hist(n, mode):
    path = R / f"work/re1/wide-x4/{n}-v{mode}"
    meta = json.loads((path / "meta.json").read_bytes())
    for r in map(json.loads, gzip.open(path / "trace.jsonl.gz")):
        pc = int(r["pc"], 16)
        if pc not in (0x300BA0, 0x3012C0):
            continue
        b = bytes.fromhex(r["mem"]["s2:512"])
        yield (
            r["frame"] - meta["offset"],
            get(b, 480) - 0x1597AC0,
            int(r["s2"], 16),
            128 if pc == 0x300BA0 else 130,
            *fmt(b, 492, "2H"),
            b[430],
            *fmt(b, 176, "2I"),
            get(b, 128),
            *fmt(b, 400, "2h"),
        )


def simulate(n, mode, out):
    d = json.load(open(os.environ.get("INPUTS", "inputs.json")))[str(n)]
    p = out / f"{n}-{mode}.actors"
    cmd = [
        os.environ.get("SIM", "./sim"),
        "start2/init.mem",
        "30000",
        str(mode),
        "a",
        d["path"],
        str(n),
        d["expected"],
    ]
    subprocess.run(
        cmd, check=True, env=dict(os.environ, POSITIONS=str(p)), stdout=subprocess.PIPE
    )
    return [tuple(map(int, r)) for r in csv.reader(p.open())]
