"""Check menu EE traces against original, linked and host builds of the SP C."""

import argparse
import csv
import ctypes as ct
import gzip
import json
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from capture_menu import (
    MATCHING,
    FLAGS,
    STATE,
    FRAME,
    SCENE,
    ROUTES,
    REJECTED,
    V4_STATES,
    VALIDATE,
    image,
    confirmation,
    menu_symbols,
)
from check_setup import SetupReplay, setup_oracle, eq, field, mem, part, configuration
from replay import CASES


sys.path.insert(0, str(MATCHING))
from match import joined_ranges, rows  # noqa: E402
from menu_graph import inspect_menu  # noqa: E402

UNITS = "frame mask visibility dispatch confirm viewer menu reset pop requests transition launch".split()
TICK = 0x431C80
DISPATCH = 0x432048
TRANSITION = 0x432090
REQUIRED = {
    "copilot_leader": (9, "adjust_pilot pilot_handler"),
    "copilot_first": (9, "adjust_pilot pilot_handler"),
    "copilot_second": (9, "adjust_pilot pilot_handler"),
    "copilot_support": (9, "actions_handler pilot_handler"),
    "pilot_then_weapon": (10, "needs_weapon choose_pilot"),
    "wing_pages": (
        11,
        "unit_handler pilot_handler mode_handler toggle_member toggle_support",
    ),
    "tri_toggles": (0, "toggle_side_actions accept_selection"),
    "guard_pair": (0, "toggle_extra"),
    "guard_single": (13, "toggle_extra"),
    "change_side": (0, "change_background"),
    "music_left": (6, "audio_options_handler viewer_unit"),
    "clear_guard": (13, "clear_position apply_menu"),
    "support_pilot": (9, "set_position"),
    "support_weapon": (10, "set_position"),
    "support_mode": (11, "set_position"),
    "support_pair": (7, "set_position"),
    "formation_second": (12, "set_formation"),
    "formation_third": (12, "set_formation"),
    "wing_shortcuts": (0, "adjust_unit adjust_pilot adjust_mode"),
    "partner_set": (7, "set_partner"),
    "view_left": (0, "set_background"),
    "view_right": (0, "set_background"),
    "swap_units": (8, "swap_units"),
    "swap_pilots": (9, "source_position source_sub swap_pilots"),
    "pilot_set": (9, "selected_pilot choose_pilot set_pilot needs_weapon"),
    "toggles": (
        0,
        "change_background toggle_side_actions toggle_member toggle_support toggle_extra",
    ),
    "wing_toggle": (0, "toggle_member toggle_support"),
    "guard_toggle": (0, "toggle_extra"),
    "quick_unit": (0, "adjust_unit set_partner"),
    "quick_pilot": (0, "adjust_pilot"),
    "quick_mode": (0, "adjust_mode"),
    "quick_formation": (0, "adjust_formation set_formation"),
    "quick_team": (0, "adjust_team set_team"),
    "quick_music": (0, "adjust_track set_track"),
    "team_set": (14, "team_choice set_team"),
    "music_set": (6, "selected_track set_track"),
    "formation_set": (12, "formation_choice set_formation"),
    "support_unit": (8, "set_position"),
    "support_quick": (13, "adjust_unit set_partner apply_menu"),
}
CODES = {
    **{k: v[0] for k, v in REQUIRED.items()},
    "items": 2,
    "save_cancel": 4,
    "load_cancel": 3,
    "audio_options": 5,
    "music": 6,
    "partner": 7,
    "unit_back": 8,
    "pilot_back": 9,
    "weapon_back": 10,
    "weapon_set": 10,
    "history": 10,
    **{
        case: 0
        for case in (
            "clear_first",
            "clear_second",
            "clear_defender",
            "clear_support",
            "tri_first",
            "tri_second",
        )
    },
    "mode": 11,
    "formation": 12,
    "support": 13,
    "support2": 13,
    "team": 14,
    "exit": 2,
    "start": 1,
    "reject": 1,
    "unit_undo": 8,
    "pilot_undo": 9,
}


