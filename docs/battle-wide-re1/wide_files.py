"""Resource blocks and files of the SP battle scripts with new sequences in
them, and the proofs that 4:3 plays a new file as it plays the old one."""

import struct

import numpy as np

from wide_mounted_positions import mounted_xy
from script_assets import HEAD, commands, parent, require, resource, tracks, walk, words
from wide_tracks import BOX_SLIDES, HIDDEN, SPRITE, WIDE, lean, read_track, share, write_track


def write_block(head, seqs):
    """A resource block: what stands before its table of sequences, and these."""
    at = [0]
    for s in seqs:
        require(len(s) % 4 == 0, "sequence words")
        at.append(at[-1] + len(s) // 4)
    blob = head + struct.pack(f"<{len(at)}I", *at) + b"".join(seqs)
    return blob + bytes(-len(blob) % 16)


def block(d, bank, lo, hi, changed, small=0):
    """The resource block at lo with its changed sequences."""
    r = resource(d, lo, hi)
    refs = r.table[0] - 4 * len(r.table)
    require(lo + 4 + 4 * (len(r.groups) - 1) <= refs, "resource table")
    seqs = [changed.get((bank, i), d[a:b]) for i, (a, b) in enumerate(zip(r.table, r.table[1:]))]
    return write_block(d[lo:refs], share(seqs, small) if small else seqs)


def rebuild(d, blocks, changed, small=0):
    """The file with some sequences replaced: {(bank, index): bytes}. small: 1
    for shared tracks, 2 for lean ones as well."""
    return assemble(d, blocks, lambda *where: block(d, *where, changed, small))


def assemble(d, blocks, make):
    """The file with make(bank, lo, hi) for each of its resource blocks."""
    if blocks[0][1:] == (0, len(d)):  # TRICMN 2 to 4 are one block each
        return make(*blocks[0])
    count, base, t0, n0, t1, n1, end = words(d, 0, 7)
    offsets = list(words(d, base, n0 // 4))
    origin = base + t1
    last = offsets.index(n1)  # the end; zeros pad the list
    parts = [d[origin + a:origin + b] for a, b in zip(offsets[:last], offsets[1:])]
    for bank, lo, hi in blocks:
        parts[offsets.index(lo - origin)] = make(bank, lo, hi)
    offs, at = [0] * len(offsets), 0
    for j, q in enumerate(parts):
        offs[j] = at
        at += len(q)
    offs[last] = at
    head = struct.pack("<7I", count, base, t0, n0, t1, at, t1 + at) + d[28:base]
    return head + struct.pack(f"<{n0 // 4}I", *offs) + d[base + n0:origin] + b"".join(parts)


def mounts(d, start, end):
    """(place of its group byte, bank, group) of every command of the sequence
    at start that attaches a part."""
    for i, p, _ in tracks(d, start, end):
        if i <= 0 or d[p + 1] not in (1, 128, 129):
            continue
        bank = None
        for _, told in walk(d, i, p)[0]:
            for at, q in told:
                if q[0] in (0, 1):
                    bank = q[2]
                if q[0] in (0, 1, 2):
                    yield at + 4, bank, q[4]


def split(d, blocks, pairs):
    """The file where sequence `child` = (bank, index) has a second copy that
    `parent` attaches in its place, for each (parent, child) of pairs: so the
    two can go on in different ways. Parents needing the same alternate
    drawing share one copy of the child and its group."""
    own, extra, place = {}, {}, {bank: (lo, hi) for bank, lo, hi in blocks}
    seen = set()
    for up, (bank, index) in pairs:
        require((up, bank) not in seen, "one redirect per parent and bank")
        seen.add((up, bank))
        r = resource(d, *place[bank])
        old = [g for g, (a, b) in enumerate(zip(r.groups, r.groups[1:])) if any(q == index for q, _ in r.items[a:b])]
        require(len(old) == 1 and (bank not in extra or extra[bank] == (old[0], index)), "one group to copy in a bank")
        extra[bank] = old[0], index
        a, b = resource(d, *place[up[0]]).table[up[1]:up[1] + 2]
        blob, count = bytearray(own.get(up, d[a:b])), 0
        for at, to, group in mounts(d, a, b):
            if (to, group) == (bank, old[0]):
                blob[at - a], count = len(r.groups) - 1, count + 1
        require(count, "a mount to lead to the copy")
        own[up] = bytes(blob)

    def make(bank, lo, hi):
        if bank not in extra:
            return block(d, bank, lo, hi, own)
        r, (group, index) = resource(d, lo, hi), extra[bank]
        flag, groups, sequences, _ = d[lo:lo + 4]
        rows, first, stop = lo + 4, r.groups[group], r.groups[group + 1]
        items = r.items + tuple((sequences if q == index else q, how) for q, how in r.items[first:stop])
        end = d[rows + 4 * groups:rows + 4 * groups + 4]
        head = bytes([flag, groups + 1, sequences + 1, len(items) + len(items) % 2]) + \
            d[rows:rows + 4 * groups] + bytes([r.groups[-1]]) + d[rows + 4 * group + 1:rows + 4 * group + 4] + \
            bytes([len(items)]) + end[1:] + b"".join(bytes(q) for q in items) + bytes(len(items) % 2 * 2)
        seqs = [own.get((bank, i), d[a:b]) for i, (a, b) in enumerate(zip(r.table, r.table[1:]))]
        return write_block(head, seqs + [d[r.table[index]:r.table[index + 1]]])

    return assemble(d, blocks, make)


def require_split(d, blocks, new, blocks2):
    """`new` plays as `d` does: the same groups and sequences, then groups
    that name copies, byte for byte, of what an old group names; and a command
    that differs leads to such a group."""
    require([q[0] for q in blocks] == [q[0] for q in blocks2], "banks")
    old = {bank: resource(d, lo, hi) for bank, lo, hi in blocks}
    now = {bank: resource(new, lo, hi) for bank, lo, hi in blocks2}
    same = {}
    for bank, r in now.items():
        o, n = old[bank], len(old[bank].groups) - 1
        size = len(o.table) - 1
        require(r.groups[:n + 1] == o.groups and r.items[:len(o.items)] == o.items, "groups")
        require(d[o.start] == new[r.start] and
                all(d[o.start + 5 + 4 * g:o.start + 8 + 4 * g] == new[r.start + 5 + 4 * g:r.start + 8 + 4 * g]
                    for g in range(n)), "group rows")
        blobs = [new[a:b] for a, b in zip(r.table, r.table[1:])]
        for g in range(n, len(r.groups) - 1):
            mine = r.items[r.groups[g]:r.groups[g + 1]]
            row = new[r.start + 5 + 4 * g:r.start + 8 + 4 * g]
            for h in range(n):
                theirs = o.items[o.groups[h]:o.groups[h + 1]]
                if len(mine) == len(theirs) and row == d[o.start + 5 + 4 * h:o.start + 8 + 4 * h] and \
                        all(p[1] == q[1] and (p[0] == q[0] or p[0] >= size and blobs[p[0]] == blobs[q[0]])
                            for p, q in zip(mine, theirs)):
                    same[bank, g] = h
            require((bank, g) in same, "a new group is an old one")
    for bank, r in now.items():
        o = old[bank]
        for a, b, a2, b2 in zip(r.table, r.table[1:], o.table, o.table[1:]):
            blob = bytearray(new[a:b])
            for at, to, group in mounts(new, a, b):
                blob[at - a] = same.get((to, group), group)
            require(bytes(blob) == d[a2:b2], "a sequence that plays otherwise")
    list(beside(d, blocks, new))


def beside(d, blocks, new):
    """(lo, hi, lo2, hi2) of every block in the two files; all else is the same."""
    files = []
    for data in (d, new):
        count, base, t0, n0, t1, n1, end = words(data, 0, 7)
        offs, origin = words(data, base, n0 // 4), base + t1
        last = offs.index(n1)
        require(end == t1 + n1 and base + end == len(data) and not any(offs[last + 1:]), "asset chunks")
        files.append(((count, base, t0, n0, t1, last), data[28:base],
                      [(origin + a, origin + b) for a, b in zip(offs[:last], offs[1:])]))
    require(files[0][:2] == files[1][:2], "asset header")
    mine = {(lo, hi) for _, lo, hi in blocks}
    for (lo, hi), (lo2, hi2) in zip(files[0][2], files[1][2]):
        if (lo, hi) in mine:
            yield lo, hi, lo2, hi2
        else:
            require(d[lo:hi] == new[lo2:hi2], "bytes beside the sequences")


def require_plain(d, blocks, new, sample):
    """4:3 plays `new` as it plays `d`, for every frame there is. The game's
    code passes over a hidden key and reads bit 23 of the flags nowhere
    (ShapeBits in emit_sprite.c, which compiles to the disc's bytes). So it is
    enough that the file is the same but for the sequences, and that a
    sequence is its old tracks, with their keys, parents and commands but for
    that bit (and, for a unit, the box sprite_transform does not read).
    A picture with extra keys for bit 23 must have the same sprite at every
    clock, including all interpolation. New tracks are allowed only as
    hidden ones that nothing old hangs on. sample: blend_key, as
    wide_bake.c has it."""
    if blocks[0][1:] == (0, len(d)):
        require_plain_block(d, 0, len(d), new, 0, len(new), sample)
        return
    for lo, hi, lo2, hi2 in beside(d, blocks, new):
        require_plain_block(d, lo, hi, new, lo2, hi2, sample)


def require_plain_block(d, lo, hi, new, lo2, hi2, sample):
    old, now = resource(d, lo, hi), resource(new, lo2, hi2)
    require(d[lo:old.table[0] - 4 * len(old.table)] == new[lo2:now.table[0] - 4 * len(now.table)], "groups")
    for a, a2, b, b2 in zip(old.table, old.table[1:], now.table, now.table[1:]):
        if d[a:a2] == new[b:b2]:
            continue
        require(d[a + 1:a + 4] == new[b + 1:b + 4], "camera and length")
        place, left = {}, iter(tracks(d, a, a2))
        want = next(left)
        for i, p, stop in tracks(new, b, b2):
            if want and same_track(d, a, want, new, b, (i, p, stop), place, sample):
                place[want[0]] = i
                want = next(left, None)
                continue
            require(i > 0 and new[p + 1] == 2, "a new track is a picture")
            keys = read_track(new, i, p, stop)
            require((keys["s"]["b"] & np.uint32(HIDDEN)).all() and not keys["commands"].any(),
                    "a new track that 4:3 would show")
        require(want is None, "a track of the old sequence")


def same_track(d, a, one, new, b, two, place, sample):
    (i, p, stop), (j, q, end) = one, two
    if i < 0 or j < 0:
        return i == j and d[p:stop] == new[q:end]
    if d[p + 1] != new[q + 1] or (i > 0 and place[parent(d, a, i, p)] != parent(new, b, j, q)) or (i == 0) != (j == 0):
        return False
    if d[p + 1:stop] == new[q + 1:end]:
        return True
    if i > 0 and d[p + 1] in (128, 129, 130, 131):
        return same_pushed(d, i, p, stop, new, j, q, end, words(d, a, 1)[0] >> 16, sample)
    if d[p + 1] not in (0, 2, 3):
        return False
    rows = []
    for data, n, at, last in ((d, i, p, stop), (new, j, q, end)):
        keys = read_track(data, n, at, last).copy()
        if keys["commands"].any():
            return False
        keys["s"]["b"] &= ~np.uint32(WIDE)  # first: a key may be there for it alone
        blob = lean(bytes(1) + write_track(keys, data[at + 1]), n)
        rows.append(read_track(blob, n, 0, len(blob)).tobytes())
    if rows[0] == rows[1]:
        return True
    return i > 0 and same_picture(read_track(d, i, p, stop), read_track(new, j, q, end), words(d, a, 1)[0] >> 16, sample)


def same_picture(original, revised, length, sample):
    """Extra keys for visibility alone. Compare every decoded sprite, since
    the rounded pose at an inserted key can change the rest of a slide."""
    if len(revised) <= len(original) or original["commands"].any() or revised["commands"].any():
        return False
    flags = revised["s"]["b"]
    masked = flags & np.uint32(WIDE) != 0
    if not masked.any() or (flags[masked] & np.uint32(HIDDEN)).any() or (original["s"]["b"] & np.uint32(WIDE)).any():
        return False
    if not np.isin(original["time"], revised["time"]).all():
        return False
    frames = []
    for keys in original, revised:
        times = keys["time"].astype(int)
        if not (times[1:] > times[:-1]).all() or times[0] != 0 or times[-1] >= length:
            return False
        dst = np.zeros(length, SPRITE)
        for t, a in enumerate(np.searchsorted(times, np.arange(length), "right") - 1):
            b = (a + 1) % len(keys)
            sample(keys["s"][a:].ctypes.data, keys["s"][b:].ctypes.data, int(times[a]), int(times[b]), t, dst[t:].ctypes.data)
        dst["b"] &= ~np.uint32(WIDE)
        frames.append(dst.tobytes())
    return frames[0] == frames[1]


def same_pushed(d, i, p, stop, new, j, q, end, length, sample):
    """Is it the same track but for what Baker.pushed writes? The same head and
    commands at the same clocks, and every clock the same sprite."""
    n = HEAD[d[p + 1]]
    files = (d, i, p, stop), (new, j, q, end)
    told = [[q for q in commands(*f) if q[1]] for f in files]
    if d[p + 4:p + 4 + n] != new[q + 4:q + 4 + n] or told[0] != told[1]:
        return False
    rows = []
    for f in files:
        keys, s = read_track(*f), np.zeros(length, SPRITE)
        times = keys["time"].astype(int).tolist()
        for t in range(length):
            a = max(np.searchsorted(times, t, "right") - 1, 0)
            b = (a + 1) % len(keys)
            sample(keys["s"][a:].ctypes.data, keys["s"][b:].ctypes.data, times[a], times[b], t, s[t:].ctypes.data)
        mounted_xy(s, times)
        # What 4:3 reads of a unit's key: neither the box nor how it changes.
        s["cx"], s["cy"], s["w"] = 0, 0, 0
        s["b"] &= ~np.uint32(WIDE | BOX_SLIDES)
        rows.append((times[0], s.tobytes()))
    return rows[0] == rows[1]
