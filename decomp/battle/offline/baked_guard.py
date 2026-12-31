"""Recheck an alternate wait model and draw new dispatch and camera runs.

The second trace is a sensitivity test. It must never replace the primary
prediction, its contact sheets or its independent ARMSX2 comparison.
Use a separate output directory for each --lag or --near-lag run. The
default adds one field to all voice waits. Short seeks can vary more.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from baked_review import probe_environment
from baked_compare import GUARD_WAITS, align, camera_fields, route_fields, runs
from baked_review import EDITION, KEYS, check, digest, intact

PAGE = 32
FRAME = 640 * 448 * 4


def added(primary, delayed):
    """Return unmatched runs in order. Matched runs always pair their first fields."""
    counts, pairs = align(primary, delayed)
    groups = [ts for _, ts in runs(delayed) if ts[0] not in pairs]
    check(len(groups) == counts["observed_runs"] - counts["matched_runs"], "run accounting")
    return counts["offline_runs"] - counts["matched_runs"], groups


def transitions(primary, delayed, before, after):
    """Do not lose a dispatch when a camera key aligns it differently.

    The same calls with a different outer clock or active TCI can give a
    different picture. Count these independently, including idle cameras,
    then draw each field once in its original position.
    """
    lost, weapons = added(primary, delayed)
    _, scenes = added(camera_fields(before, primary), camera_fields(after, delayed))
    covered = {t for group in weapons for t in group}
    other = [[t for t in group if t not in covered] for group in scenes]
    return lost, weapons, [group for group in other if group]


def drawing_order(weapons, cameras):
    marks = sorted(t for group in weapons + cameras for t in group)
    check(len(marks) == len(set(marks)), "duplicate field in guard")
    return marks


def environment(cfg, media, folder, lag=1, near_lag=0):
    check((lag, near_lag) in GUARD_WAITS, "unsupported wait model")
    env = probe_environment()
    env.update(MEDIA=str(media), VOICE_TABLE=str(media.parent / "voice.msh"),
               VOICE_LAG=str(cfg["delay"] + lag), PARITY="0", TRI_TRACE="1", BAKED_LOAD_DELAYS="1",
               ROUTES=str(folder / "routes"), BAKED_ROOTS=str(folder / "roots"))
    if near_lag:
        env["BAKED_NEAR_LAG"] = str(near_lag)
    seed = cfg["seed"]
    if seed is None:
        seed = cfg.get("menu", {}).get("state")
    if seed is not None:
        env["RNG"] = str(seed)
    return env


def probe(cmd, env, folder, marks=()):
    trace = folder / "routes"
    trace.unlink(missing_ok=True)
    roots = folder / "roots"
    roots.unlink(missing_ok=True)
    if marks:
        path = folder / "marks"
        path.write_text(" ".join(map(str, marks)))
        env = dict(env, MARKS=str(path), BAKED_STILLS="1")
    result = subprocess.run(cmd, cwd=folder, env=env, capture_output=True)
    check(not result.returncode, (result.returncode, result.stderr[-256:]))
    check(b"offline estimated loads v5" in result.stderr.splitlines(), "load timing")
    near = env.get("BAKED_NEAR_LAG")
    readings = [v for v in result.stderr.splitlines() if v.startswith(b"offline near lag ")]
    check(readings == ([f"offline near lag {near}".encode()] if near else []), "short seek timing")
    mounted = "MOUNTED_POSITIONS" in env
    check((b"offline mounted positions 1" in result.stderr.splitlines()) == mounted,
          "mounted position support or scene selection mismatch")
    check((b"offline submitted owners 1" in result.stderr.splitlines()) == ("MOUNT_OWNERS" in env),
          "submitted owner support or scene selection mismatch")
    check((b"offline whole owner 1" in result.stderr.splitlines()) == ("WHOLE_OWNER" in env),
          "whole-owner probe setting mismatch")
    check((b"offline shadow owners 1" in result.stderr.splitlines()) == ("SHADOW_OWNERS" in env),
          "shadow owner probe setting mismatch")
    check((b"offline shadow witnesses 1" in result.stderr.splitlines()) == ("SHADOW_WITNESSES" in env),
          "shadow witness setting mismatch")
    check((b"offline edge bodies 1" in result.stderr.splitlines()) == ("MOTION_BODIES" in env),
          "edge body probe setting mismatch")
    check((b"offline shadow neighbors 1" in result.stderr.splitlines()) == ("SHADOW_NEIGHBORS" in env),
          "shadow foreground setting mismatch")
    check((b"offline actor bounds 1" in result.stderr.splitlines()) == ("MOUNT_REQUESTS" in env),
          "actor bounds support mismatch")
    check((b"offline shadow releases 1" in result.stderr.splitlines()) == ("SHADOW_RELEASES" in env),
          "released shadow support mismatch")
    check((b"offline ground released 1" in result.stderr.splitlines()) == ("GROUND_RELEASED" in env),
          "released shadow isolation mismatch")
    if "GROUND_PARTNER" in env:
        marker = f"offline ground partner {env['GROUND_PARTNER']}".encode()
        check(marker in result.stderr.splitlines(), "paired actor support mismatch")
    if "GROUND_FROM" in env:
        marker = f"offline ground from {int(env['GROUND_FROM'])}".encode()
        check(marker in result.stderr.splitlines(), "ground start field support mismatch")
    paired = "GROUND_PAIR" in env
    check((b"offline paired ground 1" in result.stderr.splitlines()) == paired,
          "paired ground support or renderer setting mismatch")
    offset = FRAME * len(marks) * (2 if paired else 1)
    stats = dict(zip(KEYS, map(int, result.stdout[offset:].strip().split(b",")), strict=True))
    check(stats["n"] == int(cmd[-1]) and stats["end"] == 1 and stats["calls"]
          and stats["drew"] and stats["loads"], stats)
    return stats, trace.read_bytes(), roots.read_bytes(), result.stdout[:offset]


def sheet(dest, n, marks, pixels, label="+1"):
    check(len(pixels) == FRAME * len(marks), "truncated stills")
    page = Image.new("RGB", (320 * min(4, len(marks)), 198 * ((len(marks) + 3) // 4)))
    draw = ImageDraw.Draw(page)
    for k, t in enumerate(marks):
        x, y = 320 * (k % 4), 198 * (k // 4)
        image = Image.frombytes("RGB", (640, 448), pixels[k * FRAME:(k + 1) * FRAME], "raw", "RGBX")
        page.paste(image.resize((320, 180), Image.Resampling.LANCZOS), (x, y))
        draw.text((x + 4, y + 181), f"TWP {n}   {label}   field {t}")
    page.save(dest, quality=94, subsampling=0)


def hashes(folder, count):
    names = ["routes.csv.gz", "roots.csv.gz"] + [f"page-{i // PAGE}.jpg" for i in range(0, count, PAGE)]
    return {name: digest((folder / name).read_bytes()) for name in names}


def cached(folder, key):
    try:
        report = json.loads((folder / "guard.json").read_bytes())
        if (report["key"] == key and report["files"] == hashes(folder, report["fields"])
                and report["fields"] == len(drawing_order(report["added"], report["camera_only"]))):
            return report
    except (FileNotFoundError, KeyError, ValueError, TypeError):
        pass


class Guard:
    def __init__(self, args):
        self.args = args
        raw = (args.media / "manifest.json").read_bytes()
        manifest = json.loads(raw)
        self.expected = dict(sim=digest(args.sim.read_bytes()), media=digest(raw),
                             voices=digest((args.media.parent / "voice.msh").read_bytes()), load_delays=True)
        check(self.expected["voices"] == manifest["voice"], "voice table")
        self.members = {r[2]: r for r in manifest["members"] if r[1] == "TWP"}
        self.boots = {digest(p.read_bytes()): p for p in args.bootstrap}
        self.tool = digest(b"".join(Path(__file__).with_name(name).read_bytes()
                                    for name in ("baked_guard.py", "baked_compare.py", "baked_review.py")))

    def run(self, filename):
        a = self.args
        src = filename.parent
        raw = filename.read_bytes()
        row = json.loads(raw)
        cfg, n = row["inputs"], row["n"]
        check(row["edition"] == EDITION and row["end"] == 1 and row["drew"] and row["calls"], src)
        check(all(cfg[k] == v for k, v in self.expected.items()) and cfg["bootstrap"] in self.boots, src)
        weapon = self.members[n]
        check(row["weapon"] == weapon[-1] == digest((a.media / f"{weapon[0]}-{weapon[3]}.dat").read_bytes()), src)
        check(intact(src, row) and cfg["context"] == digest((src / "call.ctx").read_bytes()), src)
        name = str(src.relative_to(a.source))
        folder = a.out / name
        key = dict(receipt=digest(raw), tool=self.tool, lag=cfg["delay"] + a.lag, near_lag=a.near_lag)
        label = f"near {a.near_lag:+}" if a.near_lag else f"{a.lag:+}"
        if not (report := cached(folder, key)):
            primary = route_fields(gzip.decompress((src / "routes.csv.gz").read_bytes()), n, row["calls"])
            folder.mkdir(exist_ok=True, parents=True)
            cmd = [a.sim, self.boots[cfg["bootstrap"]], "30000", str(cfg["format"]), "a", src / "call.ctx", str(n)]
            with TemporaryDirectory(dir=folder) as directory:
                tmp = Path(directory)
                env = environment(cfg, a.media, tmp, a.lag, a.near_lag)
                stats, data, roots, _ = probe(cmd, env, tmp)
                lost, groups, cameras = transitions(
                    primary, route_fields(data, n, stats["calls"]),
                    gzip.decompress((src / "roots.csv.gz").read_bytes()), roots)
                marks = drawing_order(groups, cameras)
                for name_gz, log in (("routes.csv.gz", data), ("roots.csv.gz", roots)):
                    (tmp / name_gz).write_bytes(gzip.compress(log, compresslevel=1, mtime=0))
                for start in range(0, len(marks), PAGE):
                    subset = marks[start:start + PAGE]
                    replay, trace, repeated, pixels = probe(cmd, env, tmp, subset)
                    check(replay == stats and trace == data and repeated == roots,
                          f"{src} nondeterministic replay")
                    sheet(tmp / f"page-{start // PAGE}.jpg", n, subset, pixels, label)
                files = hashes(tmp, len(marks))
                report = dict(key=key, n=n, dropped=lost, added=groups, camera_only=cameras,
                              fields=len(marks), files=files, stats=stats)
                (tmp / "guard.json").write_text(json.dumps(report) + "\n")
                for path in (*files, "guard.json"):
                    (tmp / path).replace(folder / path)
        return name, n, report["dropped"], len(report["added"]), report["fields"], len(report["camera_only"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "out", "sim", "media", "bootstrap"):
        p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True,
                       nargs="+" if key == "bootstrap" else None)
    p.add_argument("--workers", type=int, default=1, choices=range(1, 9))
    how = p.add_mutually_exclusive_group()
    how.add_argument("--lag", type=int, choices=(-1, 1), help="adjust all voice waits (default +1)")
    how.add_argument("--near-lag", type=int, choices=(-3, -1, 1), default=0,
                     help="adjust short seeks only, leaving the other waits unchanged")
    a = p.parse_args()
    if a.lag is None:
        a.lag = 0 if a.near_lag else 1
    check(not (a.source.is_relative_to(a.out) or a.out.is_relative_to(a.source)), "separate source and output")
    paths = sorted(a.source.rglob("receipt.json"))
    check(paths, "no primary receipts")
    guard = Guard(a)
    rows = []
    a.out.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(a.workers) as pool:
        for i, row in enumerate(pool.map(guard.run, paths), 1):
            rows.append(row)
            if i % 100 == 0:
                print(i, "of", len(paths), flush=True)
    with (a.out / "new.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("path n dropped added fields camera_only".split())
        writer.writerows(rows)
    (a.out / "new.csv").replace(a.out / "summary.csv")
    print(len(rows), "shots,", sum(bool(r[4]) for r in rows), "with additional runs,",
          sum(r[3] for r in rows), "weapon runs,", sum(r[5] for r in rows), "camera-only runs,",
          sum(r[4] for r in rows), "drawn fields")


if __name__ == "__main__":
    main()