def oracle(td):
    out = Path(td) / "menu.dylib"
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Wno-unused-parameter",
            "-Werror",
            "-O2",
            "-shared",
            "-fPIC",
            "-I",
            str(MATCHING),
            str(Path(__file__).with_name("menu_oracle.c")),
            *(str(MATCHING / (s + ".c")) for s in UNITS),
            "-o",
            str(out),
        ],
        check=True,
    )
    lib = ct.CDLL(str(out))
    lib.choice_bytes.restype = ct.c_void_p
    lib.frame_oracle.argtypes = [ct.c_int, ct.c_int, ct.c_int, ct.c_void_p]
    lib.reset_pop.argtypes = [ct.c_void_p]
    return lib


def code_check(ee, disc, ranges):
    """No patch masks. Compare v4 RAM with v4 disc and enumerate changes vs JP."""
    changes = []
    for addr, linked in ranges.items():
        start = addr - 0x100000
        actual = ee[start : start + len(linked)]
        eq(actual, disc[start : start + len(linked)], f"loaded EE {addr:#x}")
        for i in range(0, len(linked), 4):
            if actual[i : i + 4] != linked[i : i + 4]:
                changes.append(
                    (hex(addr + i), linked[i : i + 4].hex(), actual[i : i + 4].hex())
                )
    return changes


def top(st):
    if st[9] >= 8 or st[1 + st[9]] >= 16:
        raise ValueError(f"bad stack {st[:10].hex()}")
    return st[1 + st[9]]


def check_tick(lib, group, targets, selection, stats, validation):
    first = group[0]
    dispatch = part(group, DISPATCH)
    start = mem(first, STATE)
    menu = top(start)
    ident = field(dispatch, "s0") & 255
    eq(ident, menu, "entry stack and s0")
    eq(top(mem(dispatch, STATE)), menu, "stack at jalr")
    eq(field(dispatch, "v0"), targets[menu], "indirect call target")
    handler = group[group.index(dispatch) + 1]
    eq(field(handler, "pc"), targets[menu], "entered function")
    eq(field(handler, "ra"), 0x432050, "link and delay slot")
    eq(field(handler, "a0"), field(dispatch, "s1"), "cursor argument")
    tail = part(group, 0x432050)
    panels = part(group, 0x432000)
    eq(field(dispatch, "s1"), field(panels, "v0"), "panel result")
    phase = mem(first, FLAGS)[16]
    overlay = mem(panels, FLAGS)[8]
    eq(mem(first, FLAGS)[0], 1, "normal viewer")
    eq(field(first, "gp"), 0x4D2870, "GP")
    eq(field(first, "ra"), 0x143F3C, "viewer caller")
    ct.memmove(
        (ct.c_ubyte * 382).in_dll(lib, "frame_default"), mem(first, "@625000:382"), 382
    )
    state = (ct.c_ubyte * 352).in_dll(lib, "viewer_state")
    ct.memmove(state, start, 352)
    ct.c_ubyte.in_dll(lib, "transition_state").value = phase
    if menu == 1:
        ct.c_int.in_dll(lib, "check_error").value = validation[0]
    events = lib.frame_oracle(
        field(first, "a0"), field(panels, "v0"), overlay, mem(panels, FRAME)
    )
    pcs = [field(x, "pc") for x in group]
    eq(
        events & 7,
        (0x431FD4 in pcs) + 2 * (0x431FEC in pcs) + 4 * pcs.count(0x431FF8),
        "background, focus and panels",
    )
    eq(events & 24, 24 if overlay == 1 else 0, "overlay path")
    eq(ct.c_int.in_dll(lib, "callback_id").value, menu, "C dispatch")
    for name, pc in (
        ("copied", 0x431F84),
        ("prepared", 0x431FA0),
        ("view_frame", DISPATCH),
    ):
        eq(
            bytes((ct.c_ubyte * 382).in_dll(lib, name)),
            mem(part(group, pc), FRAME),
            name,
        )
    if menu == 1:
        eq(bytes(state), mem(tail, STATE), "confirm result")
    if menu in (7, 8, 9) and start[0] == 0:
        offset = 192 if menu == 9 else 32
        if not start[offset + 158]:
            eq(
                mem(tail, STATE)[offset : offset + 158],
                mem(dispatch, selection),
                "backup",
            )
            eq(mem(tail, STATE)[offset + 158], 1, "backup present")
            stats["copies"] += 1
    if menu == 13 and start[0] == 0:
        if start[12] not in (3, 4, 6):
            raise ValueError("invalid support position")
    eq(pcs.count(0x431F98), int(phase != 0), "transition mask")
    for pc in (0x432014, 0x43201C, 0x432024):
        eq(pcs.count(pc), int(overlay == 1), f"overlay call {pc:x}")
    # 0x432050 calls the finisher. Its delay slot forwards the handler result.
    finished = part(group, 0x432058)
    eq(field(group[group.index(tail) + 1], "pc"), 0x414CF0, "finish entry")
    eq(
        field(group[group.index(tail) + 1], "a0"),
        field(tail, "v0"),
        "handler cursor result",
    )
    eq(field(part(group, 0x432070), "s0"), field(finished, "v0"), "saved cursor")
    eq(field(part(group, 0x432080), "v0"), field(finished, "v0"), "tick result")
    stats["ticks"] += 1
    stats["masked"] += int(phase != 0 or overlay == 1)
    stats["noBg"] += int(menu in (3, 4))
    return menu


