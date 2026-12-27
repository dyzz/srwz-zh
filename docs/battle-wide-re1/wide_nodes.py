"""How many of the renderer's nodes a script takes with its units. Renderer.nodes
has 1,280 for all that moves: one for each track of each sequence that plays. With
none left reserve_tags goes on past the end of its list. The emulator counts the
same: 1,291 when TWP 564 with 31 tracks more destroys TRB 283, 1,260 as on the disc.
Not counted: the two scripts of a split turn, which play at once. The nearest known
is TWP 149, 1,302 where the disc has 1,250, if two TRB 237 die by it and TWP 145."""

import scan_wide_units as scan
from script_assets import sp_numbers
from wide_player import TRIPLE, archive, tops

NODES = 1280
# Targets by SP's numbers, those with the most tracks: (TRB, whether it lives, whether a squad can have it). The
# first seven are battleships, which are always alone; frames with more than one target count with TRB 237.
TARGETS = [(next(n for (name, n), (sp, _) in sp_numbers().items() if (name, sp) == ("TRB", number)), *how)
           for number, *how in ((283, False, False), (331, True, False), (237, False, True))]
# {SP's number: the most it may take}. On the disc it takes 1,279 with two of three TRB 237 destroyed, so that no
# piece at all fits, not even the stage's. An enemy has it, and TRB 237 is one too.
SPARED = {514: 1332}
CUTIN = 290         # the most a cut-in may take; the script that calls it waits
STAGE = 32          # the most 16:9 adds to a triple attack's stage and its sky: the units here play on the disc's
CALL = 5            # the command that does
ENOUGH = 200        # what the others of TARGETS take more than the first is less


def tracks(s):
    """The camera's track takes no node."""
    return len(s["kinds"]) - s["cam"]


def counts(n, data):
    """((nodes, targets, the script's own sequences) of each frame, whether a squad
    can have the target) for each of TARGETS. The attacker is the unit whose weapon
    it is; in a triple attack all three are. data: baked, or the disc's own."""
    def frames(lib):
        for key, plays in scan.shots(lib):
            triple = key[0] >= TRIPLE
            calls = not triple and any(q[0] == CALL for track in lib.seq(*key)["cmds"] for _, qs in track for q in qs)
            for _, frame in plays:
                top, targets, script, times = CUTIN * calls + STAGE * (triple and data is not None), 0, set(), []
                for *_, owner, _, _, s in frame:  # its last field is its sequence
                    own = s["data"] is lib.data
                    # Three attackers: three of the script and of what hangs on it, one of all that the stage has.
                    times.append(3 if triple and (own or owner >= 0 and times[owner] == 3) else 1)
                    top += tracks(s) * times[-1]
                    targets += s["bank"] == 1
                    if own:
                        script.add((s["bank"], s["index"]))
                yield top, targets, script
    for target, scan.Units.lives, squad in TARGETS:
        yield frames(scan.library(n, target, data)), squad


def in_twp(n, data=None):
    """The most in one frame. Far from the limit it is that of the first target,
    which others may pass by less than ENOUGH."""
    top = 0
    for i, (frames, squad) in enumerate(counts(n, data)):
        frames = [(nodes, targets) for nodes, targets, _ in frames]
        top = max([top, *(nodes for nodes, targets in frames if targets < 2 or squad)])
        if i == 0 and max(frames, default=(0,))[0] < NODES - ENOUGH:
            break
    return top


def crowded(n, data):
    """The sequences that play in a frame with too many."""
    return set().union(*(script for frames, squad in counts(n, data) for nodes, targets, script in frames
                         if nodes > NODES and (targets < 2 or squad)))


def in_cutin(baker, name, n, data):
    baker.start(name, n)
    lib = baker.library(data, list(archive(name).resources(n, data)))
    return max((sum(tracks(s) for *_, s in f) for key in tops(lib, True) for _, f in baker.timeline(lib).play(lib.seq(*key))), default=0)


def nodes(baker, name, n, new):
    """(the most that the member takes, whether that is too many). Some of the
    disc's own have too many for three large targets: no fault of 16:9."""
    if name != "TWP":
        most = in_cutin(baker, name, n, new)
        return most, most > CUTIN
    most = in_twp(n, new)
    number, same = sp_numbers()[name, n]
    return most, most > (SPARED.get(number, NODES) if same == "same" else NODES) and in_twp(n) <= NODES
