"""Play SP battle scripts frame by frame. No emulator.

The matched key, transform, colour and point code (decomp/sp/matching/tests/
wide_play.c) poses every node. Nested parts follow accept_key,
attach_other_part, tick_part, sequence_advance and rewind_seq for the TWP's
banks 2-6 and the common TRICMN banks 9 and 11.
"""

import ctypes as ct
from functools import lru_cache

import numpy as np

from script_assets import Archive, commands, decode, fmt, parent, require, resource, tracks
from wide_textures import Textures
from wide_tracks import SPRITE, compiled
import write_wide_shots

HALF169 = 1280 / 3  # scene X of the 16:9 edge
BG = 70, 70, 90


class Scanner:
    def __init__(self, tmp, name="wide_bake"):
        require(write_wide_shots.HEADER.read_text() == write_wide_shots.text(), "shot_keys.h: run write_wide_shots.py")
        self.c = compiled(tmp, name)
        for f, a in (
            (self.c.load_seq, [ct.c_char_p, ct.POINTER(ct.c_int), ct.c_void_p, ct.c_char_p, ct.c_int, ct.c_int]),
            (self.c.bind_pack, [ct.c_int, ct.c_int, ct.c_char_p, ct.POINTER(ct.c_int), ct.c_int, ct.c_int, ct.c_int]),
            (self.c.seq_bank, [ct.c_int, ct.c_int]),
        ):
            f.argtypes, f.restype = a, ct.c_int
        p, i, f = ct.c_void_p, ct.c_int, ct.c_float
        self.c.shot_frame.argtypes = [p, i, f, i, f, i, i, p, p]
        self.c.shot_corners.argtypes = [p, i, f, p, i]
        self.c.play_samples.argtypes = [i, i, i, p]
        self.bound = []

    def bind(self, archives):
        """Bind each archive's TIM2 packs to texture bank 0, 1, ... the way
        bind_texture lays them out (group 0: the 8-bit pack, 1: 4-bit)."""
        self.c.unbind_packs()
        self.bound = list(archives)  # keep the bytes alive while bound
        for bank, d in enumerate(archives):
            tex = Textures(d)
            for group, kind in ((0, 5), (1, 4)):
                if kind not in tex.packs:
                    continue
                _, pictures, _ = tex.packs[kind]
                owner = pictures[0]
                clut = owner.offset + owner.header_size + owner.image_size
                heads = [q.offset for q in pictures[:8]]
                require(self.c.bind_pack(
                    bank, group, d, (ct.c_int * len(heads))(*heads), len(heads),
                    clut, owner.offset + owner.total_size - clut) == 0, "bind pack")


class Inst(ct.Structure):
    _fields_ = [(n, ct.c_int) for n in ("handle", "time", "owner", "owner_track")]


# attach_other_part: TWP banks 2-6 and the common TRICMN banks 9 and 11 use
# slot = member. Banks 0/1 (TRB actors), 7/8 (cut-ins) and 10 (TBA barrier
# sparks, chosen by the target's barrier type) stay external here.
TRIPLE = 100  # added to bank 2 of TRICMN 2-4 beside a TWP's own banks
# TRICMN 2-4: 16 cameras each, four stages with four outcomes of the hits. The
# attackers' pictures are the same for every outcome that has any.
TRIPLE_TOPS = 0, 1, 4, 5, 8, 9, 12, 13
FRAMES = 3000  # more than any top sequence has
INSTS = 48  # MAXINST


