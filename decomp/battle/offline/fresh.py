"""External confirmation via SW ARMSX2, selecting frames only by audited script cursor order."""

import csv
import gzip
import hashlib
import json
import shutil
import struct
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

from capture_wide_routes import CARD, DISCS, Armsx2Session, read_trace, wide
from check_world import field, mem
from replay import BASE, G

from common import get, guard
from variants import base, manifest, plan


def arm(vm):
    vm.cmd("trace 2ff5b0 s4:272")


def fetch(vm, tmp, root, sz):
    by = defaultdict(list)
    for r in read_trace(vm, tmp):
        if field(r, "pc") != 0x2FF5B0:
            continue
        seq = field(r, "v0") - BASE
        if not 0 <= seq < sz:
            continue
        b = mem(r, "s4:272")
        assert get(b, 264) == field(r, "v0")
        by[r["frame"] - root].append((seq, get(b, 268, "H")))
    return by


def select(vm, n):
    r = plan[str(n)]
    assert "expected" in r
    seed = G / "infinity/pre.p2s" if r["mode"] == "simple" else Path("seeds/normal.p2s")
    vm.cmd("untrace")
    vm.cmd("load " + str(seed.resolve()))
    for a in (0xFB9000, 0xFB90A0):
        vm.cmd(f"poke {a + 8:x} " + struct.pack("<II", r["u"], r["p"]).hex())
        vm.cmd(
            f"poke {a + 68:x} "
            + struct.pack("<B" if r["mode"] == "normal" else "<H", r["s"]).hex()
        )
        for ofs, x in r.get("patches", []):
            vm.cmd(f"poke {a + ofs:x} " + x)
    vm.run(26)
    for a in [0x2E9670, 0x30E190]:
        vm.cmd(f"trace {a:x} @5a2c30:4096 @5a3c30:200")
    vm.press("start")
    vm.run(110)
    hits = read_trace(vm, folder / "part")
    assert [field(h, "pc") for h in hits] == [0x2E9670, 0x30E190]
    for h, s in zip(hits, ("path", "expected")):
        assert mem(h, "@5a2c30:4096") + mem(h, "@5a3c30:200") == Path(r[s]).read_bytes()
    vm.cmd("untrace")


def signature(rows, t, n=3):
    return tuple(tuple(rows.get(t + i, [])) for i in range(-n, n + 1))


def locate(vm, n, targets):
    meta0 = manifest[n]
    rows = defaultdict(list)
    with gzip.open(base / f"{n}.gz", "rt") as f:
        for r in csv.reader(f):
            rows[int(r[0])].append((int(r[3]), int(r[4])))
    for t in targets:
        assert rows[t], (n, t)
    select(vm, n)
    start = vm.frame
    have = defaultdict(list)
    states = []
    found = {}
    snapshots = {}
    arm(vm)
    left = 0
    stamps = {}
    while left < max(rows) + 1700 and len(found) < len(targets):
        now = vm.frame - start
        path = folder / f"search-{n}-{now}.p2s"
        vm.cmd("state " + str(path))
        states.append((now, path))
        vm.run(180)
        left = vm.frame - start
        h = fetch(vm, folder / "part", start, meta0[5])
        have.update(h)
        if h and not stamps:
            b = vm.read_ram(BASE, meta0[5])
            assert hashlib.sha256(b).hexdigest() == meta0[6]
            stamps["sha"] = meta0[6]
        for t in targets:
            if t in found:
                continue
            matches = [
                j
                for j, v in have.items()
                if rows[t] == v
                and j + 3 < left
                and signature(have, j) == signature(rows, t)
            ]
            if not matches:
                continue
            hit = matches[0]
            chosen, a = next((j, p) for j, p in reversed(states) if j <= hit - 18)
            dest = folder / f"{n}-{t}.p2s"
            # This is a runner savestate; move it out of the search cache after the loop.
            snapshots[t] = (a, dest)
            found[t] = dict(
                n=n,
                t=t,
                elapsed=hit,
                seed=dest.name,
                advance=hit - chosen,
                at=chosen,
                cursor=rows[t],
                candidates=len(matches),
                **stamps,
            )
            print("found", n, t, hit, chosen, rows[t][0], len(matches), flush=True)
        if h:
            print("block", n, now, left, len(h), next(iter(h.items())), flush=True)
        if len(states) > 3:
            old = states[-4][1]
            if old not in [s[0] for s in snapshots.values()]:
                old.unlink(missing_ok=True)
    vm.cmd("untrace")
    for t, (a, dest) in snapshots.items():
        if a != dest:
            shutil.copyfile(a, dest)
        seed = dest.read_bytes()
        found[t]["state"] = hashlib.sha256(seed).hexdigest()
        found[t]["neighbors"] = {
            str(i): have.get(found[t]["elapsed"] + i, []) for i in range(-6, 7)
        }
        dest.with_suffix(".json").write_text(json.dumps(found[t]))
    for _, p in states:
        p.unlink(missing_ok=True)
    if len(targets) > len(found):
        print("missed", n, set(targets) - set(found), flush=True)
    return found


def clips(vm, case, ver, side=7):
    n, t = int(case["n"]), int(case["t"])
    name = f"{n}-{t}_{ver}"
    seed = folder / case["seed"]
    assert hashlib.sha256(seed.read_bytes()).hexdigest() == case["state"]
    vm.cmd("untrace")
    vm.cmd("load " + str(seed))
    check = None
    if ver == 21:
        check = wide.install(vm, frozen, extra)
    elif ver == 0:
        vm.cmd("poke 81da50 00000000")
        assert vm.read_ram(0x81DA50, 4) == bytes(4)
    else:
        assert ver == 4
    begin = vm.frame
    advance = case["advance"]
    left = advance - side - 3
    vm.run(left)
    arm(vm)
    files = {}
    for i in range(-side - 2, side + 4):
        vm.run(1)
        if i >= -side - 1:
            key = f"{name}-{i + side + 1:02}"
            path = vm.shot(key)
            files[vm.frame - begin - advance] = path.name
    data = fetch(vm, folder / "part", begin, manifest[n][5])
    vm.cmd("untrace")
    if check:
        check()
    out = {
        "case": name,
        "files": files,
        "frames": data,
        "begin": begin,
        "offset": advance,
    }
    (folder / (name + ".json")).write_text(json.dumps(out))
    print(
        "window",
        n,
        t,
        ver,
        [(j - advance, u[0]) for j, u in data.items() if abs(j - advance) < 3],
        flush=True,
    )


def run(items):
    with Armsx2Session(
        DISCS["v4"][0], CARD, folder, renderer="sw", command_timeout=180
    ) as vm:
        vm.run(170)
        for n, ts in items.items():
            try:
                guard()
                t0 = time.monotonic()
                missing = [t for t in ts if not (folder / f"{n}-{t}.json").exists()]
                if missing:
                    locate(vm, n, missing)
                for t in ts:
                    p = folder / f"{n}-{t}.json"
                    if not p.is_file():
                        continue
                    for v in (21, 0, 4):
                        if not (folder / f"{n}-{t}_{v}.json").exists():
                            clips(vm, json.loads(p.read_bytes()), v)
                print("done", n, round(time.monotonic() - t0, 1), flush=True)

            except Exception:
                traceback.print_exc()
                print("failed", n, flush=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    folder.mkdir(exist_ok=True, parents=True)
    frozen = wide.base.build()
    extra = wide.build()
    items = defaultdict(list)
    for s in sys.argv[2:]:
        n, t = map(int, s.split("-"))
        items[n].append(t)
    run(items)
