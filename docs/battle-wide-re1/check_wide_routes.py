"""Correlate the SP v4/v21 actor and shadow calls with authored key records."""

import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import capture_wide_routes as cap
from check_menu import eq, field, mem, code_check
from check_wide_nodes import DOC, Archive, KeyReplay, decode, require, sources
from entry_control import write
import choice_record


@dataclass
class Update:
    pc: int
    frame: int
    node: int
    offset: int
    time: int
    before: bytes
    original: bytes
    output: bytes

    @property
    def scene(self):
        return self.pc in (cap.POINTS[0], cap.POINTS[3])

    @property
    def role(self):
        return "actor" if self.pc < cap.POINTS[3] else "shadow"


def x(data):
    return struct.unpack_from("<f", data, 176)[0] - 2048


def wing(v):
    # Strictly inside the extra horizontal field. A transform origin is
    # not a bounding box, a rasterized fragment or proof of a defect.
    return 320 < abs(v) < 1280 / 3


def check_update(u, track):
    eq(u.role, track.role, "actor or shadow")
    eq(u.scene, bool(u.before[430] & 64), "actual matrix branch")
    eq(u.before[430], u.before[270], "noninterpolated flags")
    # advance_key has already moved the cursor to the following record.
    count = len(track.keys) // 60
    index = struct.unpack_from("<H", u.before, 492)[0]
    require(index < count, "key index")
    p = 60 * ((index - 1) % count)
    eq(u.before[494:496], track.keys[p : p + 2], "authored key time")
    eq(u.before[240:292], track.keys[p + 8 : p + 60], "52-byte current key")
    eq(
        u.output[:176] + u.output[180:],
        u.original[:176] + u.original[180:],
        "projection changed other fields",
    )
    a, b = x(u.original), x(u.output)
    require(math.isfinite(a) and math.isfinite(b), "non-finite transform")
    if a != b:
        require(
            not u.scene
            and u.role == "actor"
            and track.category in ("parent", "switch"),
            "unexpected correction",
        )
        require(
            abs(b) > abs(a) and a * b > 0 and abs(b - a) < 106.668,
            "horizontal displacement",
        )


def read_updates(rows, meta, nodes):
    # The scene call branches to the same join PC as the parent call.
    # Only the v21 parent path also reaches project15 just after combine_matrix.
    current = None
    prev = (-1, -1)
    counts = Counter()
    for r in rows:
        pc = field(r, "pc")
        frame = r["frame"] - meta["offset"]
        require(
            prev[0] <= frame <= meta["ended"] and prev[1] < r["cycle"], "trace order"
        )
        prev = frame, r["cycle"]
        if pc not in (*cap.POINTS, meta["project"]):
            require(
                current is None and pc in (0x30E88C, 0x440720), "unexpected trace event"
            )
            counts[pc] += 1
            continue
        data = mem(r, "s2:512")
        eq(len(data), 512, "control block")
        h = struct.unpack_from("<I", data, 480)[0] - cap.BASE
        node = field(r, "s2")
        if pc in (cap.POINTS[0], cap.POINTS[1], cap.POINTS[3], cap.POINTS[4]):
            require(current is None and h in nodes, "nested or unknown node")
            eq(field(r, "a0"), node + 32, "transform argument")
            current = Update(
                pc,
                frame,
                node,
                h,
                struct.unpack_from("<H", data, 494)[0],
                data,
                b"",
                b"",
            )
            continue
        require(current is not None, "unpaired matrix return")
        eq(
            (frame, node, h),
            (current.frame, current.node, current.offset),
            "different matrix call",
        )
        hook = meta["mode"] == "v21" and not current.scene
        if pc == meta["project"]:
            require(hook and not current.original, "unexpected intermediate transform")
            current.original = data
            continue
        eq(pc, cap.POINTS[2 if current.role == "actor" else 5], "matrix return")
        eq(bool(current.original), hook, "missing intermediate transform")
        current.original = current.original or data
        current.output = data
        check_update(current, nodes[h])
        yield current
        current = None
    require(
        current is None and counts[0x440720] == 1 and counts[0x30E88C] > 0,
        "incomplete trace",
    )


