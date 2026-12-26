"""Collect only the menu inputs at phase_prepare and its return. No render claims."""

import hashlib
import json
import struct
import sys
from pathlib import Path

from capture_wide_routes import CARD, DISCS, Armsx2Session, read_trace
from check_world import field, mem
from replay import G

from common import DOCS, R, csv_rows, get, guard, save, sha256


def choices():
    items = {}
    for row in csv_rows(DOCS / "plan.csv"):
        entry = {k: int(row[k]) for k in ("n", "u", "s", "p", "rec", "flags")}
        entry.update(
            default=row["mode"],
            mode=row["mode"],
            reason=row["reason"],
            patches=json.loads(row["patches"]),
        )
        if row["donor"]:
            entry.update(
                donor=int(row["donor"]), formation=int(row["formation"] or 0) or None
            )
        items[entry["n"]] = entry
    return items


def selected(dst):
    ids = []
    for i in range(get(dst, 4256)):
        a = 3344 + 304 * i
        slot = get(dst, a + 256)
        ids.append(get(dst, a + 16 * slot + 8, "H"))
    return ids


def collect(vm, name, out, seed, entry):
    n, u, s, p = (entry[a] for a in ("n", "u", "s", "p"))
    vm.cmd("untrace")
    vm.cmd("load " + str(seed.resolve()))
    for a in (0xFB9000, 0xFB90A0):
        vm.cmd(f"poke {a + 8:x} " + struct.pack("<II", u, p).hex())
        vm.cmd(
            f"poke {a + 68:x} "
            + struct.pack("<B" if name == "normal" else "<H", s).hex()
        )
        for ofs, data in entry.get("patches", []):
            vm.cmd(f"poke {a + ofs:x} " + bytes.fromhex(data).hex())
    vm.run(26)
    for a in [0x2E9670, 0x30E190]:
        vm.cmd(f"trace {a:x} @5a2c30:4096 @5a3c30:200")
    vm.press("start")
    start = vm.frame
    vm.run(110)
    hits = read_trace(vm, out / "part")
    record = entry | dict(mode=name, ticks=[h["frame"] - start for h in hits])
    if len(hits) != 2:
        record["status"] = "no-entry"
    else:
        assert [field(h, "pc") for h in hits] == [0x2E9670, 0x30E190]
        src, dst = [mem(h, "@5a2c30:4096") + mem(h, "@5a3c30:200") for h in hits]
        ids = selected(dst)
        record.update(
            ids=ids,
            status="ok" if ids[0] == n else "mismatch",
            actual=get(dst, 88 + 192, "H"),
            slot=dst[3348],
            start=hashlib.sha256(src).hexdigest(),
            end=hashlib.sha256(dst).hexdigest(),
        )
        (out / f"{n}.ctx").write_bytes(src)
        (out / f"{n}.out").write_bytes(dst)
    (out / f"{n}.json").write_text(json.dumps(record))
    return record


def inject(g, entry, out):
    # Three SIWP references do not have a weapon record in SP. Use the
    # nearest registered slot of this same unit, marking it synthetic forever.
    n = entry["n"]
    source = g[entry["donor"]]
    assert entry["rec"] == 0 and source["u"] == entry["u"] and source["p"] == entry["p"]
    buf = bytearray(Path(source["path"]).read_bytes())
    assert get(buf, 3344 + 256) == 0 and buf[3348] == source["s"]
    if entry["formation"]:
        team = bytearray(Path(g[entry["formation"]]["path"]).read_bytes())
        team[88:288] = buf[88:288]
        assert get(team, 3344 + 256) == 0 and team[3344 + 285] == 1
        buf = team
    buf[3348] = entry["s"]
    path = out / f"{n}.ctx"
    path.write_bytes(buf)
    return entry | dict(path=str(path), start=sha256(path))


def gather():
    out = Path("captured")
    out.mkdir(exist_ok=True)
    normal = Path("seeds/normal.p2s").resolve()
    items = choices()
    pending = []
    results = {}
    for n, e in items.items():
        if e["mode"] == "synthetic":
            continue
        f = out / f"{n}.json"
        if f.is_file():
            r = json.loads(f.read_bytes())
            if r["status"] == "ok" and all(r[k] == e[k] for k in e):
                results[n] = r
                continue
        pending.append(e)
    if pending:
        with Armsx2Session(
            DISCS["v4"][0], CARD, out.resolve(), renderer="sw", command_timeout=180
        ) as vm:
            vm.run(170)
            if not normal.exists():
                normal.parent.mkdir(exist_ok=True)
                vm.cmd("load " + str((R / "work/re1/cold/menu.p2s").resolve()))
                vm.press("circle")
                vm.run(132)
                assert vm.read_ram(0x4CB494, 1) == bytes([1])
                vm.cmd("state " + str(normal))
            for j, e in enumerate(pending):
                guard()
                n = e["n"]
                mode = e["mode"]
                seed = normal if mode == "normal" else G / "infinity/pre.p2s"
                r = collect(vm, mode, out.resolve(), seed, e)
                if r["status"] != "ok":
                    raise ValueError((n, r["status"]))
                results[n] = r
                if j % 25 == 0:
                    print(j, len(pending), n, flush=True)
    for n, r in results.items():
        r.update(path=str(out / f"{n}.ctx"), expected=str(out / f"{n}.out"))
        for name, key in [("path", "start"), ("expected", "end")]:
            assert Path(r[name]).stat().st_size == 4296 and sha256(r[name]) == r[key]
    for n, e in items.items():
        if e["mode"] == "synthetic":
            results[n] = inject(results, e, out)
    verify(results)
    save("inputs.json", results)


def verify(rows):
    expected = {int(r["n"]): r for r in csv_rows(DOCS / "plan.csv")}
    assert len(rows) == len(expected) == 1242
    counts = {}
    bad = []
    siwp = Path("media/SIWP.BIN").read_bytes()
    for e in rows.values():
        n = e["n"]
        assert get(siwp, (21 * e["u"] + e["s"]) * 8, "H") == n
        buf = Path(e["path"]).read_bytes()
        assert len(buf) == 4296 and hashlib.sha256(buf).hexdigest() == e["start"]
        if e["mode"] != "synthetic":
            result = Path(e["expected"]).read_bytes()
            assert (
                len(result) == 4296
                and selected(result)[0] == n
                and sha256(e["expected"]) == e["end"]
            )
        counts[e["mode"]] = counts.get(e["mode"], 0) + 1
        if any(e.get(k, "") != expected[n][k] for k in ("start", "end")):
            bad.append(n)
    if bad:
        raise ValueError(("Input snapshot hashes differ from the recorded sweep", bad))
    print("Captured menu and controlled inputs", counts, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        verify(json.load(open("inputs.json")))
    else:
        gather()
