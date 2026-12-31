"""Match baked weapon dispatches to a saved ARMSX2 run without matching on pixels.

Group a field's calls by (script offset, local clock), including repeated
children. A longer hold cannot create a second match for a shorter one.
With --scenes also require the outer camera and the first TCI clock,
including fields in which only the TRI camera is active. A match says
nothing about the blend, texture or exact duration.
"""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import groupby
from math import isfinite
from pathlib import Path


def fields(events):
    """Keep multiplicities. Callback order within a field may differ from draw order."""
    by_time = defaultdict(list)
    previous = -1
    for t, address, clock in events:
        if not all(type(v) is int and v >= 0 for v in (t, address, clock)) or t < previous:
            raise ValueError("invalid or unordered weapon call")
        previous = t
        by_time[t].append((address, clock))
    if not by_time:
        raise ValueError("no weapon calls")
    return {t: tuple(sorted(calls)) for t, calls in by_time.items()}


def camera_phase(records, window, *, origin, history=3):
    """Identify comparable SW display windows without inspecting the screenshots.

    Pass the raw camera rows (relative field, parameters...) and the
    uninterrupted relative field numbers being compared. The origin is
    the field where the counter was reset, in a common runner timeline.
    A one-field wait before pressing the battle button reverses parity
    even when the relative field numbers and all camera values agree.
    """
    clock = tuple(window)
    if (not clock or any(type(t) is not int or t < 0 for t in clock)
            or any(y != x + 1 for x, y in zip(clock, clock[1:]))
            or type(history) is not int or not 0 <= history <= clock[0]
            or type(origin) is not int or origin < 0):
        raise ValueError("invalid camera window or video origin")
    start = clock[0] - history
    frames = []
    width = None
    for row in records:
        if not row or type(row[0]) is not int:
            raise ValueError("missing camera time")
        if not start <= row[0] <= clock[-1]:
            continue
        if row[0] != start + len(frames):
            raise ValueError("missing, repeated or unordered camera field")
        if width is None:
            width = len(row)
        if (width < 2 or len(row) != width
                or any(type(v) not in (float, int) or not isfinite(v) for v in row[1:])):
            raise ValueError("malformed camera values")
        frames.append(tuple(row[1:]))
    if len(frames) != len(clock) + history:
        raise ValueError("incomplete camera window")
    return (clock[0] + origin) & 1, tuple(frames)


def display_support(calls, intervals, *, adaptive=True):
    """Index possible display fields by dispatch, never by screenshot similarity.

    calls are (field, bank, sequence, clock) from decoded cursor addresses.
    intervals contains (bank, sequence, first, last), inclusive. On a native
    SW capture the first display is one field after dispatch. In adaptive
    mode Display::push also consults three previous fields for reconstructed
    lines. Return (interval index, dispatch field, clock, age)
    for each possible contribution. Nonzero ages can affect only the
    reconstructed lines. The caller must check the row parity, side and actual raw replay.
    """
    by_shot = defaultdict(list)
    for i, (bank, seq, first, last) in enumerate(intervals):
        if (not all(type(v) is int and v >= 0 for v in (bank, seq, first, last))
                or last < first):
            raise ValueError("empty or invalid clock interval")
        by_shot[bank, seq].append((i, first, last))
    out = defaultdict(list)
    previous = -1
    for field, bank, seq, clock in calls:
        if (not all(type(v) is int and v >= 0 for v in (field, bank, seq, clock))
                or field < previous):
            raise ValueError("invalid or unordered dispatch")
        previous = field
        for i, first, last in by_shot[bank, seq]:
            if first <= clock <= last:
                for age in range(4 if adaptive else 1):
                    out[field + 1 + age].append((i, field, clock, age))
    return dict(out)


def runs(timeline):
    return [(key, [t for t, _ in rows])
            for key, rows in groupby(sorted(timeline.items()), key=lambda row: row[1])]


def hold_deltas(predicted, observed):
    """Locate unequal durations when *all* distinct dispatches match in order.

    Pending fields are the tails left over by align. Keep the original
    field numbers. An interval with a gap in its timeline cannot be
    interpreted as one continuous on-screen hold.
    """
    a, b = runs(predicted), runs(observed)
    if not a or [x[0] for x in a] != [x[0] for x in b]:
        raise ValueError("cannot isolate timing differences across different dispatches")
    result = []
    for i, ((key, left), (_, right)) in enumerate(zip(a, b)):
        if len(left) == len(right):
            continue
        shared = min(len(left), len(right))
        result.append(dict(index=i, dispatch=key,
                           offline=left, observed=right,
                           offline_only=left[shared:], observed_only=right[shared:],
                           continuous=all(values[-1] - values[0] + 1 == len(values)
                                          for values in (left, right))))
    return result


