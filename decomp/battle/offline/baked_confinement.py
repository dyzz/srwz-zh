"""Check that a local edge correction stays on the intended side.

Compare an intact reference run with one replacement TWP on the same
media. Dispatch both aspect ratios independently. A different route,
timing, 4:3 pixel or wide pixel outside the requested edge fails. This
also catches wrapped geometry and inherited drawing state that the
per-instance detector cannot attribute to the displaced unit.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from baked_guard import Guard, environment, probe
from baked_mounts import reference, verify
from baked_projection import spans
from baked_review import check, digest


def region(original, changed, side):
    check(side in ("left", "right", "neither"), "unknown edge")
    check(original.shape == changed.shape == (448, 640, 4)
          and original.dtype == changed.dtype == np.uint8, "expected raw RGBA")
    # The fourth channel carries GS state. Only RGB reaches the display.
    delta = np.max(np.abs(original[:, :, :3].astype(np.int16) - changed[:, :, :3]), axis=2)
    y, x = np.nonzero(delta)
    left, right = int((x < 80).sum()), int((x >= 560).sum())
    center = len(y) - left - right
    allowed = {"left": left, "right": right, "neither": 0}[side]
    limits = [int(x.min()), int(y.min()), int(x.max()), int(y.max())] if len(y) else []
    return dict(left=left, right=right, center=center, pixels=len(y), peak=int(delta.max()),
                outside=len(y) - allowed, bounds=limits)


def windows(clocks, scene, first, last, group=None):
    check(0 <= first <= last, "invalid interval")
    selected = {f for f, (g, j, t) in clocks.items() if (group is None or group == g)
                and j == scene and first <= t <= last}
    check(selected, "unvisited clocks")
    # Include the three preceding fields used to reconstruct a screenshot
    # and three following fields, even across a camera cut.
    return sorted({n for f in selected for n in range(f-3, f+4) if n in clocks})


def check_routes(original, changed):
    """Inserting keys moves later script offsets. Require a bijection
    for both the sequence and resource offsets. Dispatch instances,
    lengths, clocks, roles and flags must still match in order.
    """
    forward, reverse = {}, {}
    for left, right in zip(original.splitlines(), changed.splitlines(), strict=True):
        a, b = left.split(b","), right.split(b",")
        check(len(a) == len(b) == 11 and a[:3] == b[:3] and a[4:10] == b[4:10],
              f"changed trial dispatch: {left!r} to {right!r}")
        for i, base in ((3, 10), (10, 16)):
            x, y = int(a[i], base), int(b[i], base)
            check(forward.setdefault((i, x), y) == y and reverse.setdefault((i, y), x) == x,
                  "changed dispatch identity")


def compare(cmd, env, folder, files, row, candidate, size, fields, side):
    clocks = spans(files[1])
    check(fields and fields == sorted(set(fields)) and set(fields) <= clocks.keys(), "invalid fields")
    counts, changed = Counter(), []
    for fmt in (0, 23):
        command = list(cmd)
        command[3] = str(fmt)
        for start in range(0, len(fields), 40):
            marks = fields[start:start+40]
            before = probe(command, env, folder, marks)
            if fmt:
                verify(files, row, before)
            after = probe(command, dict(env, MEDIA=str(candidate)), folder, marks)
            check(before[0]["size"] == row["size"] and before[1] == files[0] and spans(before[2]) == clocks,
                  "changed reference control")
            expected = dict(before[0], size=size)
            mismatch = {k: (expected.get(k), after[0].get(k)) for k in expected.keys() | after[0].keys()
                        if expected.get(k) != after[0].get(k)}
            check(not mismatch, f"changed trial execution ({fmt}): {mismatch}")
            check_routes(before[1], after[1])
            check(spans(after[2]) == clocks, "changed trial camera")
            views = [np.frombuffer(r[3], np.uint8).reshape(len(marks), 448, 640, 4) for r in (before, after)]
            for field, control, trial in zip(marks, *views, strict=True):
                item = region(control, trial, side if fmt else "neither")
                counts["wide" if fmt else "plain"] += 1
                if item["pixels"]:
                    group, scene, clock = clocks[field]
                    changed.append(dict(field=field, format=fmt, group=group, scene=scene, clock=clock, **item))
                    counts["changed_wide" if fmt else "changed_plain"] += 1
                    counts["outside"] += item["outside"]
    return dict(counts=counts, changed=changed, passed=not counts["outside"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "out", "sim", "media", "bootstrap", "replacement"):
        parser.add_argument("--" + name, required=True, type=Path,
                            nargs="+" if name == "bootstrap" else None)
    parser.add_argument("--side", choices=["left", "right"], required=True)
    parser.add_argument("--group", type=int)
    parser.add_argument("--scene", type=int, required=True)
    parser.add_argument("--clocks", nargs=2, type=int, required=True)
    args = parser.parse_args()
    for name in ("source", "out", "sim", "media", "replacement"):
        setattr(args, name, getattr(args, name).resolve())
    args.bootstrap = [p.resolve() for p in args.bootstrap]
    check(not args.out.is_relative_to(args.source) and not args.out.is_relative_to(args.media)
          and args.out != args.replacement and args.out.suffix == ".json", "use separate JSON output")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    guard = Guard(args)
    raw = (args.source / "receipt.json").read_bytes()
    row = json.loads(raw)
    cmd, files, _ = reference(args, guard, args.source, row)
    weapon = guard.members[row["n"]]
    name = f"{weapon[0]}-{weapon[3]}.dat"
    replacement = args.replacement.read_bytes()
    check(digest(replacement) != row["weapon"], "unchanged member")
    fields = windows(spans(files[1]), args.scene, *args.clocks, args.group)
    with TemporaryDirectory(dir=args.out.parent) as temp:
        folder = Path(temp)
        media = folder / "media"
        media.mkdir()
        (folder / "voice.msh").symlink_to(args.media.parent / "voice.msh")
        for resource in args.media.iterdir():
            if resource.name not in ("manifest.json", name):
                (media / resource.name).symlink_to(resource)
        (media / name).write_bytes(replacement)
        cfg = row["inputs"]
        env = environment(cfg, args.media, folder)
        env["VOICE_LAG"] = str(cfg["delay"])
        report = compare(cmd, env, folder, files, row, media, len(replacement), fields, args.side)
        report.update(receipt=digest(raw), baseline=row["weapon"], trial=digest(replacement), n=row["n"],
                      group=args.group, scene=args.scene, clocks=args.clocks, side=args.side)
        tmp = folder / "result"
        tmp.write_text(json.dumps(report, indent=2) + "\n")
        tmp.replace(args.out)
    print(dict(report["counts"]))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
