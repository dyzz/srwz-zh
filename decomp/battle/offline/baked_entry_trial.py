"""Stage and verify proposed displacements on an isolated copy of the battle data.

Every test uses the unchanged call, voice timing and both aspect ratios.
No runtime hook, no edits to checked-in CSVs and no aggregate pixel tolerances.
"""
from collections import defaultdict
from dataclasses import asdict

from baked_confinement import check_routes
from baked_detached import capture
from baked_entry_plan import Window, bind, clearance, paired_samples, track_map
from baked_guard import probe
from baked_mounts import verify
from baked_partial_entrance import sample_pair
from baked_projection import spans
from baked_review import check, digest


def combine(records):
    """Fit each camera to the union of measured contexts, or defer on a conflict."""
    from wide_mount_holds import Hold

    groups = defaultdict(list)
    for record in records:
        for note in record["report"]:
            check("review" not in note, note.get("review"))
            groups[record["n"], note["camera"], note["actor"]].append((record, note))
    result = []
    for (n, camera, actor), cases in sorted(groups.items()):
        ref, start = cases[0]
        for record, note in cases:
            check(all(record[k] == ref[k] for k in ("edition", "source", "baked", "owner", "number")),
                  "mixed input data")
            check(all(note[k] == start[k] for k in ("role", "member", "shadow")), "different participants")
            check(all(note["window"][k] == start["window"][k] for k in
                      ("first", "last", "release", "side", "anchor", "episodes")), "different motion boundaries")
            check(note.get("prior") == start.get("prior") and note.get("hold") == start.get("hold"),
                  "incompatible existing holds")
        item = dict(edition=ref["edition"], n=n, camera=camera, actor=actor, source=ref["source"],
                    baked=ref["baked"], owner=ref["owner"], number=ref["number"],
                    role=start["role"], member=start["member"], shadow=start["shadow"],
                    cases=[r["key"] for r, _ in cases], window=start["window"])
        if "hold" in start:
            item.update(prior=start["prior"], hold=start["hold"])
            check(Hold(**item["hold"]).file == n, "wrong file for hold")
        else:
            depths = defaultdict(int)
            for _, note in cases:
                for t, width in note["depth"].items():
                    depths[int(t)] = max(depths[int(t)], width)
            item.update(depth=dict(depths), legs=clearance(Window(**item["window"]), depths))
        result.append(item)
    return result


def edits(plan):
    """Translate verified plans back to the source edition's reviewed tables."""
    from wide_mount_holds import Hold

    changes = []
    for item in plan:
        owner, n, j, actor = (item[k] for k in ("owner", "number", "camera", "actor"))
        check(owner in ("sp", "original", "best"), "unknown source edition")
        if "hold" in item:
            table = "unit-pushes.csv" if owner == "sp" else f"unit-pushes-{owner}.csv"
            def rows(spec):
                hold = Hold(**spec)
                return dict(hold=[owner, n, j, actor, hold.start, hold.first, hold.through,
                                  hold.end, hold.push],
                            legs=[["TWP", n, 2, j, actor, *leg] for leg in hold.legs()])
            changes.append(dict(table=table, index="wide-mount-holds.csv", retain_check_column=True,
                                replace=rows(item["prior"]), with_rows=rows(item["hold"])))
        else:
            new = {}
            key = [owner, n, j, actor]
            new["unit-pushes-moving.csv"] = [[*key, item["role"], item["member"], *leg]
                                             for leg in item["legs"]]
            if item["shadow"] is not None:
                new["shadow-pushes-moving.csv"] = [[*key, item["shadow"], *leg] for leg in item["legs"]]
            changes.append(dict(add=new))
    return changes


def apply(baker, plan):
    """Use a disposable Baker. Refuse stale prior holds and overlapping motions."""
    from wide_mount_holds import Hold
    for x in plan:
        key, seq = ("TWP", x["n"]), (2, x["camera"])
        actor, shadow = x["actor"], x["shadow"]
        body = baker.returning.setdefault(key, {}).setdefault(seq, [])
        ground = baker.motion.setdefault(key, {}).setdefault(seq, [])
        moves = baker.pushes.get(key, {}).get(seq, {})
        first, last = x["window"]["first"], x["window"]["release"]-1
        if "hold" in x:
            old, new = Hold(**x["prior"]), Hold(**x["hold"])
            check((old.file, old.sequence, old.actor) == (new.file, new.sequence, new.actor)
                  == (x["n"], x["camera"], actor), "different hold identity")
            check(moves.get(actor) == list(old.legs()), "existing hold changed")
            first = old.through
        def clear(intervals):
            return all(end < first or begin > last for begin, end in intervals)
        check(clear((leg[-4], leg[-3]) for leg in body if leg[0] == actor), "actor overlap")
        check(clear((leg[-4], leg[-3]) for leg in ground if leg[1] == shadow), "shadow overlap")
        if "hold" in x:
            moves[actor] = list(new.legs())
        else:
            for i in (actor, shadow):
                check(clear((a, b) for a, b, *_ in moves.get(i, ())), "prior displacement overlap")
            for low, high, a, b in x["legs"]:
                body.append((actor, x["role"], x["member"], low, high, a, b))
                if shadow is not None:
                    ground.append((actor, shadow, low, high, a, b))


