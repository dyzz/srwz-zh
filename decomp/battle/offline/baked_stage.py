"""Rebase captured formations onto a private Z or The Best stage fixture.

Only the formation describes the intended shot. Choosing an analogous actor
or pilot is not proof that this team exists in a save. Keep substitutions
in each receipt. File numbers, script contents, scene initialization and
pointer tables always come from the selected edition.
"""
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import struct

from script_assets import EDITION, require, sp_numbers


def read(b, at, fmt="I"):
    return struct.unpack_from("<" + fmt, b, at)[0]


def put(b, at, v, fmt="I"):
    struct.pack_into("<" + fmt, b, at, v)


def table(folder, key, size):
    name = key + ".BIN"
    raw = (folder / name).read_bytes()
    manifest = json.loads((folder / "manifest.json").read_bytes())
    require(sha256(raw).hexdigest() == manifest["tables"][name] and len(raw) % size == 0, name)
    return [raw[i:i + size] for i in range(0, len(raw), size)]


class Stage:
    def __init__(self, args, formations, weapons, plan):
        require(EDITION in ("original", "best"), "a mainline stage")
        self.formations = formations
        self.plan = plan
        self.source = args.inputs.parent
        self.mem = args.stage / "init.mem"
        self.seed = (args.stage / "start.ctx").read_bytes()
        self.seed_hash = sha256(self.mem.read_bytes()).hexdigest()
        require(len(self.seed) == 4256 and all(r[0] == 18 for r in weapons.values()), "mainline BattleContext")
        self.mapping = sp_numbers()
        self.bg = {s: n for (name, n), (s, _) in self.mapping.items() if name == "TBG"}
        self.units = table(args.media, "SIRB", 12)
        self.pilots = table(args.media, "SIPI", 16)
        self.weapons = table(args.media, "SIWP", 8)
        self.source_units = table(args.sp_media, "SIRB", 12)
        self.source_pilots = table(args.sp_media, "SIPI", 16)
        self.source_weapons = table(args.sp_media, "SIWP", 8)
        require(len(self.units) * 21 == len(self.weapons), "21 weapon slots per unit")
        self.slots, self.robots, self.faces = defaultdict(list), defaultdict(list), defaultdict(list)
        for i, row in enumerate(self.weapons):
            n = read(row, 0, "H")
            if n and n in weapons and weapons[n][5] > 64:
                self.slots[n].append(divmod(i, 21))
        for u, row in enumerate(self.units):
            self.robots[self.number("TRB", read(row, 0, "H"))].append(u)
        for i, row in enumerate(self.pilots):
            n = read(row, 0, "h")
            self.faces[self.number("TCI", n) if n >= 0 else -1].append(i)

    def number(self, name, n):
        return self.mapping.get((name, n), (-1000, None))[0]

    @lru_cache(None)
    def unit(self, old, slot=-1, weapon=None):
        """Prefer the same graphic, then the unit with the nearest matching loadout."""
        raw = self.source_units[old]
        robot = read(raw, 0, "H")

        def score(pair):
            u, s = pair
            item = self.units[u]
            common = sum(
                self.number("TWP", read(self.weapons[21 * u + j], 0, "H"))
                == read(self.source_weapons[21 * old + j], 0, "H") != 0 for j in range(21))
            return (self.number("TRB", read(item, 0, "H")) == robot, common, s == slot,
                    item[4:] == raw[4:], -abs(u - old), -u)

        choices = self.slots[weapon] if weapon else [(u, -1) for u in self.robots[robot]]
        return max(choices, key=score, default=None)

    @lru_cache(None)
    def pilot(self, old):
        if old < 0:
            return old
        raw = self.source_pilots[old]

        def score(j):
            row = self.pilots[j]
            split = self.number("TICI", read(row, 6, "h")) == read(raw, 6, "h") or row[6:8] == raw[6:8]
            return split, row[8:] == raw[8:], row[8:10] == raw[8:10], -abs(j - old), -j

        return max(self.faces[read(raw, 0, "h")], key=score, default=None)

    def context(self, n, triple, alias=None):
        sp = self.number("TWP", n)
        notes = dict(sp=sp, fallback=[], players=[])
        fallback = notes["fallback"]
        source = str(sp)
        if source not in self.formations:
            source = "248" if triple else "74"
            fallback.append("template")
        job = self.formations[source]
        raw = (self.source / job["path"]).read_bytes()
        require(len(raw) == 4296 and sha256(raw).hexdigest() == self.plan[source]["start"], "formation input")
        ctx = bytearray(self.seed)
        # Eight table pointers in Z versus ten in SP. Leave the stage
        # trailer intact and select only the requested opening turn.
        ctx[64:4244] = raw[80:4260]
        selected, side = read(ctx, 3328 + 256), read(ctx, 3328 + 276)
        require(side == 0 and selected <= 3, "selected turn")
        attack = 3328 + 16 * selected
        leader, slot = ctx[attack], ctx[attack + 4]
        require(leader < 8, "source slot")
        ctx[4244] = side
        put(ctx, 4240, 1)
        for team in (0, 1):
            base = 64 + 1628 * team
            back = read(ctx, base + 1612)
            if back not in self.bg:
                fallback.append(["bg", back])
            put(ctx, base + 1612, self.bg.get(back, read(self.seed, base + 1612)))
            for m in range(8):
                a = base + 8 + 200 * m
                old = read(ctx, a + 192, "h")
                if old < 0:
                    continue
                if team == side and m == leader:
                    v, j = alias or self.unit(old, slot, n)
                    require((v, j) in self.slots[n], "weapon slot")
                    ctx[attack + 4] = j
                    notes.update(unit=v, slot=j)
                elif (mapped := self.unit(old)) is not None:
                    v = mapped[0]
                else:
                    fallback.append(["trb", team, m, old])
                    v = read(self.seed, base + 8 + 192, "H")
                put(ctx, a + 192, v, "h")
                trb = read(self.units[v], 0, "H")
                if self.number("TRB", trb) != read(self.source_units[old], 0, "H"):
                    fallback.append(["actor", team, m, old, v])
                pilots = []
                for z in range(7):
                    offset = a + 28 + 24 * z
                    original = read(ctx, offset, "h")
                    if original == 0 and z >= ctx[a + 195]:
                        put(ctx, offset + 4, 0)
                        continue
                    p = self.pilot(original)
                    if p is None:
                        fallback.append(["pilot", team, m, z, original])
                        p = read(self.seed, base + 8 + 28, "h")
                    put(ctx, offset, p, "h")
                    put(ctx, offset + 4, read(self.seed, base + 8 + 32) if z == 0 else 0)
                    if z < ctx[a + 195]:
                        pilots.append([original, p])
                notes["players"].append([team, m, old, v, trb, pilots])
        require("unit" in notes, "no selected attacker")
        return ctx, notes
