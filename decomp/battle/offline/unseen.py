"""Explain group references still absent from execution, using child call sites.

A table entry alone never proves a branch can play. Track known command
banks 0/1, inherited bank 2, replacement and detach time, and group order.
The reachability bound is local to one TWP, not the entire game.
"""

import csv
import gzip
from collections import Counter, defaultdict
from pathlib import Path

from script_assets import tracks

from common import csv_rows, fmt, get, guard, load, table
from variants import groups, script


def children(data, seq, last):
    for index, p, end in tracks(data, seq, last):
        if index <= 0:
            continue
        kind = data[p + 1]
        if kind not in (1, 128, 129):
            continue
        pos = p + 4 + {1: 0, 128: 4, 129: 8}[kind]
        bank = None
        actions = []
        for _ in range(get(data, p + 2, "H")):
            t, n, zero, mask = fmt(data, pos, "HBBI")
            assert not zero and not mask & ~0xFDF
            pos += 8 + mask.bit_count() * 4
            for _ in range(n):
                op, words = data[pos : pos + 2]
                if op in (0, 1):
                    bank = data[pos + 2]
                if op in (0, 1, 2):
                    assert words >= 1
                    actions.append((t, op, bank, data[pos + 4], data[pos + 7]))
                elif op == 3:
                    actions.append((t, op, None, None, 0))
                pos += 4 + words * 4
        assert pos == end
        for j, (t, op, bank, group, flags) in enumerate(actions):
            if op == 3:
                continue
            stop = get(data, seq + 2, "H")
            why = "parent_end"
            if j + 1 < len(actions) and actions[j + 1][0] <= stop:
                stop = actions[j + 1][0]
                why = "detach" if actions[j + 1][1] == 3 else "replace"
            yield dict(
                node=index,
                kind=kind,
                t=t,
                op=op,
                bank=bank,
                group=group,
                flags=flags,
                stop=stop,
                boundary=why,
            )


def remaining(n, rows, special):
    d = script(n)
    hdr = get(d, get(d, 4) + get(d, 16))
    incoming = defaultdict(list)
    resources = {bank: (g, tab) for bank, g, tab in groups(n, d)}
    for r in rows:
        for q in children(d, int(r["offset"]), int(r["end"])):
            incoming[q["bank"], q["group"]].append((q, r))
    for r in rows:
        if r["covered"] != "remaining":
            continue
        b, j, offset = map(int, [r["bank"], r["index"], r["offset"]])
        ids = list(map(int, r["groups"].split()))
        hits = [pair for k in ids for pair in incoming[b, k]]
        uncertain = [pair for k in ids for pair in incoming[None, k]]
        calls = [p for p in hits if p[1]["covered"] in ("primary", "probe")]
        z = dict(
            n=n,
            bank=b,
            index=j,
            offset=offset,
            groups=r["groups"],
            keys=r["keys"],
            actors=r["actors"],
            self_width=r["self_width"],
            self_tilt=r["self_tilt"],
            explicit=len(hits),
            unresolved_bank=len(uncertain),
            active=len(calls),
            reason="",
            parent="",
            node="",
            start="",
            stop="",
            boundary="",
            prefix_ticks="",
        )
        if offset in special:
            assert any(b == 4 and q["flags"] & 2 for q, _ in calls)
            z["reason"] = "controlled_target"
        elif b == 2:
            assert not hdr & 0x20000 and all(k % 5 == 4 for k in ids)
            z["reason"] = "no_hit_flag"
        elif not hits:
            z["reason"] = "inherited_bank" if uncertain else "no_local_call"
        elif not calls:
            z["reason"] = "parent_unseen"
            z["parent"] = " ".join(sorted({p["offset"] for _, p in hits}))
        else:
            resolved = []
            g, tab = resources[b]
            for q, parent in calls:
                ticks = 0
                for i, count in g[q["group"]]:
                    if i == j:
                        break
                    ticks += get(d, tab[i] + 2, "H") * count
                else:
                    raise ValueError(("bad group", n, b, j))
                assert ticks > 0
                resolved.append((ticks - (q["stop"] - q["t"]), ticks, q, parent))
            slack, ticks, q, parent = min(resolved, key=lambda v: v[0])
            z.update(
                reason="tail" if slack >= 0 else "remaining",
                parent=parent["offset"],
                node=q["node"],
                start=q["t"],
                stop=q["stop"],
                boundary=q["boundary"],
                prefix_ticks=ticks,
            )
        yield z


def check():
    by = defaultdict(list)
    for r in csv_rows("coverage.csv"):
        by[int(r["n"])].append(r)
    extra = defaultdict(set)
    for p in Path("contrast").glob("*-vs*.json"):
        v = load(p)
        extra[v["n"]].update(v["added"])
    missing = {
        (int(q["n"]), int(q["offset"]))
        for rows in by.values()
        for q in rows
        if q["covered"] == "remaining"
    }
    for p in Path("slots").glob("*.gz"):
        with gzip.open(p, "rt") as f:
            for row in csv.reader(f):
                if (int(row[1]), int(row[3])) in missing:
                    raise ValueError(("unaccounted slot sequence", p.name))
    records = []
    for n, rows in by.items():
        if any(r["covered"] == "remaining" for r in rows):
            if n % 11 == 0:
                guard()
            records.extend(remaining(n, rows, extra[n]))
    assert len(missing) == len(records)
    table("receipts/remaining.csv", records)
    print(
        "Group references after primary and flag probes",
        len(records),
        Counter(q["reason"] for q in records),
    )
    print(
        "Timing boundaries",
        Counter(q["boundary"] for q in records if q["reason"] == "tail"),
    )
    print(
        "Inherited",
        Counter((q["reason"], q["bank"]) for q in records if q["unresolved_bank"]),
    )


if __name__ == "__main__":
    check()
