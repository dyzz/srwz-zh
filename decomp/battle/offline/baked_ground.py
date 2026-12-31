"""Find ground shadows in the added margins at camera boundaries and holds.

Read receipts from baked_review.py --ground. The scan uses the width and
transform at submission time. A hit can belong to a visible unit, be covered,
or be fading. To see the contribution, supply the same --sim, --media and
--bootstrap as the review. This draws the same fields with just the selected
shadow omitted, without changing the game state or the camera clock.

--stationary N additionally checks an edge shadow that waits N consecutive
fields while the camera clock advances. Its x can be far past 16:9 when a
large target is magnified. The width in the trace already includes the
selected target's size, but not the magnification.

--submitted scores only the lines drawn on the requested field. The other
lines in a normal screenshot can still contain a moving shadow from up to
three earlier fields, even if that shadow is now hidden.

On a TRI path, track_offset is still measured from the TWP load base.
The triple stage in stderr identifies the TRICMN member. A magnified
shadow can also cross the GS coordinate limit. Such a submission is
measured on both edges, even when nominal reach is negative.

--paired renders both images from one execution. Each version has its
own field history. Leave it off to cross-check with independent runs.
"""
import argparse
import csv
from dataclasses import dataclass
import gzip
from itertools import groupby
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from baked_guard import Guard, environment, probe
from baked_review import EDITION, check, digest, intact

BORDER, WIDE = 320, 1280 / 3
COLUMNS = ("source", "file", "group", "camera", "edge", "clock", "held", "track_offset", "role", "member",
           "width", "scale", "x", "y", "reach", "active", "tested", "field", "side_pixels", "peak", "sheet")


@dataclass(frozen=True)
class Ground:
    field: int
    offset: int
    kind: int
    alpha: int
    width: int
    height: int
    role: int
    member: int
    x: float
    y: float
    sx: float
    sy: float

    @classmethod
    def parse(cls, line):
        r = line.split(b",")
        check(len(r) == 12, "ground trace columns")
        item = cls(*map(int, r[:8]), *map(float, r[8:]))
        check(item.kind in (130, 131) and 0 <= item.alpha <= 255 and item.field >= 1
              and 0 <= item.offset < 0x2000000 and 0 <= item.width <= 65535 and 0 <= item.height <= 65535
              and all(map(math.isfinite, (item.x, item.y, item.sx, item.sy))), "invalid ground trace")
        return item

    def reach(self):
        return WIDE - abs(self.x) + self.width * abs(self.sx) / 2

    def outside(self):
        """The whole submitted width clears 4:3, allowing two GS units for rounding."""
        return abs(self.x) - self.width * abs(self.sx) / 2 >= BORDER - 2

    def vertical_wrap(self):
        return abs(self.y) + self.height * abs(self.sy) / 2 >= 2046

    def wraps(self):
        # GS XY is unsigned 12.4 around (2048, 2048). A single far
        # vertex can bring a primitive back across the entire display.
        # Allow two GS units for rounding in either direction.
        return abs(self.x) + self.width * abs(self.sx) / 2 >= 2046 or self.vertical_wrap()

    def drawable(self):
        return bool(self.alpha and self.width and self.height and self.sx and self.sy)

    def overflow(self):
        """An active primitive could wrap onto a visible scanline.
        The vertical rejection itself is unsafe when y can wrap."""
        return (self.drawable() and self.wraps()
                and (self.vertical_wrap() or abs(self.y) < 114 + self.height * abs(self.sy) / 2))

    def candidate(self):
        return self.overflow() or (self.drawable() and abs(self.x) >= BORDER - 2
                                   and self.reach() >= -2
                                   and abs(self.y) <= 114 + self.height * abs(self.sy) / 2)


def visits(lines):
    """Keep distinct visits, including two shots that use the same camera."""
    roots = []
    prev = None
    for line in lines:
        r = line.split(b",")
        check(len(r) == 9, "camera trace columns")
        f, group, j, t = map(int, r[:4])
        check(not prev or f > prev[0], "non-increasing camera trace")
        if not prev or prev[1:3] != (group, j) or t < prev[3] or f != prev[0] + 1:
            roots.append([])
        prev = f, group, j, t
        roots[-1].append(prev)
    yield from roots


def holds(lines, least=8):
    for run in visits(lines):
        for clock, fields in groupby(run, key=lambda r: r[3]):
            sequence = [r[0] for r in fields]
            first, last = sequence[0] == run[0][0], sequence[-1] == run[-1][0]
            if first or last or len(sequence) >= least:
                edge = "both" if first and last else "start" if first else "end" if last else "hold"
                yield run[0][1], run[0][2], edge, clock, sequence