def align(predicted, observed):
    """Return counts and a one-to-one map from observed to predicted field numbers.

    Absolute origins need not agree. Drop excess held fields from a match, but
    keep them in the denominators. When a dispatch differs, only matching
    runs count. In particular, a matching outer camera alone is insufficient.
    """
    a, b = runs(predicted), runs(observed)
    if not a or not b:
        raise ValueError("empty timeline")
    x, y = [k for k, _ in a], [k for k, _ in b]
    matches = [(0, 0, len(a))] if x == y else SequenceMatcher(
        None, x, y, autojunk=False).get_matching_blocks()
    pairs = {}
    shared = 0
    for i, j, size in matches:
        shared += size
        for di in range(size):
            pairs.update(zip(b[j + di][1], a[i + di][1]))
    return dict(same_runs=x == y, offline_runs=len(a), observed_runs=len(b), matched_runs=shared,
                offline_fields=len(predicted), observed_fields=len(observed), paired=len(pairs)), pairs


def route_fields(data, n, count):
    """Check the weapon and number of calls before aligning an offline trace."""
    route = []
    for row in csv.reader(data.decode("ascii").splitlines()):
        if len(row) != 11 or int(row[1]) != n:
            raise ValueError("unexpected route row")
        route.append((int(row[0]), int(row[3]), int(row[4])))
    if len(route) != count:
        raise ValueError("truncated weapon trace")
    return fields(route)


def with_cameras(cameras, weapons):
    """Use the outer clock, the active cut and every weapon call as one key.

    A TRI member can go idle in the middle of a shot. Keep that field only
    when it has a real camera and there are no calls on either side. No
    offsets are extrapolated from adjoining weapon calls.
    """
    if not cameras or not weapons or not weapons.keys() <= cameras.keys():
        raise ValueError("no camera for weapon field")
    return {t: (camera, weapons.get(t, ())) for t, camera in cameras.items()}


def camera_fields(data, weapons):
    """First bank 2 and bank 7 at each simulated field (gallery.hpp)."""
    cameras = {}
    previous = -1
    for row in csv.reader(data.decode("ascii").splitlines()):
        if len(row) != 9:
            raise ValueError("unexpected camera row")
        t, group, scene, clock, cut, tick, *_ = map(int, row)
        if (t <= previous or not (0 <= group <= 255 and 0 <= scene <= 255 and 0 <= clock <= 65535)
                or ((cut, tick) != (-1, -1) and not (0 <= cut <= 255 and 0 <= tick <= 65535))):
            raise ValueError("invalid or unordered camera")
        cameras[t] = (group, scene, clock, cut, tick)
        previous = t
    return with_cameras(cameras, weapons)


def nested_fields(rows, weapons, base, size):
    """Read the corresponding SP trace. Validate the TWP address range
    against the independent cursors file before treating any field as idle.
    """
    if not all(type(v) is int and v > 0 for v in (base, size)):
        raise ValueError("invalid weapon bounds")
    cameras, cuts, active = {}, {}, []
    previous = -1
    for row in rows:
        if (not isinstance(row, (tuple, list)) or len(row) != 13
                or not all(type(v) is int for v in row)):
            raise ValueError("unexpected nested call")
        t, bank, _, group, _, scene, clock, _, _, _, address, _, _ = row
        if (t < previous or t < 0 or not (0 <= bank <= 255 and 0 <= group <= 255
                                         and 0 <= scene <= 255 and 0 <= clock <= 65535
                                         and 0 <= address < 2**32)):
            raise ValueError("invalid or unordered nested call")
        previous = t
        if bank == 2:
            cameras.setdefault(t, (group, scene, clock))
        elif bank == 7:
            cuts.setdefault(t, (scene, clock))
        if base <= address < base + size:
            active.append((t, address - base, clock))
    if not cuts.keys() <= cameras.keys():
        raise ValueError("no camera for cut field")
    if not active or fields(active) != weapons:
        raise ValueError("nested calls disagree with weapon trace")
    keys = {t: (*row, *cuts.get(t, (-1, -1))) for t, row in cameras.items()}
    return with_cameras(keys, weapons)