def certify(note, measured, shadow):
    """Report *every* remaining pixel and require the next real entry to survive."""
    win = Window(**note["window"])
    old = note["samples"]
    check(len(measured) == len(old), "missing comparison")
    seen, residual, original, ghost = [], [], 0, []
    for prev, cur in zip(old, measured, strict=True):
        check((prev["field"], prev["clock"], prev["plain"]) == (cur.field, cur.clock, cur.plain),
              "different original aspect or scene timing")
        if cur.clock < win.first or cur.clock >= win.release:
            check(prev == asdict(cur), "movement leaked out of its interval")
        if win.first <= cur.clock <= win.last:
            original += bool(prev["wide"])
            if cur.wide:
                residual.append((cur.clock, cur.field, cur.wide))
        elif cur.clock == win.last+1:
            seen.append(bool(cur.wide and cur.plain))
    check(original == win.visible, "incomplete exposure baseline")
    check(any(seen), "genuine entrance obscured")
    for f, t, count, status in shadow:
        if count and (win.first <= t <= win.last or
                      win.last < t < win.release and status not in ("owner", "clear")):
            ghost.append((t, f, count, status))
    return dict(visible=original, remaining=residual, orphan=ghost, entry=win.last+1,
                kept=sum(seen), ground=len(shadow))


def trial(cmd, env, folder, files, row, note, arc, raw, candidate, media):
    """Bind revised offsets to authored participants. Check both shadow and body."""
    from baked_entry_plan import beats
    camera = note["camera"]
    tracks = track_map(arc, row["n"], raw, candidate, camera)
    by_index = {i: off for i, off, *_ in tracks}
    tag = by_index[note["actor"]]
    check(bind(tracks, tag, note["role"], note["member"]) == (note["actor"], note["shadow"]),
          "different ground binding")
    fields = {p["field"] for p in note["samples"]}
    opts = dict(env, MEDIA=str(media))
    run, marks, _ = capture(cmd, opts, folder, fast=False)
    check_routes(files[0], run[1])
    time = spans(run[2])
    check(time == spans(files[1]) and run[0]["end"] == 1 and run[0]["size"] == len(candidate),
          "changed trial camera or weapon")
    check(all(run[0][k] == row[k] for k in ("frames", "calls", "loads", "sequences", "times")),
          "trial timing mismatch")
    pair = sample_pair(cmd, opts, folder, run[1:3], run[0], fields)
    seeds = [x for x in pair[0].values() if x.tag == tag and x.slot == note["slot"]]
    check(len(seeds) == len(fields) and {p.field for p in seeds} == fields
          and len({p.identity() for p in seeds}) == 1, "ambiguous revised actor")
    event = dict(note, tag=tag, node=seeds[0].node, kind=seeds[0].kind, start=min(fields), end=max(fields))
    current = paired_samples(event, time, *pair, fields)
    ground = []
    if note["shadow"] is not None:
        for x in marks.values():
            if x.field in fields and x.tag == by_index[note["shadow"]]:
                check((x.role, x.member) == (note["role"], note["member"]), "different shadow role")
                ground.append((x.field, time[x.field][2], x.pixels.total, x.status()))
    result = certify(note, current, ground)
    return dict(result, routes=digest(run[1]), roots=digest(run[2]), tag=tag, clocks=len(beats(current)))


def pictures(cmd, env, folder, files, row, note, media, size):
    """Check every framebuffer in the measured interval and its guard bands."""
    import hashlib
    import numpy as np
    fields = [p["field"] for p in note["samples"]]
    clocks = spans(files[1])
    win = Window(**note["window"])
    allowed = [f for f in fields if win.first <= clocks[f][2] < win.release]
    check(allowed and fields[0] < allowed[0] and fields[-1] >= allowed[-1]+4, "missing guard bands")
    counts, diff, hashes = {}, [], {}
    for fmt in (0, 23):
        command = list(cmd)
        command[3] = str(fmt)
        old, new = hashlib.sha256(), hashlib.sha256()
        # A common 70-clock window spans 140 fields. A bounded 160-field
        # block saves two whole scene restarts per format and disc here.
        for offset in range(0, len(fields), 160):
            part = fields[offset:offset+160]
            a = probe(command, env, folder, part)
            b = probe(command, dict(env, MEDIA=str(media)), folder, part)
            check(a[1] == files[0] and spans(a[2]) == clocks and spans(b[2]) == clocks,
                  "different picture timing")
            check_routes(a[1], b[1])
            check(b[0]["size"] == size and b[0]["end"] == a[0]["end"] == 1, "different trial data")
            if fmt:
                verify(files, row, a)
            old.update(a[3])
            new.update(b[3])
            if not fmt:
                check(a[3] == b[3], "4:3 framebuffer changed")
                continue
            for f, prior, post in zip(part, *(np.frombuffer(r[3], np.uint8).reshape(len(part), 448, 640, 4)
                                           for r in (a, b)), strict=True):
                y, x = np.where(np.any(prior[:, :, :3] != post[:, :, :3], axis=2))
                if len(x):
                    check(allowed[0] <= f <= allowed[-1]+3, "change outside target fields")
                    check(int(x.max()) < 320 if win.side < 0 else int(x.min()) >= 320, "wrong margin changed")
                    diff.append((f, clocks[f][2], int(x.min()), int(x.max()), int(y.min()), int(y.max()), len(x)))
        counts[fmt] = len(fields)
        hashes[fmt] = [old.hexdigest(), new.hexdigest()]
    return dict(plain=counts[0], wide=counts[23], changed=len(diff), regions=diff, hashes=hashes)