def evidence(group, camera, edge, clock, length, items):
    best = max(items, key=lambda a: a.reach())
    active = sorted({item.field for item in items})
    picks = {active[0], active[min(3, len(active) - 1)], active[len(active) // 2], active[-1], best.field}
    return (group, camera, edge, clock, length, best.offset, best.role, best.member,
            best.width, best.sx, best.x, best.y, round(best.reach(), 3), len(active)), sorted(picks)


def stationary(roots, by_field, least):
    """Don't join across a camera cut, a gap in submissions or a change of side.
    Require two different clocks so a pause on one clock stays in holds()."""
    for run in visits(roots):
        times = {f: t for f, _, _, t in run}
        tracks = {}
        for f in times:
            for item in by_field.get(f, ()):
                k = item.offset, item.role, item.member, item.kind
                parts = tracks.setdefault(k, [])
                if not parts or f > parts[-1][-1].field + 1 or abs(item.x - parts[-1][0].x) > 1:
                    parts.append([])
                parts[-1].append(item)
        for parts in tracks.values():
            for items in parts:
                start, end = items[0].field, items[-1].field
                if end - start + 1 >= least and times[start] != times[end]:
                    yield evidence(run[0][1], run[0][2], "stationary", times[start], end - start + 1, items)


def survey(roots, trace, least, still=0):
    if still:
        roots = list(roots)
    by_field = {}
    for item in trace:
        if item.candidate():
            by_field.setdefault(item.field, []).append(item)
    for group, camera, edge, clock, fields in holds(roots, least):
        marks = {}
        for f in fields:
            for item in by_field.get(f, ()):
                key = item.offset, item.role, item.member
                marks.setdefault(key, []).append(item)
        for items in marks.values():
            yield evidence(group, camera, edge, clock, len(fields), items)
    if still:
        yield from stationary(roots, by_field, still)


def difference(a, b, x, field=None):
    diff = np.max(np.abs(a[:, :, :3].astype(np.int16) - b[:, :, :3]), axis=2)
    if field is not None:
        # Display::push copies the current field verbatim and reconstructs
        # the other lines from up to three preceding fields. PARITY is 0.
        diff[1 - (field & 1)::2] = 0
    # Do not count the dialogue panel as a battle margin.
    if x is None:
        margin = np.concatenate((diff[:368, :80], diff[:368, 560:]), axis=1)
    else:
        margin = diff[:368, :80] if x < 0 else diff[:368, 560:]
    return int(np.count_nonzero(margin)), int(margin.max()), diff


def comparisons(cmd, env, tmp, files, offset, requests, submitted=False, paired=False):
    """Re-use a tag's rendered fields across several poses."""
    if submitted:
        check(env.get("PARITY") == "0", "native line scoring requires PARITY=0")
    fields = sorted({field for _, marks, _ in requests for field in marks})
    check(0 < len(fields) <= 60, "unbounded shadow comparison")

    def render(extra):
        stats, route, roots, pixels = probe(cmd, env | extra, tmp, fields)
        check((route, roots) == files, "request sequence or camera changed")
        count = len(fields) * (2 if paired else 1)
        return stats, np.frombuffer(pixels, np.uint8).reshape((count, 448, 640, 4))

    if paired:
        _, pair = render({"GROUND_SKIP": str(offset), "GROUND_PAIR": "1"})
        a, b = pair[::2], pair[1::2]
    else:
        stats, a = render({})
        other, b = render({"GROUND_SKIP": str(offset)})
        check(stats == other, "shadow removal changed simulation")
    index = {field: i for i, field in enumerate(fields)}
    for x, marks, target in requests:
        positions = [index[t] for t in marks]
        yield sheet(offset, x, marks, target, a[positions], b[positions], submitted)


def compare(cmd, env, tmp, files, offset, x, fields, target):
    return next(comparisons(cmd, env, tmp, files, offset, [(x, fields, target)]))


def sheet(offset, x, fields, target, a, b, submitted=False):
    page = Image.new("RGB", (960, 196 * len(fields)), "#101820")
    draw = ImageDraw.Draw(page)
    scores = []
    for i, field in enumerate(fields):
        count, peak, diff = difference(a[i], b[i], x, field if submitted else None)
        scores.append((count, peak, field))
        top = 196 * i
        prefix = "submitted lines, " if submitted else ""
        draw.text((4, top), f"{prefix}field {field}   tag {offset}   pixels {count}   peak {peak}", fill="white")
        for k, image in enumerate((Image.fromarray(a[i, :, :, :3]), Image.fromarray(b[i, :, :, :3]),
                                   Image.fromarray(np.minimum(255, diff * 3).astype(np.uint8)).convert("RGB"))):
            page.paste(image.resize((320, 180), Image.Resampling.LANCZOS), (320 * k, top + 16))
    count, peak, field = max(scores)
    if count:
        page.save(target, quality=95, subsampling=0)
    return len(fields), field, count, peak, target.name if count else ""


def process(a, writer, path, guard):
    src = path.parent
    row = json.loads(path.read_bytes())
    cfg, n = row["inputs"], row["n"]
    if a.only and n not in a.only:
        return 0, 0
    check(row["edition"] == EDITION and row["end"] == 1 and cfg.get("ground")
          and cfg["format"] == 23 and intact(src, row), f"need an intact 16:9 --ground run at {src}")
    root = gzip.decompress((src / "roots.csv.gz").read_bytes())
    data = gzip.decompress((src / "ground.csv.gz").read_bytes()).splitlines()
    check(len(data) == row["ground"], "truncated ground trace")
    name = str(src.relative_to(a.source))
    if guard:
        check(all(cfg[k] == v for k, v in guard.expected.items()) and cfg["bootstrap"] in guard.boots, src)
        weapon = guard.members[n]
        check(row["weapon"] == weapon[-1] == digest((a.media / f"{weapon[0]}-{weapon[3]}.dat").read_bytes()), src)
        check(cfg["context"] == digest((src / "call.ctx").read_bytes()), src)
        cmd = [a.sim, guard.boots[cfg["bootstrap"]], "30000", "23", "a", src / "call.ctx", str(n)]
        files = gzip.decompress((src / "routes.csv.gz").read_bytes()), root
    # Keep both edges if any requested field on this track could wrap.
    wrapped = set()

    def records():
        for line in data:
            item = Ground.parse(line)
            if item.wraps():
                wrapped.add((item.field, item.offset))
            yield item

    trace = records()
    if a.outside:
        trace = filter(Ground.outside, trace)
    hits = list(survey(root.splitlines(), trace, a.held, a.stationary))
    results = [(0, "", "", "", "")] * len(hits)
    if guard:
        groups = {}
        for i, (hit, fields) in enumerate(hits):
            target = a.out / f"{n}-{digest(name.encode())[:12]}-{i}.jpg"
            side = None if any((f, hit[5]) in wrapped for f in fields) else hit[10]
            groups.setdefault(hit[5], []).append((i, (side, fields, target)))
        for offset, items in groups.items():
            # Each hit has at most five distinct fields. Bound the two raw
            # frame buffers independently of the number of stops on a track.
            for start in range(0, len(items), 12):
                ids, requests = zip(*items[start:start + 12])
                with TemporaryDirectory(dir=a.out) as folder:
                    tmp = Path(folder)
                    env = environment(cfg, a.media, tmp)
                    env["VOICE_LAG"] = str(cfg["delay"])
                    batch = comparisons(cmd, env, tmp, files, offset, requests, a.submitted, a.paired)
                    for i, result in zip(ids, batch, strict=True):
                        results[i] = result
    for (hit, _), result in zip(hits, results, strict=True):
        writer.writerow([name, n, *hit, *result])
    return 1, len(hits)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "out", "sim", "media", "bootstrap"):
        p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=key in ("source", "out"),
                       nargs="+" if key == "bootstrap" else None)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--held", type=int, default=8, help="also inspect inner clocks held this many fields")
    p.add_argument("--stationary", type=int, default=0, metavar="N",
                   help="also inspect shadows waiting through N fields across clocks (0 disables)")
    p.add_argument("--outside", action="store_true",
                   help="prioritize shadows whose whole width has cleared the 4:3 frame")
    p.add_argument("--submitted", action="store_true",
                   help="score only current-field scanlines, excluding reconstructed history")
    p.add_argument("--paired", action="store_true",
                   help="render with and without the shadow from the same simulation")
    a = p.parse_args()
    if a.paired and not a.sim:
        p.error("--paired requires a render comparison")
    if a.submitted and not a.sim:
        p.error("--submitted requires a render comparison")
    if a.stationary < 0:
        p.error("use a nonnegative stationary duration")
    if a.held < 1 or a.source.is_relative_to(a.out) or a.out.is_relative_to(a.source):
        p.error("use a positive hold duration and a separate output directory")
    if any((a.sim, a.media, a.bootstrap)) and not all((a.sim, a.media, a.bootstrap)):
        p.error("render comparisons require --sim, --media and --bootstrap together")
    guard = Guard(a) if a.sim else None
    a.out.mkdir(exist_ok=True, parents=True)
    runs = count = 0
    with TemporaryDirectory(dir=a.out) as work:
        dest = Path(work) / "ground.csv"
        with dest.open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(COLUMNS)
            for path in sorted(a.source.rglob("receipt.json")):
                matched, hits = process(a, writer, path, guard)
                runs += matched
                count += hits
        check(runs, "no matching receipts")
        dest.replace(a.out / dest.name)
    print(runs, "runs,", count, "candidates,", "sampled pixel differences" if guard else "geometry only")


if __name__ == "__main__":
    main()
