"""Execute a shot on the baked disc probe, keeping receipts and optional contact sheets.

The private input plan points to captured contexts just before phase_prepare.
For SP only the table addresses in those contexts are rebased to the new bootstrap.
For Z and The Best, --stage supplies a matching private stage bootstrap and
--sp-media supplies formation reference tables. See baked_stage.py.
The bootstrap and every SEG must match. The source ISO is read separately
by baked_media.py. No emulator or game assets are needed in this directory.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import time

import numpy as np
from PIL import Image

from baked_media import ASSETS, EDITION
from baked_stage import Stage
from script_assets import Archive

KEYS = "n end turn loads first last frames drew calls times sequences submits peak size total".split()
THUMB = np.dtype([("key", "<i4", (8,)), ("pixels", "u1", (112, 320, 4))])
PROGRAM = Path(__file__).resolve()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return sha256(data).hexdigest()


def word(data, at):
    return struct.unpack_from("<I", data, at)[0]


def prefix(path, media):
    sp = EDITION == "sp"
    first = 18 if sp else 17
    with path.open("rb") as f:
        f.seek({"sp": 0x5A2C30, "original": 0x5239B0, "best": 0x5241B0}[EDITION])
        data = f.read(80 if sp else 64)
        found = set()
        for offset, key in struct.iter_unpack("<II", data):
            if first <= key < first + len(ASSETS):
                name = ASSETS[key - first]
                seg = (media / (name + ".SEG")).read_bytes()
                f.seek(offset)
                check(seg == f.read(len(seg)), f"{path}: {name}.SEG")
                found.add(name)
        check(len(found) == len(ASSETS), "incomplete sector tables")
    return data


def change(ctx, scene=None, branch=None):
    """Override result or terrain in a private context only, as in setup_hit."""
    base = {4296: 80, 4256: 64}[len(ctx)]
    turn = base + 3264
    side = word(ctx, turn + 276)
    check(side in (0, 1), "side")
    if scene is not None:
        for j in (0, 1):
            struct.pack_into("<I", ctx, base + 1608 + 1628 * (j ^ side), int(not scene & (2 >> j)))
    if branch:
        if base == 80:
            ctx[4272] = 0  # do not recompute demo damage
        count = word(ctx, turn + 268)
        check(1 <= count <= 3, "number of targets")
        for j in range(count):
            h = turn + 64 + 32 * j
            ctx[h + 5] = ctx[h + 7] = ctx[h + 8] = 0
            ctx[h + 17], ctx[h + 25], ctx[h + 26] = {
                1: (0, 0, 1), 2: (2, 0, 0), 3: (1, 1, 0), 4: (0, 0, 0)
            }[branch]
            hp = word(ctx, base + 8 + 1628 * (side ^ 1) + 200 * ctx[h] + 180)
            check(0 < hp < 2000000, "target HP")
            struct.pack_into("<I", ctx, h + 20, hp if branch == 4 else min(100, hp - 1) if branch == 1 else 0)


def target_team(ctx, template, rear=None):
    """Use a captured three-member opponent in an all-target shot.

    Keep the selected attack, turn type and existing actors. Copy the
    opponent and its three HitInfo records together. Changing the count
    alone gives the other two hits the leader's member number.
    """
    check(len(ctx) == len(template) and len(ctx) in (4296, 4256), "team layout")
    base = 80 if len(ctx) == 4296 else 64
    turn = base + 3264
    side = word(ctx, turn + 276)
    check(side in (0, 1) and side == word(template, turn + 276), "team side")
    check(ctx[turn + 287] == 1 and not any(ctx[turn + 284:turn + 286])
          and word(ctx, turn + 268) == 1, "expected a single-target capture of an all-target attack")
    team = base + 1628 * (side ^ 1)
    check(word(template, team + 1620) == word(template, turn + 268) == 3, "three opponents")
    hits = turn + 64
    check(set(template[hits:hits + 96:32]) == {0, 1, 2}, "three distinct hit slots")
    offsets = [team + 8 + 200 * i + 192 for i in range(3)]
    ids = [struct.unpack_from("<h", template, pos)[0] for pos in offsets]
    check(min(ids) >= 0, "missing target member")
    if rear is not None:
        check(0 <= rear < 32768, "rear unit")
        ids[2] = rear
    source = base + 1628 * side
    add_wingmen = base == 80 and word(ctx, source + 1620) == 1
    if add_wingmen:
        check(word(template, source + 1620) == 3 and
              all(struct.unpack_from("<h", template, source + i)[0] >= 0 for i in (400, 600)),
              "missing normal formation")
    ctx[team:team + 1628] = template[team:team + 1628]
    # The SP demo changes *both* TeamInfo.background values when it
    # switches from a single target to a normal formation. Leaving one
    # at its simple-mode value makes the initial pan and later windows
    # onto the attacker's backdrop disagree, even with matching clocks.
    if base == 80:
        bg = source + 1612
        ctx[bg:bg + 4] = template[bg:bg + 4]
        # A single-target SP recording can come from the simple menu.
        # The normal menu keeps two allies, even when only the leader
        # fires. Their presence changes camera scrolling before the shot.
        if add_wingmen:
            ctx[source + 208:source + 608] = template[source + 208:source + 608]
            struct.pack_into("<I", ctx, source + 1620, 3)
    ctx[hits:hits + 96] = template[hits:hits + 96]
    struct.pack_into("<I", ctx, turn + 268, 3)
    struct.pack_into("<h", ctx, offsets[2], ids[2])
    return ids


def samples(path, folder, *, index_only=False):
    check(path.stat().st_size % THUMB.itemsize == 0, "incomplete thumbnail")
    data = np.fromfile(path, THUMB)
    check(len(data) > 0, "no camera frames")
    keys = data["key"].tolist()
    if index_only:
        # Hash the actual field before display scaling or JPEG encoding.
        # The central 3/4 of the 16:9 picture corresponds to the 4:3
        # aperture. The two edge digests localize differences between
        # runs of the same aspect. They don't establish visual quality.
        width = data["pixels"].shape[2] // 8
        rows = []
        for key, pixels in zip(keys, data["pixels"], strict=True):
            bands = (pixels[:, :width], pixels[:, width:-width], pixels[:, -width:])
            hashes = [digest(band.tobytes()) for band in bands]
            rows.append(",".join([*map(str, key), *hashes]))
        index = ("\n".join(rows) + "\n").encode("ascii")
        (folder / "samples.csv.gz").write_bytes(gzip.compress(index, compresslevel=1, mtime=0))
        path.unlink()
        return keys
    # Preserve the source field numbers. This is a single-field sample,
    # with the pixel aspect ratio corrected only for display.
    rows = (len(keys) + 3) // 4
    sheet = Image.new("RGB", (4 * 320, rows * 180))
    for i, img in enumerate(data["pixels"]):
        rgb = Image.fromarray(img[:, :, :3]).resize((320, 180), Image.Resampling.BILINEAR)
        sheet.paste(rgb, (i % 4 * 320, i // 4 * 180))
    check(sheet.height <= 65500, "contact sheet too tall")
    sheet.save(folder / "sheet.jpg", quality=94, subsampling=0)
    path.unlink()
    return keys


# Logs from the same dispatch as the camera clocks. Keep the four traces
# together in the receipt, including empty actor and release traces.
EDGE_LOGS = {
    "SHADOW_OWNERS": ("shadows", b"offline shadow owners 1"),
    "SHADOW_WITNESSES": ("witnesses", b"offline shadow witnesses 1"),
    "MOTION_BODIES": ("bodies", b"offline edge bodies 1"),
    "SHADOW_RELEASES": ("releases", b"offline shadow releases 1"),
}


def start_edges(folder, env):
    for option, (name, _) in EDGE_LOGS.items():
        path = folder / name
        path.unlink(missing_ok=True)
        env[option] = str(path)


def save_edges(folder, log):
    for name, marker in EDGE_LOGS.values():
        check(marker in log.splitlines() and (folder / name).is_file(), f"missing {name} trace")
    for name, _ in EDGE_LOGS.values():
        text_table(folder / name)


def text_table(path):
    data = path.read_bytes()
    path.with_suffix(".csv.gz").write_bytes(gzip.compress(data, compresslevel=1, mtime=0))
    path.unlink()
    return data.splitlines()


def artifacts(folder, inputs):
    """Tie the cached counts to the actual images, trace data and TRI stage.
    Missing or truncated outputs after a stopped replay must be regenerated.
    """
    files = ["routes.csv.gz", "roots.csv.gz", "call.ctx", "signature", "stderr"]
    if inputs["stride"]:
        files.append("samples.csv.gz" if inputs.get("sample_index") else "sheet.jpg")
    if inputs.get("ground"):
        files.append("ground.csv.gz")
    if inputs.get("edge_cache"):
        files.extend(name + ".csv.gz" for name, _ in EDGE_LOGS.values())
    if inputs.get("mounts"):
        files.append("mounts.csv.gz")
    if inputs["textures"]:
        files.append("textures.csv.gz")
    return {name: digest((folder / name).read_bytes()) for name in files}


def intact(folder, row):
    try:
        return row["artifacts"] == artifacts(folder, row["inputs"])
    except (FileNotFoundError, KeyError):
        return False


def cut_requests(log, catalog):
    """Resolve actual read requests with the selected edition's SEG extents.
    A request alone is no evidence of drawing the portrait.
    """
    result = []
    for row in log.splitlines():
        if row.startswith(b"offline cut "):
            _, _, field, archive, start, size = row.split()
            key = archive.decode("ascii"), int(start), int(size)
            check(key in catalog, f"cut-in outside media index {key!r}")
            result.append([int(field), key[0], catalog[key]])
    return result


def textures(rows):
    """Check the bounded binding diagnostics and return totals for the whole turn."""
    check(rows, "missing end of texture trace")
    label, *values = rows[-1].split(b",")
    check(label == b"total" and len(values) == 3, "incomplete texture trace")
    draws, unresolved, unknown = map(int, values)
    check(0 <= unresolved and 0 <= unknown and unresolved + unknown <= draws, "texture totals")
    check(len(rows) - 1 == min(128, unresolved), "incomplete texture examples")
    for r in rows[:-1]:
        check(len(list(map(int, r.split(b",")))) == 17, "texture example")
    return dict(draws=draws, unresolved=unresolved, unknown=unknown, examples=len(rows) - 1)


class DemoMenu:
    """Replay the SP gallery's selection before the battle entry point.

    At 0x4405FC the pilot's table may cause two more draws. The idle
    animation at 0x3E6D30 also has a conditional draw. Only the starting
    state and number of idle polls are needed from the menu, once per
    mode. Never read a result from the shot being predicted.
    """
    BASE = 0x4A0000
    PILOTS = 0x1F50

    # The menu calls one short condition for each possible scenario
    # number (1..106). Read only the condition section of the SP snapshot.
    # The wider 1..107 range is used only by the first, unfiltered draw.
    FIRST = 0x43DBB0
    END = 0x4405C0

    def scenarios(self, address):
        check(self.FIRST <= address < self.END and address % 16 == 0, "scenario filter address")
        if address not in self.filters:
            offset = address - self.FIRST
            ops = [word(self.code, i) for i in range(offset, min(offset + 96, len(self.code)), 4)]
            self.filters[address] = tuple(i for i in range(1, 107) if self.accepts(ops, i))
        check(self.filters[address], "empty scenario selection")
        return self.filters[address]

    @staticmethod
    def accepts(ops, number):
        """Evaluate just the SP pilot predicates. The only load is the initial
        signed halfword. Local arithmetic, forward branches and return only.
        Branches and jr execute the instruction in their delay slot.
        """
        check(ops and ops[0] in (0x84820000, 0x84830000, 0x84840000), "scenario argument")
        reg = [0] * 6
        reg[ops[0] >> 16 & 31] = number
        pc, pending = 1, None
        while pc < len(ops):
            ins = ops[pc]
            dest, pending = pending, None
            op, s, t = ins >> 26, ins >> 21 & 31, ins >> 16 & 31
            pc += 1
            if ins == 0x03E00008:
                pending = -1
            elif ins:
                check(s < 6 and t < 6, "scenario register")
                x, y = reg[s], reg[t]
                value = ins & 65535
                signed = (value ^ 32768) - 32768
                if op in (4, 5, 6):  # beq, bne, blez
                    check(signed > 0, "scenario branch")
                    if (x == y, x != y, x <= 0)[op - 4]:
                        pending = pc + signed
                elif op == 0:
                    d, fn = ins >> 11 & 31, ins & 63
                    check(0 < d < 6 and fn in (4, 43, 45), "scenario arithmetic")
                    if fn == 4:
                        reg[d] = (y << (x & 31)) & 0xFFFFFFFF
                    elif fn == 43:
                        reg[d] = int((x & 0xFFFFFFFF) < (y & 0xFFFFFFFF))
                    else:
                        reg[d] = x + y
                elif op in (9, 25):
                    reg[t] = x + signed
                elif op == 10:
                    reg[t] = int(x < signed)
                elif op == 11:
                    reg[t] = int((x & 0xFFFFFFFF) < (signed & 0xFFFFFFFF))
                elif op == 12:
                    reg[t] = x & value
                elif op == 14:
                    reg[t] = x ^ value
                else:
                    raise ValueError(f"unsupported scenario condition {ins:08x}")
                check(reg[0] == 0, "scenario register zero")
            if dest is not None:
                check(pending is None, "scenario delay slot")
                if dest == -1:
                    check(reg[2] in (0, 1), "scenario result")
                    return bool(reg[2])
                pc = dest
        raise ValueError("incomplete scenario filter")

    def __init__(self, path, bootstrap, mode, reference):
        raw = reference.read_bytes()
        ref = json.loads(raw)
        check(ref["bootstrap"] == bootstrap and ref["mode"] == mode, "menu bootstrap")
        self.trace = digest(raw)
        self.before, self.steps = ref["before"], ref["steps"]
        check(0 <= self.before < 1 << 64 and 0 < self.steps < 1000, "menu timing")
        with path.open("rb") as f:
            f.seek(self.FIRST)
            self.code = f.read(self.END - self.FIRST)
            self.filters = {}
            f.seek(self.BASE)
            self.rom = f.read(65536)
            self.multiplier, = struct.unpack_from("<Q", self.rom, 0xD9A8)
            f.seek(0x472E80)
            f.seek(word(f.read(4), 0) + 168)
            state, = struct.unpack("<Q", f.read(8))
            f.seek(0x5A2C30 + 4292)
            scenario, = f.read(1)
        count, predicted, number = self.select(ref["pilot"])
        check(number == scenario, "menu scenario mismatch")
        check(count == ref["choices"] and predicted == ref["actual"] == state, "menu draw mismatch")

    def predict(self, pilot):
        return self._draws(pilot)[:2]

    def select(self, pilot):
        choices, state, number, predicate, pick = self._draws(pilot)
        if predicate:
            allowed = self.scenarios(predicate)
            number = allowed[pick % len(allowed)]
        return choices, state, number

    def _draws(self, pilot):
        check(0 <= pilot < 1024, "pilot table")
        count, table = struct.unpack_from("<b3xI", self.rom, self.PILOTS + pilot * 8)
        state = self.before

        def draw():
            nonlocal state
            state = (state * self.multiplier + 1) & ((1 << 64) - 1)
            return (state >> 32) & 0x7FFFFFFF

        choices = 1
        predicate = pick = 0
        number = 1 + draw() % 107
        if count >= 2 and table:
            offset = table - self.BASE
            check(0 <= offset and offset + 4 * count <= self.PILOTS, "pilot choice table")
            choices += 1
            predicate = word(self.rom, offset + 4 * (draw() % count))
            if predicate:
                choices += 1
                pick = draw()
        for _ in range(self.steps):
            if draw() % 120 == 0:
                draw()
        return choices, state, number, predicate, pick


def demo_source(plan, n):
    """A synthetic formation must use the mode of the team it was built from."""
    job = plan[str(n)]
    source = plan[job["formation"] or job["donor"] or str(n)]
    check(source["mode"] in ("simple", "normal"), "demo source")
    if job["formation"]:
        check(source["mode"] == "normal", "demo formation")
    return source


def demo_formation(ctx, team):
    """Reproduce the post-menu substitution in the injected entry.

    Only the leader unit and weapon slot are changed during this check.
    Copying its whole UnitInfo from a single battle changes the pilot,
    voice selections and subsequent script timing.
    """
    check(len(team) == len(ctx) == 4296, "formation context")
    for data in (ctx, team):
        check(word(data, 3600) == word(data, 3620) == data[3344] == 0, "formation leader")
        check(word(data, 3608) == 3, "formation size")
    result = bytearray(team)
    result[280:282] = ctx[280:282]
    result[3348] = ctx[3348]
    return result


def probe_environment():
    """Keep the OS settings needed by the native simulator. In particular,
    never let a previous experiment select a sensitivity run, replace the
    RNG seed, write a trace elsewhere or change the renderer.
    """
    return {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "SIM_CPU_FRACTION") if k in os.environ}


class Review:
    def __init__(self, args):
        self.args = args
        self.inputs = json.loads(args.inputs.read_bytes())
        with (PROGRAM.parent / "inputs/plan.csv").open() as f:
            self.plan = {r["n"]: r for r in csv.DictReader(f)}
        self.manifest = json.loads((args.media / "manifest.json").read_bytes())
        self.weapons = {r[2]: r for r in self.manifest["members"] if r[1] == "TWP"}
        self.cut_index = {(name, lo, hi - lo): n for _, name, n, lo, hi, *_ in self.manifest["members"]
                          if name in ("TCI", "TICI")}
        self.build = digest(args.sim.read_bytes())
        self.media = digest((args.media / "manifest.json").read_bytes())
        self.voices = args.media.parent / "voice.msh"
        self.voice_hash = digest(self.voices.read_bytes())
        check(self.voice_hash == self.manifest["voice"], "voice lengths")
        self.seeds = {}
        self.menus = {}
        menu = getattr(args, "demo_menu", None)
        check(not menu or EDITION == "sp", "menu prediction is SP only")
        self.stage = None
        tool = PROGRAM.read_bytes()
        if EDITION == "sp":
            check(args.simple and args.normal and not args.stage and not args.sp_media, "SP needs --simple and --normal")
            check(all(r[0] == 19 for r in self.weapons.values()), "SP weapon bank")
            for mode, path in (("simple", args.simple), ("normal", args.normal)):
                self.seeds[mode] = (path, prefix(path, args.media), digest(path.read_bytes()))
                if menu:
                    self.menus[mode] = DemoMenu(path, self.seeds[mode][2], mode, menu / f"{mode}.json")
        else:
            check(args.stage and args.sp_media and not args.simple and not args.normal, "Z needs --stage and --sp-media")
            self.stage = Stage(args, self.inputs, self.weapons, self.plan)
            check(self.stage.seed[:64] == prefix(self.stage.mem, args.media), "stage table addresses")
            self.inputs = {str(n): None for n in self.stage.slots}
            self.arc = Archive("TWP")
            tool += PROGRAM.with_name("baked_stage.py").read_bytes()
        self.program = digest(tool)
        self.index = (args.media / "SIWP.BIN").read_bytes()
        check(digest(self.index) == self.manifest["tables"]["SIWP.BIN"], "SIWP")
        self.opponent = getattr(args, "target_team", None)
        self.rear = getattr(args, "rear_unit", None)
        if self.rear is not None:
            robots = (args.media / "SIRB.BIN").read_bytes()
            check(digest(robots) == self.manifest["tables"]["SIRB.BIN"], "SIRB")
            check(self.opponent is not None and 0 <= self.rear < len(robots) // 12, "rear unit requires a team")
        args.out.mkdir(parents=True, exist_ok=True)

    def member(self, n):
        row = self.weapons[n]
        data = (self.args.media / f"{row[0]}-{row[3]}.dat").read_bytes()
        check(digest(data) == row[-1], f"{n} member")
        return data

    def context(self, n, alias=None, notes=None):
        ctx, boot, seed, mode, u, slot = self.capture(n, alias, notes)
        if self.opponent is not None:
            template = {}
            other, boot, seed, mode, _, _ = self.capture(self.opponent, notes=template)
            check(mode == "normal", "opponent needs a normal battle")
            ids = target_team(ctx, other, self.rear)
            if len(ctx) == 4296:
                ctx[:80] = other[:80]
                if menu := self.menu_input(n, mode):
                    ctx[4292] = menu["scenario"]
            if notes is not None:
                notes.update(target_team=self.opponent, targets=ids, rear_unit=self.rear)
                if template:
                    notes["opponent_source"] = template
            change(ctx, self.args.scene, self.args.branch)
        return ctx, boot, seed, mode, u, slot

    def capture(self, n, alias=None, notes=None):
        if self.stage:
            banks = {b for b, _, _ in self.arc.resources(n, self.member(n))}
            check(banks & {2, 3}, "attack bank")
            triple = 2 not in banks
            ctx, formation = self.stage.context(n, triple, alias)
            if notes is not None:
                notes.update(formation)
            change(ctx, self.args.scene, self.args.branch)
            return (ctx, self.stage.mem, self.stage.seed_hash, "normal" if triple else "simple",
                    formation["unit"], formation["slot"])
        job = self.inputs[str(n)]
        ctx = bytearray((self.args.inputs.parent / job["path"]).read_bytes())
        check(len(ctx) == 4296 and digest(ctx) == self.plan[str(n)]["start"], f"{n} context")
        mode = demo_source(self.plan, n)["mode"]
        if source := self.plan[str(n)]["formation"]:
            team = (self.args.inputs.parent / self.inputs[source]["path"]).read_bytes()
            check(digest(team) == self.plan[source]["start"], f"{n} formation context")
            ctx = demo_formation(ctx, team)
        boot, pointers, seed = self.seeds[mode]
        check(all(ctx[i:i + 4] == pointers[i:i + 4] for i in range(4, 80, 8)), "file ids")
        ctx[:80] = pointers
        # cue_b in build_timeline.c controls dialogue eligibility. Two
        # identical random streams can choose different lines if this byte
        # comes from the recording of another visit to the menu.
        if menu := self.menu_input(n, mode):
            ctx[4292] = menu["scenario"]
        selected = word(ctx, 3344 + 256)
        # AttackInfo sources[4], followed by three HitInfo targets. The
        # combo in 306 selects the last source, after its three partners.
        check(selected < 4, "source slot")
        shot = 3344 + selected * 16
        member = 88 + 1628 * word(ctx, 3344 + 276) + 200 * ctx[shot]
        u, slot = struct.unpack_from("<H", ctx, member + 192)[0], ctx[shot + 4]
        check((u, slot) == (job["u"], job["s"]), f"{n} source {u}/{slot}")
        if alias:
            u, slot = alias
            struct.pack_into("<H", ctx, member + 192, u)
            ctx[shot + 4] = slot
        check(struct.unpack_from("<H", self.index, (21 * u + slot) * 8)[0] == n, f"{n} SIWP")
        change(ctx, self.args.scene, self.args.branch)
        return ctx, boot, seed, mode, u, slot

    def menu_input(self, n, mode):
        if not self.menus or self.args.rng is not None:
            return None
        pilot = int(demo_source(self.plan, n)["p"]) & 65535
        menu = self.menus[mode]
        count, state, scenario = menu.select(pilot)
        return dict(trace=menu.trace, pilot=pilot, choices=count, state=state, scenario=scenario)

    def run(self, n, alias=None):
        a = self.args
        name = f"{n}-u{alias[0]}s{alias[1]}" if alias else str(n)
        dest = a.out / name
        dest.mkdir(exist_ok=True)
        details = {}
        ctx, boot, seed, mode, u, slot = self.context(n, alias, details)
        inputs = dict(bootstrap=seed, sim=self.build, media=self.media, voices=self.voice_hash,
                      tool=self.program, context=digest(ctx),
                      stride=a.stride, seed=a.rng, delay=a.voice_lag, format=a.format, textures=a.textures,
                      load_delays=a.estimate_loads, held_fields=a.held_fields)
        if a.ground:
            inputs["ground"] = True
        if getattr(a, "edge_cache", False):
            check(a.ground and a.format == 23 and not a.mounts, "edge cache requires a wide ground run")
            inputs["edge_cache"] = True
        if a.sample_index:
            inputs["sample_index"] = True
        if a.mounts:
            inputs["mounts"] = True
        if self.opponent is not None:
            inputs.update(target_team=self.opponent, rear_unit=self.rear)
        if menu := self.menu_input(n, mode):
            inputs["menu"] = menu
        saved = dest / "receipt.json"
        if saved.is_file():
            r = json.loads(saved.read_bytes())
            if (r["inputs"] == inputs and r.get("end") == 1 and intact(dest, r)
                    and r["n"] == n and r["weapon"] == self.weapons[n][-1]
                    and (dest / "call.ctx").read_bytes() == ctx
                    and (dest / "signature").read_text().strip() == r.get("signature")):
                return name, "cached", r["times"]
        row = self.weapons[n]
        if not self.stage:
            self.member(n)
        (dest / "call.ctx").write_bytes(ctx)
        env = dict(probe_environment(), MEDIA=str(a.media), ROUTES=str(dest / "routes"), TRI_TRACE="1",
                   BAKED_ROOTS=str(dest / "roots"), VOICE_TABLE=str(self.voices),
                   VOICE_LAG=str(a.voice_lag), SIGNATURE=str(dest / "signature"))
        if a.estimate_loads:
            env["BAKED_LOAD_DELAYS"] = "1"
        if a.ground:
            env["GROUND_TRACE"] = str(dest / "ground")
        if inputs.get("edge_cache"):
            start_edges(dest, env)
        if a.mounts:
            env.update(POSITIONS=str(dest / "mounts"), MOUNTED_POSITIONS="1")
        if a.textures:
            env["BAKED_TEXTURES"] = str(dest / "textures")
        if a.stride:
            env.update(BAKED_GALLERY=str(dest / "fields"), BAKED_STRIDE=str(a.stride),
                       BAKED_HOLD_FIELDS=str(a.held_fields))
        if a.rng is not None:
            env["RNG"] = str(a.rng)
        elif menu:
            env["RNG"] = str(menu["state"])
        cmd = [a.sim, boot, "30000", str(a.format), "a", dest / "call.ctx", str(n)]
        t = time.monotonic()
        result = subprocess.run(cmd, env=env, cwd=dest, capture_output=True)
        elapsed = time.monotonic() - t
        (dest / "stderr").write_bytes(result.stderr)
        check(result.returncode == 0, f"probe {result.returncode} {result.stderr[-128:]!r}")
        check((b"offline estimated loads v5" in result.stderr.splitlines()) == a.estimate_loads,
              "requested load timing does not match the probe")
        check(not any(x.startswith(b"offline near lag ") for x in result.stderr.splitlines()),
              "sensitivity run cannot be used as the primary probe")
        holds = [x for x in result.stderr.splitlines() if x.startswith(b"offline hold fields ")]
        expected = [f"offline hold fields {a.held_fields}".encode()] if a.stride and a.held_fields > 12 else []
        check(holds == expected, "requested hold sample limit does not match the probe")
        values = list(map(int, result.stdout.strip().split(b",")))
        check(len(values) == len(KEYS), "probe columns")
        stats = dict(zip(KEYS, values))
        check(stats["n"] == n and stats["end"] == 1 and stats["drew"] and stats["loads"], stats)
        stats["cut_requests"] = cut_requests(result.stderr, self.cut_index)
        if a.ground:
            stats["ground"] = len(text_table(dest / "ground"))
        if inputs.get("edge_cache"):
            save_edges(dest, result.stderr)
        if a.mounts:
            check(b"offline mounted positions 1" in result.stderr.splitlines(), "need mounted position support")
            stats["mounts"] = len(text_table(dest / "mounts"))
        if a.textures:
            stats["textures"] = textures(text_table(dest / "textures"))
        roots = text_table(dest / "roots")
        routes = text_table(dest / "routes")
        check(len(routes) == stats["calls"] and roots, "empty clock table")
        groups = sorted({tuple(map(int, line.split(b",")[1:3])) for line in roots})
        pics = samples(dest / "fields", dest, index_only=a.sample_index) if a.stride else []
        source = "stage-derived" if self.stage else self.plan[str(n)]["mode"]
        stats.update(inputs=inputs, source=source, edition=EDITION, mode=mode, owner=u, slot=slot,
                     weapon=row[-1], signature=(dest / "signature").read_text().strip(), groups=groups,
                     samples=pics, seconds=round(elapsed, 3))
        if details:
            stats["formation"] = details
        stats["artifacts"] = artifacts(dest, inputs)
        tmp = dest / "new.json"
        tmp.write_text(json.dumps(stats) + "\n")
        tmp.replace(saved)
        return name, len(pics), stats["times"], stats["seconds"]


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("sim", "inputs", "media", "simple", "normal", "out", "stage", "sp-media"):
        p.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=name in ("sim", "inputs", "media", "out"))
    p.add_argument("--workers", type=int, default=1, choices=range(1, 9))
    p.add_argument("--held-fields", type=int, default=12,
                   help="include moving child poses for 12 to 360 fields per camera wait (default 12)")
    p.add_argument("--stride", type=int, default=32, help="sample every N fields and at shot changes, 0 for clocks only")
    p.add_argument("--sample-index", action="store_true",
                   help="keep per-field left, center and right SHA-256 values instead of JPEG contact sheets")
    p.add_argument("--format", type=int, default=23, choices=(0, 23))
    p.add_argument("--scene", type=int, choices=range(4))
    p.add_argument("--branch", type=int, choices=(1, 2, 3, 4))
    p.add_argument("--rng", type=int)
    p.add_argument("--demo-menu", type=Path, help="SP only: predict scenario and random state from simple.json and normal.json")
    p.add_argument("--voice-lag", type=int, default=0)
    p.add_argument("--only", nargs="+", type=int)
    p.add_argument("--estimate-loads", action="store_true",
                   help="advance the background during estimated disc waits (approximate SW timing)")
    p.add_argument("--ground", action="store_true", help="record submitted shadows for baked_ground.py")
    p.add_argument("--edge-cache", action="store_true",
                   help="record actor presence and shadow traces for baked_edges.py on the same 16:9 pass")
    p.add_argument("--mounts", action="store_true", help="record actor positions including TRICMN for baked_mounts.py")
    p.add_argument("--textures", action="store_true", help="trace texture and palette lookups of submitted sprites")
    p.add_argument("--slots", action="store_true", help="exercise every associated unit and slot")
    p.add_argument("--target-team", type=int, help="use this normal shot's three opponents for an all-target weapon")
    p.add_argument("--rear-unit", type=int, help="substitute this edition's unit in the third target slot")
    args = p.parse_args()
    if args.edge_cache:
        if args.format != 23 or args.mounts:
            p.error("--edge-cache needs --format 23 without --mounts")
        args.ground = True
    if args.sample_index and args.stride <= 0:
        p.error("--sample-index requires a positive --stride")
    if not 12 <= args.held_fields <= 360 or (not args.stride and args.held_fields != 12):
        p.error("--held-fields requires 12 to 360 and sampling enabled for values above 12")
    return args


def main():
    args = arguments()
    check(args.stride >= 0, "stride")
    review = Review(args)
    todo = {n: [None] for n in (args.only or sorted(map(int, review.inputs)))}
    if args.slots:
        primary = {n: review.context(n)[4:] for n in todo}
        for i, (n,) in enumerate(struct.iter_unpack("<H6x", review.index)):
            if n in todo:
                k = divmod(i, 21)
                if k != primary[n]:
                    todo[n].append(k)
    failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(review.run, n, slot): (n, slot) for n, slots in todo.items() for slot in slots}
        for i, done in enumerate(as_completed(pending), 1):
            try:
                print(i, len(pending), *done.result(), flush=True)
            except Exception as e:
                failed += 1
                print("ERROR", pending[done], repr(e), flush=True)
    if failed:
        raise SystemExit(f"{failed} incomplete")


if __name__ == "__main__":
    main()
