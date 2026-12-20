"""Run every SIWP pair with the chosen TWP's pilot/team setup held constant."""

import gzip
import hashlib
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

from common import get, guard, save, serial
from roster import choices, rb, siwp
from variants import base, cols, plan, seen


def alias(n, u, slot):
    entry = plan[str(n)]
    b = bytearray(Path(entry["path"]).read_bytes())
    a = 3344
    sel = get(b, a + 256)
    shot = a + 16 * sel
    member = 88 + 1628 * get(b, a + 276) + 200 * b[shot]
    assert get(b, member + 192, "H") == entry["u"] and b[shot + 4] == entry["s"]
    assert get(siwp, (21 * u + slot) * 8, "H") == n
    assert rb(u)[0] == rb(entry["u"])[0]
    struct.pack_into("<H", b, member + 192, u)
    b[shot + 4] = slot
    return b


def check(n):
    dest = out / f"{n}.json"
    if dest.exists():
        return json.loads(dest.read_bytes())
    entry = plan[str(n)]
    values = sorted(
        choices[n], key=lambda k: (k[:2] != (entry["u"], entry["s"]), k[0], k[1])
    )
    baseSig = None
    primary = None
    rows = []
    for i, (u, slot, record) in enumerate(values):
        primarySlot = (u, slot) == (entry["u"], entry["s"])
        assert primarySlot == (i == 0)
        b = alias(n, u, slot)
        name = f"{n}-u{u}s{slot}"
        ctx = out / f"{name}.ctx"
        ctx.write_bytes(b)
        log = out / f"{name}.txt"
        digest = out / f"{name}.sha"
        cmd = [
            os.getenv("SIM", "./sim"),
            "start2/init.mem",
            "30000",
            "21",
            "a",
            str(ctx),
            str(n),
        ]
        if primarySlot and "expected" in entry:
            cmd.append(entry["expected"])
        guard()
        p = subprocess.run(
            cmd,
            env=dict(os.environ, ROUTES=str(log), SIGNATURE=str(digest)),
            capture_output=True,
            timeout=100,
        )
        if p.returncode:
            raise ValueError((n, u, slot, p.returncode, p.stderr[-180:]))
        counts = dict(zip(cols, map(int, p.stdout.strip().split(b","))))
        assert (
            counts["end"] == 1
            and counts["drew"] > 0
            and counts["n"] == n
            and counts["loads"] > 0
        )
        sig = digest.read_text().strip()
        assert len(sig) == 64
        data = log.read_bytes()
        route = hashlib.sha256(data).hexdigest()
        if primarySlot:
            baseSig = sig
            primary = route
            assert data == gzip.open(base / f"{n}.gz").read(), (n, "reference path")
        item = dict(
            n=n,
            u=u,
            slot=slot,
            record=record,
            key=name,
            selected=primarySlot,
            base=n,
            TRB=rb(u)[0],
            unitID=rb(u)[1],
            signature=sig,
            route=route,
            same_packets=sig == baseSig,
            same_script=route == primary,
            summary=counts,
        )
        if sig != baseSig:
            item["path"] = str(ctx)
            (out / f"{name}.gz").write_bytes(gzip.compress(data, compresslevel=1))
        else:
            ctx.unlink()
        log.unlink()
        digest.unlink()
        rows.append(item)
    save(dest, rows)
    return rows


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    jobs = list(map(int, sys.argv[2:])) or sorted(map(int, plan))
    t = time.time()
    seen = 0
    different = 0
    failed = []
    for i, items in enumerate(serial(check, jobs)):
        seen += len(items)
        different += sum(not q["same_packets"] for q in items)
        if i % 40 == 0:
            print(i, seen, different, round(time.time() - t, 1), flush=True)
    print(len(jobs), seen, different, round(time.time() - t, 1))
