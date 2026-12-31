"""Test mainline party entrances with short variations in stage read timing.

Always keep the baseline. Every timing option is a separate complete attack.
An observed run is used for comparison only, never to set a wait in the probe.
Compile the two optional read adjustments in a private directory. The main
binary, its bridge and the ordinary review cache remain unchanged.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from baked_compare import align, fields, hold_deltas, read_events, route_fields
from baked_guard import Guard, environment, probe
from baked_mainline import replace_once
from baked_mounts import reference
from baked_partial_entrance import investigate, natural_rear, rerun
from baked_review import EDITION, change, check, digest

# Sound bank, subsequent background reads and voice length (60 Hz fields).
# Mainline adapter numbers: TRB=20, TBG=19, TWP=18. DiscTiming sees SP IDs.
PROFILES = ((0, 0, 0), (0, 0, -1), (-1, 0, -1), (0, -1, -1), (-1, -1, -1))


def adjusted_header(source):
    """Change just the stage timing estimates. Refuse an unfamiliar simulator."""
    source = replace_once(source, "wait_bank = bank_polls(at, name);",
                          'wait_bank = bank_polls(at, name) - int(getenv("TEST_SHORT_BANK") != nullptr);')
    # In request(), back is set after computing the first background delay.
    return replace_once(source, "count = stage ? 11 : back ? 12 : 13;",
                        'count = stage ? 11 - int(back && getenv("TEST_SHORT_BG")) : back ? 12 : 13;')


def build_probe(original, dest, edition):
    """Re-use the same translated program, instrument only its native timing adapter."""
    src = original.parent
    manifest = json.loads((src / "offline-build.json").read_bytes())
    check(edition in ("original", "best") and manifest.get("edition") == edition
          and manifest["baked"] and dest.resolve() != src.resolve(), "need a separate mainline probe")
    for name in ("sim", "decomp.wasm", "wide.inc"):
        check(manifest["local_sha256"][name] == digest((src / name).read_bytes()), name)
    check(original.name == "sim", "use the original simulator")
    bridge = src / "bridge"
    host = (bridge / "sim.cpp").read_text()
    check("disc_timing.request(id + 1, start, size);" in host, "expected the mainline archive adapter")
    (dest / "sim.cpp").write_text(host)
    (dest / "baked_waits.hpp").write_text(adjusted_header((bridge / "baked_waits.hpp").read_text()))
    prefix = Path(os.getenv("PREFIX", "/opt/homebrew"))
    output = dest / "trial"
    subprocess.run(["clang++", "-std=c++20", "-DSRWZ_BAKED", "-DSRWZ_MAINLINE=1", "-O3",
                    "-ffp-contract=off", "-frounding-math", "-fno-strict-aliasing",
                    "-I" + str(prefix / "include"), "-I" + str(src), "-I" + str(bridge),
                    "-L" + str(prefix / "lib"), str(dest / "sim.cpp"), str(src / "wasm.o"),
                    "-lwasm-rt-impl", "-lcrypto", "-o", str(output)], cwd=dest, check=True)
    return output


def timing_environment(base, profile):
    check(profile in PROFILES, "unknown stage timing")
    check(not {"TEST_SHORT_BANK", "TEST_SHORT_BG", "BAKED_NEAR_LAG"}.intersection(base),
          "stage timing must start from a clean prediction")
    bank, bg, voice = profile
    result = dict(base, VOICE_LAG=str(int(base["VOICE_LAG"]) + voice))
    if bank:
        result["TEST_SHORT_BANK"] = "1"
    if bg:
        result["TEST_SHORT_BG"] = "1"
    return result


def observed_fields(folder, row, ctx):
    capture = json.loads((folder / "receipt.json").read_bytes())
    check(capture["edition"] == row["edition"] and capture["n"] == row["n"]
          and capture["sha256"] == row["weapon"] and capture["size"] == row["size"]
          and capture["address"] and capture["wide"] in (0, 1)
          and (folder / "start.ctx").read_bytes() == ctx, "different stage input")
    calls = read_events(folder, "cursors.json")
    check(calls and len(calls) == capture["calls"] and capture["first"][0] == calls[0]
          and capture["last"][-1] == calls[-1] and capture["turns"]
          and (capture["world_end"] or capture["turns"][-1][0] > calls[0][0]),
          "incomplete stage playback")
    return fields(calls)


def comparison(predicted, actual):
    counts, pairs = align(predicted, actual)
    exact = counts["same_runs"] and len(predicted) == len(pairs) == len(actual)
    tails = hold_deltas(predicted, actual) if counts["same_runs"] else None
    return dict(**counts, complete=exact, hold_deltas=tails)


def run(args, probe_path, folder):
    guard = Guard(args)
    row = json.loads(args.receipt.read_bytes())
    check(row["edition"] in ("original", "best"), "mainline only")
    cmd, files, _ = reference(args, guard, args.receipt.parent, row)
    cfg = row["inputs"]
    ctx = bytearray(cmd[5].read_bytes())
    if args.rear_from:
        donor = json.loads(args.rear_from.read_bytes())
        other, _, _ = reference(args, guard, args.rear_from.parent, donor)
        check(cfg.get("target_team") == donor["n"] and not donor["inputs"].get("target_team"),
              "wrong donor")
        ctx, _ = natural_rear(ctx, other[5].read_bytes(), cfg["rear_unit"])
    if args.terrain is not None:
        change(ctx, scene=args.terrain)
    cmd[5] = folder / "baseline.ctx"
    cmd[5].write_bytes(ctx)
    env = environment(cfg, args.media, folder)
    env["VOICE_LAG"] = str(cfg["delay"])
    base = probe(cmd, env, folder)
    check(base[0]["end"] == 1 and base[0]["size"] == row["size"], "incomplete primary simulation")
    if digest(ctx) == cfg["context"]:
        check(base[1:3] == files, "primary playback changed")
    cmd[0] = probe_path
    check(probe(cmd, env, folder) == base, "instrumented probe changed the ordinary result")
    samples = {str(p): observed_fields(p, row, ctx) for p in args.observed}
    trials = []
    for profile in PROFILES:
        variant = timing_environment(env, profile)
        driver, trace, stats, points, proof = rerun(cmd, variant, folder, ctx, row["size"])
        if profile == PROFILES[0]:
            check(trace == base[1:3], "ordinary trace mismatch")
        holds = investigate(driver, variant, folder, trace, stats, points)
        route = route_fields(trace[0], row["n"], stats["calls"])
        comparisons = {name: comparison(route, events) for name, events in samples.items()}
        trials.append(dict(waits=profile, holds=holds, comparisons=comparisons, **proof))
    return dict(n=row["n"], edition=row["edition"], weapon=row["weapon"], context=digest(ctx),
                receipt=digest(args.receipt.read_bytes()), original=guard.expected["sim"],
                instrumented=digest(probe_path.read_bytes()), baseline=trials[0], variants=trials[1:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sim", "media", "receipt", "bootstrap"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--observed", type=Path, action="append", default=[],
                        help="completed ARMSX2 stage folder with exactly the same starting context")
    parser.add_argument("--rear-from", type=Path, help="restore the ordinary third defender")
    parser.add_argument("--terrain", type=int, choices=range(4))
    args = parser.parse_args()
    args.sim = args.sim.resolve()
    args.media = args.media.resolve()
    args.receipt = args.receipt.resolve()
    args.bootstrap = [args.bootstrap.resolve()]
    if args.rear_from:
        args.rear_from = args.rear_from.resolve()
    with TemporaryDirectory() as scratch:
        folder = Path(scratch)
        program = build_probe(args.sim, folder, EDITION)
        print(json.dumps(run(args, program, folder)))


if __name__ == "__main__":
    main()
