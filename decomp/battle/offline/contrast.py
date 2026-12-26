"""Small controlled checks. A menu input, a synthetic defender and a slot alias have different provenance."""

import gzip
import hashlib
import os
import subprocess
from pathlib import Path

from common import get, guard, load, save, table
from flight import cols
from variants import base, groups, plan, script


def execute(stem, n, path, expected=None):
    env = dict(os.environ, ROUTES=str(stem) + ".txt", SIGNATURE=str(stem) + ".sha")
    cmd = [os.environ["SIM"], "start2/init.mem", "30000", "21", "a", str(path), str(n)]
    if expected:
        cmd.append(str(expected))
    p = subprocess.run(cmd, env=env, check=True, capture_output=True, timeout=120)
    summary = dict(zip(cols, map(int, p.stdout.strip().split(b",")), strict=True))
    assert summary["n"] == n and summary["end"] == 1 and summary["drew"] > 0
    log = stem.with_suffix(".txt")
    data = log.read_bytes()
    sig = stem.with_suffix(".sha")
    signed = sig.read_text().strip()
    assert len(signed) == 64
    stem.with_suffix(".gz").write_bytes(gzip.compress(data, compresslevel=2))
    log.unlink()
    sig.unlink()
    seqs = sorted({int(r.split(b",")[3]) for r in data.splitlines()})
    return dict(
        key=stem.name,
        n=n,
        path=str(path),
        summary=summary,
        signature=signed,
        route=hashlib.sha256(data).hexdigest(),
        all=seqs,
    )


def alternate(out):
    data = []
    for row in load("alternate_menu/checks.json"):
        guard()
        n = row["n"]
        k = row["key"]
        info = {
            key: row.get(key) for key in ["key", "n", "u", "slot", "status", "diff"]
        }
        item = next(r for r in load(f"slots/{n}.json") if r["key"] == k)
        if row["status"] == "ok":
            stem = out / k
            folder = Path("alternate_menu", k)
            src = folder / f"{n}.ctx"
            dst = folder / f"{n}.out"
            packet = execute(stem, n, src, dst)
            diff = [
                i
                for i, (a, b) in enumerate(
                    zip(src.read_bytes(), Path(item["path"]).read_bytes(), strict=True)
                )
                if a != b
            ]
            info.update(
                sameDraw=int(packet["signature"] == item["signature"]),
                sameRoute=int(packet["route"] == item["route"]),
                firstDiff=diff[0] if diff else "",
                lastDiff=diff[-1] if diff else "",
                signature=packet["signature"],
            )
            save(stem.with_suffix(".json"), packet)
        data.append(info)
    table("receipts/alternate.csv", data, list(max(data, key=len)))
    print(
        "Native alternate checks",
        [(r["key"], r["status"], r.get("sameDraw"), r.get("sameRoute")) for r in data],
        flush=True,
    )


def special(out):
    # The child dispatch for bank 4 with flag bit 1 checks target->special.
    # Use the one real TRB with the required flag and a complete existing
    # 200-byte member, leaving all other fields of the recipient context intact.
    si = Path("v4media/SIRB.BIN").read_bytes()
    available = []
    for a, name, j, start, *_ in load("v4media/meta.json"):
        if name != "TRB":
            continue
        with Path("v4media", f"{a}-{start}.dat").open("rb") as f:
            head = f.read(8192)
            if len(head) < 32:
                continue
            q = get(head, 4) + get(head, 16)
            if q >= len(head):
                raise ValueError(j)
            if get(head, q) & 0x10000:
                available.append(j)
    opts = sorted(
        (r["n"], r["u"])
        for r in plan.values()
        if r["mode"] == "simple" and get(si, 12 * r["u"], "H") in available
    )
    print("TRB with special target flag", available, opts, flush=True)
    donor, u = opts[0]
    n = 68
    v = plan[str(n)]
    target = bytearray(Path(v["path"]).read_bytes())
    template = Path(plan[str(donor)]["path"]).read_bytes()
    org = 88 + 1628 * get(template, 3344 + 276)
    dest = 88 + 1628 * (1 - get(target, 3344 + 276))
    assert get(template, org + 192, "H") == u
    target[dest : dest + 200] = template[org : org + 200]
    stem = out / f"{n}-vs{u}"
    path = stem.with_suffix(".ctx")
    path.write_bytes(target)
    packet = execute(stem, n, path)
    expected = next(tab[1] for b, g, tab in groups(n, script(n)) if b == 4)
    original = set(int(z.split(b",")[3]) for z in gzip.open(base / f"{n}.gz"))
    assert expected not in original and expected in packet["all"]
    packet.update(
        donor=donor,
        unit=u,
        added=sorted(set(packet["all"]) - original),
        expected_offset=expected,
        provenance="controlled_defender",
    )
    save(stem.with_suffix(".json"), packet)
    print("special defender", stem, expected, packet["added"], flush=True)


if __name__ == "__main__":
    d = Path("contrast")
    d.mkdir(exist_ok=True)
    special(d)
    if Path("alternate_menu/checks.json").is_file():
        alternate(d)