class Library:
    """Loaded sequences of one TWP, keyed by (bank, sequence index)."""

    def __init__(self, scanner, sources):
        self.c = scanner.c
        self.res, self.seqs = {}, {}
        self.data, self.banks = sources[0][0], [id(d) for d, _ in sources]
        scanner.bind([d for d, _ in sources])
        for d, blocks in sources:
            for bank, lo, hi in blocks:
                r = resource(d, lo, hi)
                modes = [d[lo + 4 + 4 * i + 1] for i in range(len(r.groups) - 1)]
                require(bank not in self.res, "bank installed twice")
                self.res[bank] = (r, modes, d)

    def seq(self, bank, index):
        key = (bank, index)
        if key not in self.seqs:
            r, _, d = self.res[bank]
            s, e = r.table[index], r.table[index + 1]
            keys, counts, parents, kinds, cmds, slots = [], [], [], [], [], []
            for i, p, last in tracks(d, s, e):
                _, packed = decode(d, i, p, last)
                keys.append(packed)
                counts.append(len(packed) // 60)
                parents.append(parent(d, s, i, p) if i > 0 else 0)
                kinds.append(d[p + 1] if i >= 0 else 255)
                cmds.append(commands(d, i, p, last) if i >= 0 else [])
                # which attacker a unit's node stands for
                slots.append(d[p + 5] if i > 0 and d[p + 1] in (128, 129) else 0)
            cam = int(bool(d[s + 1]))
            # The tracks that start parts; nothing on the others needs a tick.
            live = [t for t in range(cam + 1, len(kinds)) if kinds[t] in (1, 128, 129) and cmds[t]]
            h = self.c.load_seq(
                b"".join(keys),
                (ct.c_int * len(counts))(*counts),
                (ct.c_uint16 * len(parents))(*parents),
                bytes(kinds),
                len(counts),
                cam,
            )
            require(h >= 0, "sequence table")
            self.c.seq_bank(h, self.banks.index(id(d)))
            self.seqs[key] = dict(
                handle=h, cam=cam, length=fmt(d, s + 2, "H")[0], kinds=kinds,
                cmds=cmds, slots=slots, live=live, seq=s, end=e, bank=bank, index=index, data=d,
            )
        return self.seqs[key]

    def group(self, bank, group):
        r, modes, _ = self.res[bank]
        g = r.groups
        if group + 1 >= len(g):
            return None
        return [r.items[i] for i in range(g[group], g[group + 1])], modes[group]


class Node:
    __slots__ = ("seq", "time", "keyp", "child", "wait")

    def __init__(self, seq):
        self.seq, self.time = seq, 0
        self.keyp = [0] * len(seq["kinds"])
        self.child = {}  # track -> Part
        self.wait = {}


class Part:
    def __init__(self, lib, bank, items, mode, loops, path):
        self.lib, self.bank, self.items, self.mode = lib, bank, items, mode
        self.loops = loops if loops else -1
        self.path = path
        self.item = 0
        self.bind()

    def bind(self):
        sid, rep = self.items[self.item]
        self.left = rep or 1
        self.inst = Node(self.lib.seq(self.bank, sid))


class Timeline:
    banks = 2, 3, 4, 5, 6, 9, 11
    member = None  # in a triple attack: whose bank 3 the library holds

    def __init__(self, lib):
        self.lib = lib

    def tick(self, node, frame, owner, owner_track, path, depth):
        """One tick_part-style pass over node. Returns (delta, busy)."""
        me = len(frame)
        frame.append((node.seq["handle"], node.time, owner, owner_track, path, node.seq))
        delta, busy = 1, False
        s = node.seq
        for t in s["live"]:
            keys, kp = s["cmds"][t], node.keyp[t]
            if keys[kp][0] == node.time:
                for q in keys[kp][1]:
                    self.command(node, t, q, path, depth)
                node.keyp[t] = (kp + 1) % len(keys)
            p = node.child.get(t)
            if p:
                st = self.tick_part(p, frame, me, t, depth)
                if st == 2:
                    del node.child[t]
                    node.wait[t] = 0
                elif st == 1 and node.wait.get(t, 0) > 0:
                    node.wait[t] -= 1
                if p.loops > 0 and t in node.child:
                    busy = True
                if node.wait.get(t, 0):
                    delta = 0
        return delta, busy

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
            node.wait[("bank", t)] = bank
        node.child.pop(t, None)  # replace_child releases the old part
        if self.member is not None and node.seq["bank"] >= TRIPLE:
            slot = member if code == 0 else node.seq["slots"][t]
            skip = bank == 3 and slot != self.member
        else:
            skip = member if code == 0 else 0  # tick_child: command 1 keeps the node's slot
        if bank not in self.banks or skip or bank not in self.lib.res or depth > 6:
            return
        g = self.lib.group(bank, group)
        if not g or not g[0]:
            return
        items, mode = g
        node.child[t] = Part(self.lib, bank, items, mode, loops,
                             path + (f"{t - (1 if node.seq['cam'] else 0)}>{bank}:{items[0][0]}",))
        node.wait[t] = wait

    def tick_part(self, p, frame, owner, owner_track, depth):
        n = p.inst
        delta, busy = self.tick(n, frame, owner, owner_track, p.path, depth + 1)
        n.time += delta
        if n.time < n.seq["length"]:
            return 0
        if p.left > 0:
            p.left -= 1
        if p.left:
            n.time = 0
            return 0
        if p.item + 1 < len(p.items):
            p.item += 1
            p.bind()
            return 0
        if p.loops > 0:
            p.loops -= 1
        if p.loops > 0:
            p.item = 0
            p.bind()
            return 1
        if p.loops == 0:
            return 2
        if p.mode == 1:
            n.time -= 1
        elif p.mode == 2 and len(p.items) > 1:
            p.item = 0
            p.bind()
        else:
            n.time = 0
        return 1

    def play(self, top):
        """(clock, instances) of each frame of a top sequence, or a cut-in's."""
        root, f = Node(top), 0
        while root.time < top["length"] and f < FRAMES:
            frame = []
            delta, busy = self.tick(root, frame, -1 if top["cam"] else -2, 0, (), 0)
            yield root.time, frame
            if root.time == top["length"] - 1 and busy:
                delta = 0
            root.time += delta
            f += 1
        require(root.time >= top["length"], "a sequence that does not end")
        self.finished = root

    def outgoing(self, ticks):
        """Advance live children while the camera stays at its last key.

        Consume play() first. There are no new root commands in the wipe.
        A run of this method consumes the remaining state of those parts.
        """
        root = self.finished
        top = root.seq
        last = (top["handle"], top["length"] - 1, -1 if top["cam"] else -2, 0, (), top)
        for _ in range(ticks):
            if not root.child:
                return
            frame = [last]
            for track in top["live"]:
                if track in root.child and self.tick_part(root.child[track], frame, 0, track, 0) == 2:
                    del root.child[track]
            yield last[1], frame


archive = lru_cache(None)(Archive)


def media(name, n):
    return archive(name).file(n)


@lru_cache(None)
def common():
    return media("TRICMN", 1)


class Sequence:
    """The sprites of one sequence's tracks."""

    def __init__(self, c, seq):
        self.c, self.seq, self.length = c, seq, seq["length"]
        self.samples = {}

    def sample(self, track):
        """The track's sprite at every clock."""
        if track not in self.samples:
            s = np.zeros(self.length, SPRITE)
            self.bank = self.c.play_samples(self.seq["handle"], track, self.length, s.ctypes.data)
            self.samples[track] = s
        return self.samples[track]

    def times(self, track):
        return [t for t, _ in self.seq["cmds"][track]]


class Player:
    """Plays one file after another as the game does, with what it borrows."""
    timeline = Timeline

    code = "wide_play"  # of decomp/sp/matching/tests; what is made from this class may need more

    def __init__(self, tmp):
        self.sc = self.scanner(tmp)
        self.common = common()
        self.stages = [media("TRICMN", n)[0] for n in (2, 3, 4)]

    def scanner(self, tmp):
        return Scanner(tmp, self.code)

    def start(self, name):
        self.name, self.cutin = name, name not in ("TWP", "TRICMN")  # a cut-in has no camera

    def library(self, d, blocks):
        self.sc.c.clear_seqs()
        sources = [(d, blocks)] + ([] if self.cutin else [self.common])
        if self.name == "TWP":
            sources += [(s, [(TRIPLE + n, 0, len(s))]) for n, s in enumerate(self.stages)]
        return Library(self.sc, sources)

    def triples(self, lib):
        """((stage bank, sequence, attacker), its frames) of the triple attacks
        that play this TWP, for each place it can have among the three: TRICMN
        2 to 4 mount groups 0 to 5 of its bank 3, and it has no camera of its
        own. The weapons flagged for triple attacks (COMPDATA) name just these
        files."""
        if self.name != "TWP" or 3 not in lib.res or tops(lib):
            return
        for stage in range(len(self.stages)):
            for index in TRIPLE_TOPS:
                for member in range(3):
                    frames = self.timeline(lib)
                    frames.member = member
                    yield (TRIPLE + stage, index, member), frames.play(lib.seq(TRIPLE + stage, index))


def library(sc, d, blocks, more=None):
    """One file, with TRICMN's common pictures unless `more` says otherwise."""
    sc.c.clear_seqs()
    return Library(sc, [(d, blocks), *([common()] if more is None else more)])


def tops(lib, all_=False):
    """(bank, index) of the file's own sequences: those with a camera, or all,
    for a cut-in."""
    d = lib.data
    return [(bank, index) for bank, (r, _, dd) in lib.res.items() if dd is d
            for index, s in enumerate(r.table[:-1]) if d[s + 1] or all_]


def frame_at(lib, seq, clock):
    """One frame of the sequence at that offset, or None."""
    top = next(lib.seq(*key) for key in tops(lib, True) if lib.res[key[0]][0].table[key[1]] == seq)
    return next((f for c, f in Timeline(lib).play(top) if c == clock), None)


def instances(frame):
    require(len(frame) <= INSTS, "a frame's parts")
    insts = (Inst * INSTS)()
    for i, q in enumerate(frame):
        insts[i].handle, insts[i].time, insts[i].owner, insts[i].owner_track = q[:4]
    return insts, len(frame)


def shot(sc, frame, wide, half=HALF169, width=640, height=224):
    """The frame's sprites over a plain colour, as 4:3 or (wide) 16:9 has them,
    `half` scene units to either side."""
    rgb = np.zeros((height, width, 3), np.float32)
    n = sc.c.shot_frame(*instances(frame), 1.0, wide, half, width, height, (ct.c_float * 3)(*BG), rgb.ctypes.data)
    require(n >= 0, "shot_frame")
    return rgb
