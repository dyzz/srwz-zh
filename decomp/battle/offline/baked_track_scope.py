"""Compare every resolved script track, including shared tracks and high parent bits.

A later camera may point backwards into an earlier camera. Raw byte ranges
can differ when a shared offset moves, or remain identical even though their
referenced track changed. Compare each referenced track at its actual location.
Keep both inventories and require a unique, exact set of affected tracks.
"""
from hashlib import sha256
from baked_camera_scope import changed, fingerprints


def resolved(archive, n, buf):
    import baked_media  # Install the same script_assets path as the replay tools.
    from script_assets import resource, tracks, parent, words
    result = {}
    for bank, a, b in archive.resources(n, buf):
        info = resource(buf, a, b)
        table = info.table
        prefix = buf[a:table[0] - 4*len(table)]
        for j, (lo, hi) in enumerate(zip(table, table[1:])):
            if (bank, j) in result:
                raise ValueError("duplicate sequence")
            row = {}
            for i, first, last in tracks(buf, lo, hi):
                if not a <= first < last <= b or i in row:
                    raise ValueError("invalid track")
                ancestor = parent(buf, lo, i, first) if i > 0 else -1
                upper = words(buf, lo + 4 + 4*i, 1)[0] >> 30 if i >= 0 else 0
                row[i] = (ancestor, upper, sha256(buf[first:last]).hexdigest())
            result[bank, j] = ((prefix, buf[lo:lo+4]), row)
    return result


def compare(first, last):
    different = changed(first, last)
    edited = set()
    for b, j in different:
        header, old = first[b, j]
        head, new = last[b, j]
        if header != head or old.keys() != new.keys():
            raise ValueError(f"sequence or allocation changed in {b}/{j}")
        for i, value in old.items():
            if value != new[i]:
                if value[:2] != new[i][:2]:
                    raise ValueError(f"parent changed in {b}/{j}/{i}")
                edited.add((b, j, i))
    return edited


def allow(archive, n, before, after, expected):
    actual = compare(resolved(archive, n, before), resolved(archive, n, after))
    physical = changed(fingerprints(archive, n, before), fingerprints(archive, n, after))
    if not expected or actual != set(expected):
        raise ValueError(f"edited other tracks {sorted(actual - set(expected))[:16]}, missing {sorted(set(expected) - actual)[:16]}")
    return dict(actual=sorted(actual), raw=sorted(physical),
                offsets=sorted(physical - {(b,j) for b,j,k in actual}))