def check_stack(lib, group, selection, stats):
    state = (ct.c_ubyte * 352).in_dll(lib, "viewer_state")
    pending = None
    rebuilt = None
    for r in group:
        pc = field(r, "pc")
        if pc in (0x430DB0, 0x430DF0):
            eq(pending, None, "nested operation")
            pending = pc
            before = mem(r, STATE)
            ct.memmove(state, before, 352)
            if pc == 0x430DB0:
                if before[9] not in (*range(7), 255) or field(r, "a0") > 15:
                    raise ValueError("push exceeds path")
                lib.menu_push(field(r, "a0"))
            else:
                top(before)
                lib.reset_pop(mem(r, selection))
                ret = lib.pop()
                rebuilt = ct.c_int.in_dll(lib, "rebuild_count").value
        elif pc == 0x430DE0:
            eq(pending, 0x430DB0, "push")
            # The store clearing step is in the jr delay slot, still pending.
            eq(mem(r, STATE), before[:1] + bytes(state)[1:], "push at jr")
            pending = None
            stats["push"] += 1
        elif pc in (0x43112C, 0x4311D4):
            eq(pending, 0x430DF0, "pop restore")
            eq(rebuilt, 1, "C restore")
            expected = ct.string_at(lib.choice_bytes(), 158)
            eq(mem(r, selection), expected, "restored snapshot")
            eq(mem(r, STATE), bytes(state), "state at restore")
            stats["unitRestore" if pc == 0x43112C else "pilotRestore"] += 1
            rebuilt -= 1
        elif pc == 0x4311E0:
            eq(pending, 0x430DF0, "pop")
            eq(field(r, "v0"), ret, "pop return")
            eq(mem(r, STATE), bytes(state), "pop result")
            eq(rebuilt, 0, "restore completion")
            pending = None
            stats["pop"] += 1
    eq(pending, None, "incomplete push/pop")