def scene_pairs(predicted, observed):
    """Report idle-camera matches separately from weapon dispatch matches."""
    counts, pairs = align(predicted, observed)
    counts.update(offline_idle=sum(not child for _, child in predicted.values()),
                  observed_idle=sum(not child for _, child in observed.values()),
                  paired_idle=sum(not observed[t][1] for t in pairs))
    return counts, pairs


# (all voice requests, short seeks only). Compare exactly one complete
# alternate playback to the capture. The ordinary prediction has no offsets.
GUARD_WAITS = ((1, 0), (-1, 0), (0, -3), (0, -1), (0, 1))


def checked_trace(folder, hashes, name):
    data = (folder / name).read_bytes()
    if sha256(data).hexdigest() != hashes.get(name):
        raise ValueError(f"offline trace changed: {name}")
    return gzip.decompress(data)


def read_events(folder, name):
    path = folder / name
    if path.is_file():
        return json.loads(path.read_bytes())
    return json.loads(gzip.decompress(path.with_suffix(".json.gz").read_bytes()))


def compare(offline, observed, *, scenes=False, guard=None, holds=False):
    """Read the probe's routes.csv.gz and the SP runner's saved cursors.json."""
    receipt = (offline / "receipt.json").read_bytes()
    probe = json.loads(receipt)
    capture = json.loads((observed / "receipt.json").read_bytes())
    n = probe["n"]
    if (capture["n"] != n or probe["end"] != 1 or capture["wide"] != 1 or not capture["address"]
            or capture["selected"]["twp"] != n or capture["sha256"] != probe["weapon"]):
        raise ValueError("different or incomplete wide weapon playback")
    if (probe["edition"] != "sp" or probe["mode"] != capture["mode"]
            or probe["owner"] != capture["selected"]["unit"]):
        raise ValueError("different edition, mode or actor")
    if not capture["turns"] or not (capture["world_end"] or capture["turns"][-1][0] > capture["first"][0][0]):
        raise ValueError("capture ended during playback")
    source, hashes, count = offline, probe["artifacts"], probe["calls"]
    variant = {}
    if guard is not None:
        # A separate sensitivity result always carries the lag of its
        # own playback. Never splice successful fields from two runs.
        delayed = json.loads((guard / "guard.json").read_bytes())
        key, stats = delayed["key"], delayed["stats"]
        delta = key["lag"] - probe["inputs"]["delay"], key.get("near_lag", 0)
        if (key["receipt"] != sha256(receipt).hexdigest() or delayed["n"] != n
                or delta not in GUARD_WAITS
                or stats["n"] != n or stats["end"] != 1):
            raise ValueError("wrong delayed playback")
        source, hashes, count = guard, delayed["files"], stats["calls"]
        variant.update(guard_lag=key["lag"], guard_near_lag=delta[1])
    route = route_fields(checked_trace(source, hashes, "routes.csv.gz"), n, count)
    calls = read_events(observed, "cursors.json")
    if len(calls) != capture["calls"]:
        raise ValueError("truncated weapon trace")
    actual = fields(calls)
    if scenes:
        route = camera_fields(checked_trace(source, hashes, "roots.csv.gz"), route)
        nested = read_events(observed, "nested.json")
        actual = nested_fields(nested, actual, capture["address"], capture["size"])
        counts, pairs = scene_pairs(route, actual)
    else:
        counts, pairs = align(route, actual)
    if holds:
        counts["hold_deltas"] = hold_deltas(route, actual) if counts["same_runs"] else None
    return dict(n=n, weapon=probe["weapon"], **variant, **counts), {t: pairs.get(t) for t in actual}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("offline", type=Path)
    parser.add_argument("observed", type=Path)
    parser.add_argument("--csv", type=Path, help="paired field numbers, blank if not matched")
    parser.add_argument("--scenes", action="store_true",
                        help="require outer and cut clocks, including fields without weapon calls")
    parser.add_argument("--guard", type=Path, help="compare a single separate baked_guard.py result")
    parser.add_argument("--holds", action="store_true",
                        help="list unpaired field tails when the dispatch sequence agrees")
    args = parser.parse_args()
    report, mapping = compare(args.offline, args.observed, scenes=args.scenes, guard=args.guard,
                              holds=args.holds)
    if args.csv:
        with args.csv.open("w", newline="") as f:
            rows = csv.writer(f)
            rows.writerow(("observed", "offline"))
            rows.writerows(mapping.items())
    print(json.dumps(report, sort_keys=True))
    if not report["same_runs"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
