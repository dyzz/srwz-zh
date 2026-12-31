"""Stage background timing sensitivity for the two mainline editions.

Produce an optional second offline run with one extra 60 Hz field per
background request. Keep the ordinary simulation, its signed inputs,
and both sets of answers. The supplement depends only on the route and
file type. It never reads emulator pictures, clocks or weapon numbers.

The stage script can spend one instead of two fields at a camera cut.
This changes the visible shadow even when every script clock was visited.
Absolute field origin, a repeated dispatch and a missing dispatch are
different observations. Never fill a missing field by copying a neighbour.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from baked_compare import align, hold_deltas


def timing_header(source):
    """Change only the stage background case in a temporary translation unit."""
    rule = "count = stage ? 11 : back ? 12 : 13;"
    if source.count(rule) != 1:
        raise ValueError("unrecognised background delay model")
    i, j = source.index("case 20:"), source.index(rule)
    if i >= j or source[i:j].strip() != "case 20:":
        raise ValueError("background request ID changed")
    return source.replace(rule, "count = stage ? 12 : back ? 12 : 13;")


def timing_probe(cache, output):
    """Build the extra stage driver in an empty caller-owned scratch directory."""
    src, dest = Path(cache).resolve(), Path(output).resolve()
    if src == dest or not dest.is_dir() or any(dest.iterdir()):
        raise ValueError("need an empty, separate directory")
    info = json.loads((src / "offline-build.json").read_bytes())
    if not info["baked"] or info["edition"] not in ("original", "best"):
        raise ValueError("need a mainline stage build")
    for filename in ("sim", "decomp.wasm", "wide.inc"):
        if hashlib.sha256((src / filename).read_bytes()).hexdigest() != info["local_sha256"][filename]:
            raise ValueError("offline build mismatch: " + filename)
    bridge = src / "bridge"
    main = (bridge / "sim.cpp").read_text()
    if main.count('#include "baked_waits.hpp"') != 1:
        raise ValueError("missing timing include")
    (dest / "baked_waits.hpp").write_text(timing_header((bridge / "baked_waits.hpp").read_text()))
    (dest / "sim.cpp").write_text(main)
    exe = dest / "sim-stage"
    prefix = Path(os.environ.get("PREFIX", "/opt/homebrew"))
    subprocess.run([
        "clang++", "-std=c++20", "-DSRWZ_BAKED", "-DSRWZ_MAINLINE=1", "-O3",
        "-Werror=format", "-ffp-contract=off", "-frounding-math", "-fno-strict-aliasing",
        "-I" + str(prefix / "include"), "-I" + str(src), "-I" + str(bridge),
        "-L" + str(prefix / "lib"), "sim.cpp", str(src / "wasm.o"),
        "-lwasm-rt-impl", "-lcrypto", "-o", str(exe),
    ], check=True, cwd=dest)
    return exe


def compare_durations(standard, supplement):
    """Compare full ordered calls. Keep camera transitions with a changed hold."""
    counts, links = align(standard, supplement)
    out = dict(counts, changes=[], comparable=False)
    if not counts["same_runs"]:
        return out
    changes = hold_deltas(standard, supplement)
    out["changes"] = changes
    out["comparable"] = all(d["continuous"] for d in changes)
    if len(set(links.values())) != len(links):
        raise ValueError("reused dispatch")
    return out


def field_extent(primary, alternate):
    """Merge measured per-clock lists without inferring that they occurred together.

    Each input is a sequence of (field, group, camera, clock, stencil).
    The caller supplies the stencil obtained by suppressing a single draw
    per run. A nonempty stencil denotes any RGB difference. A clock present
    in only one run is an incomplete observation, even if its image is empty.
    """
    def build(seq):
        previous = -1
        hits = {}
        for field, group, camera, clock, stencil in seq:
            if field <= previous or min(group, camera, clock) < 0:
                raise ValueError("unordered fields or negative clock")
            if not isinstance(stencil, (tuple, list)):
                raise ValueError("missing stencil")
            previous = field
            hits.setdefault((group, camera, clock), []).append((field, bool(stencil)))
        if not hits:
            raise ValueError("empty phase")
        return hits

    a, b = build(primary), build(alternate)
    out = []
    for key in sorted(a.keys() | b.keys()):
        p, q = a.get(key, []), b.get(key, [])
        m, n = sum(int(flag) for _, flag in p), sum(int(flag) for _, flag in q)
        out.append(dict(group=key[0], camera=key[1], clock=key[2],
                        samples=(len(p), len(q)), hits=(m, n), observed=bool(m or n),
                        incomplete=not p or not q, sensitive=len(p) != len(q) or m != n))
    return out