def check_transition(lib, group, cfg):
    first = group[0]
    last = part(group, 0x432278)
    state = (ct.c_ubyte * 352).in_dll(lib, "viewer_state")
    ct.memmove(state, mem(first, STATE), 352)
    phase = ct.c_ubyte.in_dll(lib, "transition_state")
    phase.value = mem(first, FLAGS)[16]
    a = mem(first, SCENE)
    scene, other = struct.unpack_from("<I12xI", a)
    ct.c_int.in_dll(lib, "scene").value = scene
    ct.c_int.in_dll(lib, "return_scene").value = other
    busy = ct.c_int.in_dll(lib, "phase_audio")
    done = ct.c_int.in_dll(lib, "phase_done")
    launch = ct.c_int.in_dll(lib, "launch_count")
    launch.value = 0
    busy.value = done.value = -1
    calls = 0
    for r in group:
        pc = field(r, "pc")
        if pc in (0x4320EC, 0x4321AC):
            busy.value = field(r, "v0")
        elif pc == 0x43213C:
            done.value = field(r, "v0")
        elif pc == 0x440720:
            eq(field(r, "a0"), cfg + 318, "launch request")
            calls += 1
    ret = lib.viewer_transition()
    eq(ret, field(last, "v0"), "transition return")
    eq(phase.value, mem(last, FLAGS)[16], "transition phase")
    eq(bytes(state), mem(last, STATE), "transition state")
    eq(launch.value, calls, "launch")
    for k, off in (("scene", 0), ("return_scene", 16)):
        eq(
            ct.c_int.in_dll(lib, k).value,
            struct.unpack_from("<I", mem(last, SCENE), off)[0],
            k,
        )


def check_arrow(g):
    start = part(g, 0x416E00)
    old = mem(start, "@763670:4")
    raw = mem(start, "a0:68")
    which = struct.unpack_from("<H", raw, 2)[0]
    callback = {3: 0x4221E0, 4: 0x4221C0}[which]
    eq(struct.unpack_from("<I", raw, 64)[0], callback, "focus callback")
    eq(field(part(g, 0x416E34), "v0"), callback, "indirect target")
    eq(field(part(g, callback), "ra"), 0x416E3C, "callback link")
    scroll = part(g, 0x423C20)
    eq(field(scroll, "ra"), callback + 16, "scroll caller")
    eq(field(scroll, "a0"), which - 3, "scroll direction")
    eq(field(part(g, 0x416E3C), "v0"), 0, "arrow rejects focus")
    before = part(g, 0x416E54)
    after = part(g, 0x416E58)
    eq(field(before, "a0"), int.from_bytes(old, "little"), "previous focus")
    eq(mem(before, "a0:4")[0], 0, "old focus disabled")
    eq(mem(after, "a0:4"), b"\1" + mem(before, "a0:4")[1:], "old focus restored")
    eq(mem(part(g, 0x416EB8), "@763670:4"), old, "unchanged focus pointer")
    return which


def confirmation_choice(row, cfg, case, disc):
    """Identify the actual request, independently of the name of the saved state."""
    data = configuration(row, cfg, 1272)
    side = (data[152] >> 1) & 1
    base = 0 if side else 76
    unit, variant, pilot, pilot_variant = struct.unpack_from("<hhhh", data, base + 8)
    slot = struct.unpack_from("<b", data, base + 68)[0]
    eq((side, variant, pilot_variant), (1, 0, 0), "attacking side and key variants")
    if disc == "v4":
        if case == "reject":
            expected = (4, 1, 6)
        elif case == "twp0601":
            expected = (4, 1, 7)
        else:
            expected = CASES[int(case[3:])]
    else:
        slots = {
            "tri_start": 0,
            "clear_start": 4,
            "tri_first_play": 4,
            "reject_21": 21,
            "reject_23": 23,
        }
        expected = (796, slots.get(case, 2), 725)
    eq((unit, slot, pilot), expected, "observed unit, slot and pilot at confirmation")
    return unit, slot, pilot


