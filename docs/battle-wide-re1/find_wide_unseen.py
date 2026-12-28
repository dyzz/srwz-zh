"""Which of the pieces added for 16:9 nobody ever sees, for a file with too many
nodes (bake_wide_library.py: "too many nodes"), alone or in a split turn
(check_split_turns.py).

    find_wide_unseen.py FILE [FILE ...] [--every] [--workers 8]

Offline, for SP, whose numbers the table has. For each sequence that plays in a
frame with too many, or with --every, for a split turn, each: the file is baked without some of its pieces and every frame that plays it is drawn again, at 16:9
and as paired and split turns draw it. Where no pixel changes they go, else half
of them is tried. The rows found replace those of the same sequences in
wide-unseen.csv, which wide_cases.py reads. Takes seconds for a short sequence,
minutes for a long one with many pieces.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import replace
from itertools import repeat
import multiprocessing
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import bake_wide_pieces
import scan_wide_units
from script_assets import DOC, EDITION, require
from wide_cases import CASES, LEAVE, Case, each, unseen as table
from wide_player import HALF169, archive, shot, tops
from wide_nodes import crowded
from wide_tracks import compiled, is_note, native

TABLE, COLUMNS = DOC / "wide-unseen.csv", ("file", "bank", "sequence", "tracks")
SAME = 8            # of 255
SIZES = HALF169, HALF169 / bake_wide_pieces.SMALL


def begin(folder, owners):
    global baker, added
    native(folder)
    scan_wide_units.start(owners, folder)
    for file, tracks in table().items():  # found anew, not on top of the old
        CASES[file] = replace(CASES[file], tracks={k: v for k, v in CASES[file].tracks.items() if k not in tracks})
    baker, added, write = bake_wide_pieces.Baker(folder), {}, bake_wide_pieces.write_sequence

    def noted(data, seq, more, own):
        count = {track: sum(not is_note(keys["s"]) for keys, _ in new) for track, new in more.items()}
        added[seq["bank"], seq["index"]] = {track: k for track, k in count.items() if k}
        return write(data, seq, more, own)
    bake_wide_pieces.write_sequence = noted


def pieces(n, every):
    """[(file, sequence, {track: pieces})]"""
    added.clear()
    new, _ = baker.bake("TWP", n)
    full = added if every else crowded(n, new)
    return [(n, key, dict(tracks)) for key, tracks in added.items() if tracks and key in full]


def pictures(n, key, case):
    """Of the frames that play the sequence."""
    with patch.dict(CASES, {("TWP", n): case}):
        new, _ = baker.bake("TWP", n)
    baker.start("TWP", n)
    baker.look()
    lib = baker.library(new, list(archive("TWP").resources(n, new)))
    plays = [(frame for _, frame, _ in baker.play(lib, top)) for top in tops(lib)] or \
        [(frame for _, frame in frames) for _, frames in baker.triples(lib)]
    for frames in plays:
        for frame in frames:
            if any((s["bank"], s["index"]) == key for *_, s in frame):
                for half in SIZES:
                    yield shot(baker.sc, frame, 1, half, 480, 112).clip(0, 255)


def unseen(job):
    """(file, sequence, its tracks whose pieces nobody sees)"""
    n, key, tracks = job
    case, gone = CASES.get(("TWP", n), Case()), []
    want = [p.astype("u1") for p in pictures(n, key, case)]

    def halve(some):
        less = replace(case, tracks=case.tracks | each(LEAVE, *key, *gone, *some))
        if all(np.abs(a - b).max() <= SAME for a, b in zip(want, pictures(n, key, less), strict=True)):
            gone.extend(some)
        elif len(some) > 1:
            halve(some[:len(some) // 2])
            halve(some[len(some) // 2:])
    halve([t for t in tracks if (*key, t) not in case.tracks])
    return n, key, sorted(gone)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", type=int, nargs="+")
    p.add_argument("--every", action="store_true")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    require(EDITION == "sp", "run it for SP")
    with TABLE.open() as f:
        rows = {tuple(int(r[k]) for k in COLUMNS[:3]): r["tracks"] for r in csv.DictReader(f)
                if int(r["file"]) not in args.files}
    with TemporaryDirectory() as folder:
        for name in ("wide_bake", "wide_keys"):
            compiled(folder, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin,
                                 (folder, scan_wide_units.attackers())) as pool:
            jobs = [job for found in pool.map(pieces, args.files, repeat(args.every)) for job in found]
            for (n, key, tracks), (*_, gone) in zip(jobs, pool.map(unseen, jobs)):
                print(f"TWP {n} {key}: {sum(tracks[t] for t in gone)} of {sum(tracks.values())} pieces unseen", flush=True)
                if gone:
                    rows[n, *key] = " ".join(map(str, sorted(gone)))
    with TABLE.open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows((*key, tracks) for key, tracks in sorted(rows.items()))


if __name__ == "__main__":
    main()