def align(twp, nodes, left, right):
    rows = []
    totals = Counter()
    last = {}
    seen = set()
    h = hashlib.sha256()
    delta = right[0].frame - left[0].frame
    common = min(left[-1].frame, right[-1].frame - delta)
    a = [u for u in left if u.frame <= common]
    b = [u for u in right if u.frame - delta <= common]
    eq(len(a), len(b), "paired update count")
    for first, second in zip(a, b):
        eq(
            (second.frame - delta, second.pc, second.node, second.offset),
            (first.frame, first.pc, first.node, first.offset),
            "aligned matrix calls",
        )
        eq(second.before, first.before, "aligned object before call")
        eq(second.original, first.output, "uncorrected result versus v4")
        h.update(second.before + second.original + second.output)
        changed = second.original != second.output
        totals["changed"] += changed
        totals["scene"] += second.scene
        if second.scene and wing(x(second.output)):
            totals["wing"] += 1
            seen.add(second.frame)
        key = (second.offset, second.node)
        prior = last.get(key)
        if prior and prior.scene != second.scene and prior.frame + 1 == second.frame:
            n = nodes[second.offset]
            eq(n.category, "switch", "branch change in a fixed track")
            rows.append(
                dict(
                    twp=twp,
                    bank=n.bank,
                    sequence=n.sequence,
                    node=n.node,
                    kind=n.kind,
                    offset=hex(n.offset),
                    v4=first.frame,
                    v21=second.frame,
                    time=second.time,
                    scene=int(second.scene),
                    local0=struct.unpack_from("<h", prior.before, 400)[0],
                    local1=struct.unpack_from("<h", second.before, 400)[0],
                    x0=round(x(prior.output), 4),
                    x1=round(x(second.output), 4),
                    raw0=round(x(prior.original), 4),
                    raw1=round(x(second.original), 4),
                )
            )
        last[key] = second
    return dict(
        twp=twp,
        v4=len(left),
        v21=len(right),
        shift=delta,
        paired=len(a),
        scene=totals["scene"],
        changed=totals["changed"],
        wing=totals["wing"],
        wing_frames=len(seen),
        switches=len(rows),
        comparison=h.hexdigest(),
    ), rows


def load(root, twp, mode, nodes, expected):
    d = root / f"{twp}-{mode}"
    meta = json.loads((d / "meta.json").read_text())
    for k, value in dict(expected, mode=mode, twp=twp).items():
        eq(meta[k], value, k)
    eq(meta["offset"] - meta["start"], 5, "press duration")
    path = d / "trace.jsonl.gz"
    eq(cap.sha(path.read_bytes()), meta["trace"], "trace hash")
    with gzip.open(path) as f:
        return list(read_updates(map(json.loads, f), meta, nodes))


def verify(root, joined):
    asset = Archive("TWP")
    baseline = sources()
    build = choice_record.report()["versions"]["sp"]
    eq(cap.sha(joined.read_bytes()), build["gnu"], "verified RE1-W link")
    ranges = cap.joined_ranges(
        joined.read_bytes(), cap.image("jp"), *cap.choice_build.settings("sp")
    )
    disc = cap.image("v4")
    diffs = [list(r) for r in code_check(disc, disc, ranges)]
    project = cap.wide.base.build()[1]["project15"] + 16
    cap.wide.build()
    reports = []
    changes = []
    with TemporaryDirectory() as d:
        engines = [KeyReplay(d, k) for k in ("-O0", "-O2")]
        for twp in cap.IDS:
            nodes = decode(asset, twp, engines, baseline["TWP", twp])
            expected = dict(
                script=cap.sha(asset.read(twp)),
                seed=cap.sha(cap.seed_path(twp).read_bytes()),
                joined=build["gnu"],
                project=project,
                checked=build["mw"]["checked_bytes"],
                differences=diffs,
                resident=cap.checkpoints(twp),
                ended=cap.LIMITS[twp],
            )
            left, right = (
                load(root, twp, mode, nodes, expected) for mode in ("v4", "v21")
            )
            report, rows = align(twp, nodes, left, right)
            reports.append(
                dict(
                    report,
                    **{
                        k: expected[k]
                        for k in ("script", "seed", "joined", "checked", "ended")
                    },
                )
            )
            changes.extend(rows)
            print(
                twp,
                report["paired"],
                "paired,",
                report["changed"],
                "corrected,",
                report["wing"],
                "scene wing,",
                report["switches"],
                "switches",
            )
    return {"wide-routes.csv": reports, "wide-transitions.csv": changes}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    with TemporaryDirectory() as d:
        for name, rows in verify(args.root, args.joined).items():
            path = Path(d) / name
            write(path, rows)
            target = DOC / name
            if args.write:
                target.write_bytes(path.read_bytes())
            else:
                eq(path.read_bytes(), target.read_bytes(), name)
            print(name, cap.sha(path.read_bytes()))
