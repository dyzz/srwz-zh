"""Validate a change against the intended sequence set, independent of playback samples.

Compare sequence *contents* at their own offsets. Inserting bytes can shift
unrelated sequences. Checking only a subset of sampled frames misses reserve
bakes that rewrite other cameras when an allocation boundary is crossed.
"""
from hashlib import sha256


def fingerprints(archive, number, data):
    from script_assets import resource
    result = {}
    for bank, start, end in archive.resources(number, data):
        offsets = resource(data, start, end).table
        for index, (lo, hi) in enumerate(zip(offsets, offsets[1:])):
            if not start <= lo <= hi <= end or (bank, index) in result:
                raise ValueError("invalid sequence span")
            result[bank, index] = sha256(data[lo:hi]).hexdigest()
    if not result:
        raise ValueError("no sequences")
    return result


def changed(before, after):
    if not before or before.keys() != after.keys():
        raise ValueError("incompatible sequence inventory")
    return {key for key in before if before[key] != after[key]}


def require_scope(before, after, wanted):
    observed = changed(before, after)
    allowed = set(wanted)
    if observed != allowed:
        raise ValueError(f"unexpected {sorted(observed - allowed)}, missing {sorted(allowed - observed)}")
    return sorted(observed)
