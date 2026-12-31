"""Explain changes reaching the original aperture on a widened frame.

Run each side of a correction both normally and with just its submitted
shadow suppressed. Keep all simulation events. If the two images without
it differ, movement of this shadow cannot explain the whole change.
"""
from collections import Counter

import numpy as np

from baked_confinement import check_routes, region
from baked_guard import probe
from baked_mounts import verify
from baked_projection import spans
from baked_review import check


def explain(before, after, side, record):
    """Compare both real draws and their shadow-free counterparts."""
    full = region(before[0], after[0], side)
    check(all(record[k] == v for k, v in full.items()), "could not reproduce edge difference")
    residual = region(before[1], after[1], side)

    def footprint(pair):
        return np.any(pair[0, :, :, :3] != pair[1, :, :, :3], axis=2)

    earlier, later = footprint(before), footprint(after)
    interior = np.s_[:, 80:560]
    return dict(field=record["field"], clock=record["clock"], pixels=full["pixels"],
                residual=residual["pixels"], outside=residual["outside"], bounds=residual["bounds"],
                prior=int(earlier.sum()), post=int(later.sum()), added=int((later & ~earlier).sum()),
                added_middle=int((later & ~earlier)[interior].sum()),
                cleared_middle=int((earlier & ~later)[interior].sum()))


def attribute(cmd, env, folder, files, row, candidate, size, tags, changes, side, *, partners=None):
    check(isinstance(tags, (list, tuple)) and len(tags) == 2 and all(t >= 0 for t in tags),
          "need the original and revised shadow offsets")
    check(changes and all(r["format"] == 23 for r in changes), "changed 4:3 pixels or no evidence")
    fields = [r["field"] for r in changes]
    check(fields == sorted(set(fields)), "ambiguous changed fields")
    # Joint departures are a different claim. Only use them after an
    # independent shadow-only comparison and with a known member slot.
    options = [dict(env, GROUND_PAIR="1", GROUND_SKIP=str(tag)) for tag in tags]
    if partners is not None:
        check(len(partners) == 2 and partners[0][1] == partners[1][1], "different partner slots")
        for opts, (tag, slot) in zip(options, partners, strict=True):
            check(0 <= tag < 0x2000000 and 0 <= slot < 8 and str(tag) != opts["GROUND_SKIP"],
                  "invalid joint departure")
            opts["GROUND_PARTNER"] = f"{tag},{slot}"
    counts, detail = Counter(), []
    for start in range(0, len(changes), 24):
        marks = fields[start:start+24]
        old = probe(cmd, options[0], folder, marks)
        verify(files, row, old)
        trial = probe(cmd, dict(options[1], MEDIA=str(candidate)), folder, marks)
        check_routes(old[1], trial[1])
        check(trial[0] == dict(old[0], size=size) and spans(trial[2]) == spans(files[1]),
              "changed trial execution during shadow isolation")
        views = [np.frombuffer(r[3], np.uint8).reshape(len(marks), 2, 448, 640, 4) for r in (old, trial)]
        for before, after, item in zip(*views, changes[start:start+24], strict=True):
            report = explain(before, after, side, item)
            counts.update(fields=1, pixels=report["pixels"], residual=report["residual"],
                          outside=report["outside"], added_middle=report["added_middle"],
                          cleared_middle=report["cleared_middle"])
            detail.append(report)
    if partners is not None:
        return dict(counts=counts, detail=detail, partners=partners, joint_only=not counts["residual"])
    return dict(counts=counts, detail=detail, shadow_only=not counts["residual"])
