"""Replay the script layers of an attack offline, using the assets in SRWZ_DISC.

The input disc may already have 16:9 tracks. Never run the baker over those
tracks. This module plays them directly, with the chosen units and the pilot's
cut-in. The game can still draw scenery, idle actors, shadows, text and HUD
outside the scripted layers. A script clock is not a video frame.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import struct

from script_assets import ARCHIVES, Archive, DISC, fmt, members, require
from wide_player import FRAMES, Library, Node, Part, Player, Timeline, TRIPLE, archive, media, shot
from wide_tracks import native

# Local bank numbers within a script are unchanged. A second or third source
# can have its own weapon, actor and other parts with the same bank numbers.
STRIDE = 16
HIT, DODGE, SPECIAL, KILL = 1, 2, 3, 4
# init_targets and step_targets. The last clock is still shown while the
# panel is active. Also, wait_layers -> mist -> retire_side keeps the
# leading group's last pose alive until queue_targets removes the part.
PANEL_TICKS = sum((5, 20, 5, 5, 30, 50, 5))
TRANSITION = 6


def index(name):
    entry = members()[f"BTL/{name}.BIN"]
    with DISC.open("rb") as f:
        f.seek(entry.extent_lba * 2048)
        data = f.read(entry.size)
    require(len(data) == entry.size, name)
    return data


class Cast:
    """Resolve SIWP, SIRB and SIPI as phase_prepare and request_standard do."""

    def __init__(self):
        self.units = index("SIRB")
        self.pilots = index("SIPI")
        weapons = index("SIWP")
        require(len(self.units) % 12 == len(self.pilots) % 16 == len(weapons) % (21 * 8) == 0, "asset indices")
        self.owners = defaultdict(Counter)
        for i, (n,) in enumerate(struct.iter_unpack("<H6x", weapons)):
            if n:
                self.owners[n][self.actor(i // 21)] += 1

    def actor(self, unit):
        require(0 <= unit < len(self.units) // 12, "robot index")
        return fmt(self.units, 12 * unit, "H")[0]

    def standard(self, data, face):
        # The first word of the second asset chunk is the SceneHeader.
        if face is None or face < 0:
            return None
        require(face < len(self.pilots) // 16, "pilot index")
        start = fmt(data, 4, "I")[0] + fmt(data, 16, "I")[0]
        flags, offset = fmt(data, start, "IxB")
        pilot = fmt(self.pilots, 16 * face, "h")[0]
        if not (flags & 0x40000) or pilot < 0:
            return None
        slot = (pilot & 255) + offset
        require(0 <= slot < ARCHIVES["TCI"], "standard cut-in")
        return slot


@dataclass(frozen=True)
class Lineup:
    """Members of TWP, TRB, TRB and TCI, in the active edition's numbering."""
    weapons: tuple
    attackers: tuple
    defenders: tuple
    cutin: int | None = None


@dataclass(frozen=True)
class Frame:
    bank: int
    sequence: int
    clock: int
    parts: list


def slot_bank(bank, slot):
    return bank + STRIDE * slot


def group_items(lib, bank, group):
    entry = lib.group(bank, group)
    return tuple((bank, seq) for seq, repeat in (entry[0] if entry else ()) for _ in range(repeat or 1))


def group_path(lib, scene, result, bank=2):
    """The lead-in and the outcome. Each group may name several sequences."""
    require(scene in range(4) and result in (HIT, DODGE, SPECIAL, KILL), "shot selection")
    return group_items(lib, bank, 5 * scene) + group_items(lib, bank, 5 * scene + result)


def cue_keys(root):
    """Dialogue keys on which the root waits for the selected voice clip."""
    return {t for kind, keys in zip(root["kinds"], root["cmds"]) if kind == 133
            for t, cmds in keys for q in cmds if q[0] == 9 and q[2] & 128}


