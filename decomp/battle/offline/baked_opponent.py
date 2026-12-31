"""Independent controls for the mainline stage where the enemy attacks.

Replay the chosen actors against the actual stage background. An empty
margin for a small defender says nothing about a larger defender at the
same coordinates. Keep exact defender IDs and the original attack side.
"""
from dataclasses import dataclass
from struct import pack_into, unpack_from


@dataclass(frozen=True)
class Duel:
    attacker: int
    slot: int
    defender: int
    mode: int
    branch: int

    def prepare(self, seed, siwp, weapon):
        """Prepare a private Z or The Best stage control from its own ready context."""
        if len(seed) != 4256 or unpack_from("<I", seed, 3328 + 276)[0] != 1:
            raise ValueError("expected the mainline enemy turn")
        if not 0 <= self.slot < 21 or not 0 <= self.mode < 4 or not 1 <= self.branch <= 4:
            raise ValueError("invalid slot, terrain or outcome")
        if not siwp or len(siwp) % (21 * 8):
            raise ValueError("incomplete SIWP unit table")
        count = len(siwp) // (21 * 8)
        if not (0 <= self.attacker < count and 0 <= self.defender < count):
            raise ValueError("unit outside this edition")
        pos = (21 * self.attacker + self.slot) * 8
        if not 0 < weapon < 65535 or unpack_from("<H", siwp, pos)[0] != weapon:
            raise ValueError("mismatched weapon and SIWP slot")
        hp = unpack_from("<I", seed, 72 + 180)[0]
        if hp <= 0:
            raise ValueError("empty defender slot")
        buf = bytearray(seed)
        for side, actor in enumerate((self.defender, self.attacker)):
            pack_into("<H", buf, 72 + 1628 * side + 192, actor)
        for team in (0, 1):
            # Terrain bits are attacker first. Here the attacker is the second team.
            flag = int(not self.mode & (2 >> team))
            pack_into("<I", buf, 64 + 1628 * (1 - team) + 1608, flag)
        buf[3328 + 4] = self.slot
        outcome = 3328 + 64
        buf[outcome + 17] = (0, 2, 1, 0)[self.branch - 1]
        damage = {1: 123, 2: 0, 3: 0, 4: hp}[self.branch]
        pack_into("<I", buf, outcome + 20, damage)
        buf[outcome + 25] = int(self.branch == 3)
        buf[outcome + 26] = int(self.branch == 1)
        pack_into("<I", buf, 4240, 1)
        return bytes(buf)


def in_margin(box, side):
    """Check the half-open bounds of the observed change in a 640 by 448 field."""
    if side not in ("left", "right"):
        raise ValueError("choose the observed side")
    x0, y0, x1, y1 = box
    if not 0 <= y0 < y1 <= 448:
        return False
    lo, hi = (0, 80) if side == "left" else (560, 640)
    return lo <= x0 < x1 <= hi


def ordered_fields(clocks):
    """Keep each occurrence, including holds. A cut or rewind starts a new comparison."""
    result = []
    previous = -1
    repeat = 0
    for clock in clocks:
        if clock < 0 or clock < previous:
            raise ValueError("expected a continuous scene")
        repeat = repeat + 1 if previous == clock else 0
        result.append((clock, repeat))
        previous = clock
    return result


def scanline_parity(offline, observed):
    """Return sim PARITY from matching (field, local clock) shot anchors.

    Use the first occurrence of a known clock in the same shot on both
    timelines. Frame presentation delay is handled by displayed_fields
    afterwards. Do not derive an offset from the pixels being evaluated.
    """
    simulated_field, simulated_clock = offline
    captured_field, captured_clock = observed
    for value in (simulated_field, simulated_clock, captured_field, captured_clock):
        if type(value) is not int or value < 0:
            raise ValueError("expected nonnegative field and clock numbers")
    if simulated_clock != captured_clock:
        raise ValueError("shot anchors have different clocks")
    return (captured_field - simulated_field) & 1


@dataclass(frozen=True)
class ShotAlignment:
    phase: int
    origin: tuple
    matched: tuple


def align_shot(cameras, pairs, marks, scene):
    """Calibrate one continuous shot from calls, even when loading repeats clock 0.

    cameras maps simulated fields to (group, scene, clock), pairs maps observed
    fields to simulated fields after baked_compare.align, and marks maps a
    continuous window of observed call fields to the shot's local clocks.
    The caller checks the weapon, input branch and dispatch sequence first.
    Keep presentation latency separate. Reject a missing field or another cut
    instead of shifting the comparison to make a visual difference go away.
    """
    if len(marks) < 2:
        raise ValueError("expected a contiguous window of at least two fields")
    observed = sorted(marks)
    links = []
    for b in observed:
        a, t = pairs.get(b), marks[b]
        if a not in cameras:
            raise ValueError("missing dispatch match or camera")
        group, j, clock = cameras[a]
        phase = scanline_parity((a, clock), (b, t))
        if j != scene:
            raise ValueError("different camera")
        if links:
            last_a, last_b, last_t = links[-1]
            if (a != last_a + 1 or b != last_b + 1 or group != cameras[last_a][0]
                    or not last_t <= clock <= last_t + 1):
                raise ValueError("discontinuous shot or clock")
        links.append((a, b, clock))

    # Walk back over the same one-to-one dispatch alignment. The beginning
    # of the load can have surplus zero-clock calls on one timeline.
    a, b, clock = links[0]
    if links[-1][2] == 0:
        raise ValueError("clock zero alone can be a repeated load")
    while a - 1 in cameras and cameras[a - 1][:2] == (group, scene):
        prior = cameras[a - 1][2]
        if pairs.get(b - 1) != a - 1 or not prior <= clock <= prior + 1:
            if prior == 0 and clock <= 1:
                break
            raise ValueError("unmatched dispatch before window")
        a, b, clock = a - 1, b - 1, prior
    if clock > 1 or scanline_parity((a, clock), (b, clock)) != phase:
        raise ValueError("no consistent shot origin")
    return ShotAlignment(phase, (a, b, clock), tuple(links))


def displayed_fields(marks, events, delay):
    """Project a change to presentation time in one contiguous shot.

    Delay is an observation of the capture path. Do not choose it per event.
    Never lose the final event merely because the capture stopped too soon.
    """
    if delay < 0:
        raise ValueError("negative presentation delay")
    series = ordered_fields(marks)
    indices = {key: i for i, key in enumerate(series)}
    result = {}
    for mark, box in events.items():
        if mark not in indices or indices[mark] + delay >= len(series):
            raise ValueError("incomplete presentation window")
        result[series[indices[mark] + delay]] = box
    return result