def replay(lib, model, path, targets, segment, counts, sites, site_hits):
    meta = json.loads(path.read_text())
    case = path.stem
    cfg = int(meta["cfg"], 16)
    selection = f"@{cfg:x}:158"
    if meta["disc"] == "jp":
        eq(meta["keys"], ROUTES[case], "recorded button sequence")
    trigger = confirmation(case, meta["keys"])
    issued = [frame for frame, key in meta["inputs"] if key == trigger]
    eq(len(issued), int(bool(trigger)), "confirmation button count")
    eq(meta["dropped"], 0, "dropped hits")
    eq(meta["menu"], list(targets), "dispatch addresses")
    stats = Counter()
    seen = set()
    times = {}
    groups = []
    recording = False
    setup = SetupReplay(model, path, cfg, segment)
    validation = ()
    choice = ("", "", "")
    clear = ()
    history = []
    codes = menu_symbols()
    by_case = Counter()
    arrows = []
    with gzip.open(path.with_suffix(".jsonl.gz")) as f:
        for line in f:
            row = json.loads(line)
            pc = field(row, "pc")
            t = row["frame"] - meta["frame"]
            if pc in codes:
                by_case[pc] += 1
                # The same callee can be entered through a focus callback.
                # Count a menu edge only when both PC and the saved link agree.
                site = field(row, "ra") - 8
                if sites.get(site) == pc:
                    site_hits[meta["disc"]][site] += 1
            if pc in (TICK, TRANSITION):
                eq(recording, False, "unterminated tick or transition")
                recording = True
                groups.append([row])
            elif recording:
                groups[-1].append(row)
                if pc in (0x432080, 0x432278):
                    recording = False
            if pc in (0x42F9B4, 0x440720, 0x143B30, 0x143BA8, 0x432290):
                if pc in times:
                    raise ValueError(f"duplicate lifecycle event {pc:x}")
                times[pc] = t
                if pc == 0x42F9B4:
                    err = ct.c_int32(field(row, "v0")).value
                    eq(bool(err), case in REJECTED, "validation result")
            if pc == DISPATCH and 0x143BA8 in times and field(row, "s0") == 0:
                times.setdefault(DISPATCH, t)
    eq(recording, False, "truncated trace")
    counts[meta["disc"]].update(by_case)
    for i, g in enumerate(groups):
        pc = field(g[0], "pc")
        try:
            if pc == TICK:
                pcs = {field(r, "pc") for r in g}
                if 0x416E34 in pcs:
                    arrows.append(check_arrow(g))
                if VALIDATE in pcs:
                    eq(validation, (), "duplicate validation")
                    choice = confirmation_choice(
                        part(g, VALIDATE), cfg, case, meta["disc"]
                    )
                    validation = setup.check_validate(g)
                if 0x411790 in pcs:
                    eq(clear, (), "duplicate clear")
                    clear = setup.check_clear(g)
                for start, redo in ((0x413210, False), (0x4133A0, True)):
                    if start in pcs:
                        before, after = setup.check_history(g, redo)
                        history.append((redo, before, after))
                seen.add(check_tick(lib, g, targets, selection, stats, validation))
                eq(field(groups[i + 1][0], "pc"), TRANSITION, "transition after tick")
                eq(
                    mem(part(g, 0x432050), STATE),
                    mem(groups[i + 1][0], STATE),
                    "post-handler viewer state",
                )
            else:
                check_transition(lib, g, cfg)
                stats["transitions"] += 1
            check_stack(lib, g, selection, stats)
        except Exception as e:
            raise ValueError(
                f"{case} +{g[0]['frame'] - meta['frame']} {pc:x}: {e}"
            ) from e
    eq(stats["transitions"], stats["ticks"], "tick/transition counts")
    eq(CODES.get(case, 1) in seen, True, f"{case} handler")
    if case.startswith("copilot_"):
        pos = ("leader", "first", "second", "support").index(
            case.removeprefix("copilot_")
        )
        calls = [r for g in groups for r in g if field(r, "pc") == 0x41C3D0]
        eq(len(calls), 1, "auxiliary pilot page")
        eq(
            tuple(field(calls[0], k) for k in ("a0", "a1", "a2", "t0", "t1")),
            (178, 1, pos, 1, 1),
            "unit, side, position and auxiliary pilot mode",
        )
    if case in REQUIRED:
        missing = set(REQUIRED[case][1].split()) - {codes[pc] for pc in by_case}
        eq(missing, set(), case + " required entry points")
    eq(meta["scene"], 72 if case == "exit" else 73, "final scene")
    eq(meta["phase"], 4 if case == "exit" else 0, "terminal phase")
    eq(arrows, {"view_left": [3], "view_right": [4]}.get(case, []), "focus arrow")
    eq(bool(validation), bool(trigger), "validation executed")
    eq(bool(clear), "y" in meta["keys"], "clear executed")
    eq(
        [x[0] for x in history],
        [False, True] if case in ("history", "clear_second") else [],
        "undo/redo route",
    )
    if history:
        eq(history[0][1:], history[1][1:][::-1], "undo then redo")
        if history[0][1] == history[0][2]:
            raise ValueError("undo had no effect")
    if clear:
        expected = {
            "clear_first": ("1/1", 1, "2->2", 794, 732),
            "clear_second": ("1/2", 1, "2->2", 790, 735),
            "clear_defender": ("0/1", 0, "4->4", 810, 951),
            "clear_support": ("1/3", 0, "2->2", 806, 739),
            "clear_guard": ("0/4", 0, "1->1", 44, 45),
            "tri_first": ("1/1", 4, "0->4", 794, 732),
            "tri_second": ("1/2", 4, "0->4", 790, 735),
            "clear_start": ("1/2", 4, "0->4", 790, 735),
        }
        eq(
            clear,
            expected[case.removesuffix("_play")],
            "removed member and leader slot",
        )
    if issued:
        eq(times[0x42F9B4] - issued[0], 2, "validation frame")
    if trigger and case not in REJECTED:
        markers = [times[k] for k in (0x42F9B4, 0x440720, 0x143B30, 0x143BA8, DISPATCH)]
        eq(markers, sorted(set(markers)), "battle order")
        eq(
            [i - issued[0] for i in markers[:3]],
            [2, 32, 75],
            "start through initialization",
        )
    elif case in REJECTED:
        eq(list(times), [0x42F9B4], "reject")
        eq(validation[2], REJECTED[case], "rejection diagnostic")
    elif case == "exit":
        eq(list(times), [0x432290], "viewer exit")
    else:
        eq(times, {}, "unexpected lifecycle event")
    return dict(
        disc=meta["disc"],
        case=case,
        cfg=meta["cfg"],
        keys=meta["keys"],
        trigger=trigger or "",
        triggerFrame=issued[0] if issued else "",
        attacker=choice[0],
        slot=choice[1],
        pilot=choice[2],
        handlers=" ".join(str(k) for k in sorted(seen)),
        **{
            k: stats[k]
            for k in "ticks transitions masked noBg push pop copies unitRestore pilotRestore".split()
        },
        clearSidePos=clear[0] if clear else "",
        removedUnit=clear[3] if clear else "",
        removedPilot=clear[4] if clear else "",
        leaderFlags=clear[1] if clear and clear[0][-1] in "12" else "",
        leaderSlot=clear[2] if clear else "",
        historyOps=len(history),
        validateCalls=validation[1] if validation else 0,
        diagnosis=validation[2] if validation else "",
        requestFlags=validation[3] if validation else "",
        checked=times.get(0x42F9B4, ""),
        error=err if 0x42F9B4 in times else "",
        launch=times.get(0x440720, ""),
        init=times.get(0x143B30, ""),
        end=times.get(0x143BA8, ""),
        returned=times.get(DISPATCH, ""),
        leave=times.get(0x432290, ""),
        scene=meta["scene"],
        seedSHA256=meta["seed"],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--partial", action="store_true", help="allow incomplete capture for diagnosis"
    )
    args = p.parse_args()
    original = image("jp")
    ranges = joined_ranges(
        args.joined.read_bytes(),
        original,
        rows(MATCHING / "layout.tsv"),
        rows(MATCHING / "tables.tsv"),
    )
    targets, edges = inspect_menu(original, rows(MATCHING / "layout.tsv"))
    eq(struct.unpack_from("<16I", ranges[0x4A0970]), targets, "linked handlers")
    result = []
    counts = {disc: Counter() for disc in ("jp", "v4")}
    variants = []
    seeds = {}
    sites = {int(e["site"], 0): int(e["target"], 0) for e in edges}
    site_hits = {disc: Counter() for disc in counts}
    with tempfile.TemporaryDirectory() as td:
        lib = oracle(td)
        model = setup_oracle(td)
        for disc in ["jp", "v4"]:
            folder = args.folder / disc
            files = sorted(folder.glob("*.json"))
            if not args.partial:
                cases = (
                    set(ROUTES)
                    if disc == "jp"
                    else {"reject", "unit_undo", "pilot_undo"}
                    | {f"twp{k:04}" for k in V4_STATES}
                )
                eq({x.stem for x in files}, cases, disc)
            if not files:
                continue
            pristine = image(disc)
            for f in files:
                seed = json.loads(f.read_text())["seed"]
                key = "jp" if disc == "jp" else f.stem
                eq(seed, seeds.setdefault(key, seed), "JP routes must share one state")
                with gzip.open(f.with_suffix(".ee.gz")) as fp:
                    changes = code_check(fp.read(), pristine, ranges)
                if disc == "jp":
                    eq(changes, [], "unpatched JP")
                if f == files[0]:
                    print(
                        disc, "variant changes", changes[:15], len(changes), flush=True
                    )
                    variants.extend((disc, *change) for change in changes)
                eq(
                    changes,
                    [v[1:] for v in variants if v[0] == disc],
                    "stable variant differences",
                )
                item = replay(
                    lib, model, f, targets, pristine, counts, sites, site_hits
                )
                eq(item["disc"], disc, "disc")
                result.append(item)
                print(
                    disc,
                    f.stem,
                    item["ticks"],
                    item["handlers"],
                    item["returned"],
                    flush=True,
                )
    if not args.partial:
        eq(
            {int(v[1], 0) for v in variants},
            {0x411478, 0x41855C, 0x4185A4, 0x4185B0, 0x42FE18},
            "v4 music patch addresses",
        )
        eq(
            {
                int(n)
                for x in result
                if x["disc"] == "jp"
                for n in x["handlers"].split()
            },
            set(range(15)),
            "JP handlers",
        )
        # Verify actual execution independently of the static graph. The last
        # handler is an idle placeholder and is not selected by these routes.
        direct = {int(e["target"], 0) for e in edges}
        eq(direct - set(counts["jp"]), set(), "missing unpatched menu targets")
        observed = {sites[pc] for pc in site_hits["jp"]}
        eq(direct - observed, {0x423C20}, "target seen only through focus callback")
        missing = set(sites) - set(site_hits["jp"])
        known = {0x42EBE8, 0x42EC10, 0x42F3B0, 0x430558}
        eq(missing - known, set(), "lost direct JP menu call sites")
        print(
            "JP reached",
            len(direct),
            "targets,",
            len(observed),
            "direct from the menu and handlers,",
            len(site_hits["jp"]),
            "of",
            len(sites),
            "call sites",
        )
        with (args.folder / "menu-calls.csv").open("w") as f:
            out = csv.DictWriter(
                f, fieldnames=[*edges[0], "jp", "v4"], lineterminator="\n"
            )
            out.writeheader()
            for e in edges:
                pc = int(e["site"], 0)
                out.writerow(dict(**e, jp=site_hits["jp"][pc], v4=site_hits["v4"][pc]))
        eq(
            {
                int(k.split("/")[1])
                for k in (item["clearSidePos"] for item in result)
                if k
            },
            {1, 2, 3, 4},
            "clear coverage",
        )
        for key in ("unitRestore", "pilotRestore"):
            if not sum(r[key] for r in result):
                raise ValueError(key)
        with (args.folder / "menu.csv").open("w") as f:
            writer = csv.DictWriter(f, fieldnames=list(result[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(result)
        with (args.folder / "variant.csv").open("w") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(("disc", "address", "jp_le", "variant_le"))
            out.writerows(sorted(variants))
        with (args.folder / "menu-hits.csv").open("w") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(("address", "symbol", "jp", "v4"))
            for pc, sym in menu_symbols().items():
                out.writerow((hex(pc), sym, counts["jp"][pc], counts["v4"][pc]))


if __name__ == "__main__":
    main()