class Battle(Timeline):
    """Choose parts by bank, member and target status. Supports the standard
    result groups without optional barriers or additional hit effects."""

    def __init__(self, lib, result=HIT, *, holds=None, transition=TRANSITION):
        super().__init__(lib)
        self.result = result
        self.missing = Counter()
        self.other = None
        self.holds = holds or {}
        self.transition = transition
        self.cues = set()
        self.panel = 0

    def rejects(self, group):
        if group == 6:
            return self.result not in (HIT, KILL)
        if group == 7:
            return self.result != HIT
        if group == 8:
            return self.result != KILL
        if group in (11, 12):
            return self.result != SPECIAL
        return group in (9, 10, 13, 14)

    def command(self, node, t, q, path, depth):
        code, _, bank, member, group, wait, loops, flags = (bytes(q) + bytes(8))[:8]
        if code == 3:
            node.child.pop(t, None)
            node.wait[t] = 0
            return
        if code not in (0, 1, 2):
            return
        if code == 2:
            bank = node.wait.get(("bank", t), bank)
        else:
            node.wait["bank", t] = bank
        if code == 0:
            node.wait["member", t] = member
        slot = node.wait.get(("member", t), node.seq["slots"][t])
        owner = node.seq["bank"]
        if bank == 1 and node.seq["kinds"][t] in (128, 129):
            if node.wait.get(("dead", t)) or self.rejects(group):
                return
            if group == 8:
                node.wait["dead", t] = True
        if (bank == 9 and self.result != SPECIAL) or bank == 10 or (bank == 4 and flags & 2):
            return
        if 2 <= bank <= 6 and owner < TRIPLE and owner // STRIDE:
            slot = owner // STRIDE
        bound = slot_bank(bank, slot) if bank <= 6 else bank
        node.child.pop(t, None)
        node.wait[t] = 0
        entry = self.lib.group(bound, group) if bound in self.lib.res else None
        if not entry or not entry[0] or depth >= 7:
            self.missing[bank, slot, group] += 1
            return
        items, mode = entry
        node.child[t] = Part(self.lib, bound, items, mode, loops,
                             path + (f"{t - node.seq['cam']}>{bound}:{items[0][0]}",))
        node.wait[t] = wait

    def play(self, top, linger=0):
        """Advance every live child even when its owner's clock stops.

        Dialogue depends on the pilot, the voice selected and the skip key.
        holds may supply extra ticks at (bank, sequence, clock). A missing
        value means instant dialogue. Report the keys for separate sweeps.
        Linger is the interval *after* tick_layer would first finish.
        """
        root = Node(top)
        label = top["bank"], top["index"]
        cues = cue_keys(top)
        self.cues.update((*label, t) for t in cues)
        targets = {t for t, cmds in top["cmds"][top["cam"]] if any(q[0] == 6 for q in cmds)}
        final = top["length"] - 1
        wait, tail = 0, None
        for _ in range(FRAMES):
            clock = root.time
            if clock in targets:
                targets.remove(clock)
                self.panel = PANEL_TICKS
            if clock in cues:
                cues.remove(clock)
                wait = self.holds.get((*label, clock), 0)
            frame = []
            delta, busy = self.tick(root, frame, -1 if top["cam"] else -2, 0, (), 0)
            yield clock, frame
            if wait:
                wait -= 1
                delta = 0
            if clock == final and (busy or self.panel):
                delta = 0
            if self.panel:
                self.panel -= 1
            if clock == final and tail is None and delta:
                tail = self.holds.get((*label, "tail"), linger)
            if tail is not None:
                if not tail:
                    return
                tail -= 1
            else:
                root.time += delta
        raise ValueError(f"sequence {label} did not finish at {root.time}")

    def run(self, route, *, split=None):
        """Carry a running cut-in across sequences within a group. tick_root
        command 5 attaches bank 7 group 0 once. queue_targets clears it
        before the target group. split is the number of leading sequences.
        """
        route = tuple(map(tuple, route))
        if route and split is None:
            bank = route[0][0]
            for scene in range(4):
                lead = group_items(self.lib, bank, 5 * scene)
                if lead and len(lead) < len(route) and route == group_path(self.lib, scene, self.result, bank):
                    split = len(lead)
                    break
        for i, (bank, seq) in enumerate(route):
            if split and i == split:
                self.other = None
            root = self.lib.seq(bank, seq)
            starts = {t for t, commands in root["cmds"][root["cam"]] if any(q[0] == 5 for q in commands)}
            for clock, parts in self.play(root, self.transition if i + 1 == split else 0):
                if clock in starts:
                    starts.remove(clock)
                    if self.other is None and 7 in self.lib.res:
                        group = self.lib.group(7, 0)
                        if group and group[0]:
                            self.other = Part(self.lib, 7, *group, 1, ("cut-in",))
                if self.other and self.tick_part(self.other, parts, -2, 0, 0) == 2:
                    self.other = None
                yield Frame(bank, seq, clock, parts)


class Replay(Player):
    """An independent drawing context for one shot at a time. Loading a new
    library replaces the preceding native sequence table. disc: another disc
    of the same edition, for its scripts and units."""

    code = "wide_check"

    def __init__(self, tmp, disc=None):
        native(tmp)
        super().__init__(tmp)
        self.cast = Cast()
        self.archive = archive if disc is None else lru_cache(None)(lambda name: Archive(name, disc))
        if disc is not None:
            self.common = self.archive("TRICMN").file(1)
            self.stages = [self.archive("TRICMN").file(n)[0] for n in (2, 3, 4)]
        self.robot = lru_cache(24)(self.archive("TRB").file)

    def load(self, lineup):
        self.start("TWP")
        self.sc.c.clear_seqs()
        require(1 <= len(lineup.weapons) <= 3 and len(lineup.attackers) <= 3 and len(lineup.defenders) <= 3, "team size")
        sources = []
        for slot, n in enumerate(lineup.weapons):
            data, blocks = self.archive("TWP").file(n)
            require(blocks, f"empty TWP {n}")
            sources.append((data, [(slot_bank(bank, slot), lo, hi) for bank, lo, hi in blocks]))
        sources.append(self.common)
        if 2 not in {k for k, _, _ in sources[0][1]}:
            sources.extend((d, [(TRIPLE + k, 0, len(d))]) for k, d in enumerate(self.stages))
        for bank, side in enumerate((lineup.attackers, lineup.defenders)):
            for slot, n in enumerate(side):
                if n is None:
                    continue
                d, blocks = self.robot(n)
                require(len(blocks) == 1, f"empty TRB {n}")
                _, lo, hi = blocks[0]
                sources.append((d, [(slot_bank(bank, slot), lo, hi)]))
        if lineup.cutin is not None:
            sources.append(self.archive("TCI").file(lineup.cutin))
        return Library(self.sc, sources)

    def lineup(self, n, target, unit=None, pilot=None):
        weapons = self.cast.owners.get(n)
        actor = self.cast.actor(unit) if unit is not None else max(weapons, key=weapons.get) if weapons else None
        data, blocks = media("TWP", n)
        require(blocks, f"empty TWP {n}")
        cutin = self.cast.standard(data, pilot)
        return Lineup((n,), (actor,), (target,), cutin)

    def picture(self, frame, width=640, height=224):
        return shot(self.sc, frame.parts, 1, width=width, height=height)
