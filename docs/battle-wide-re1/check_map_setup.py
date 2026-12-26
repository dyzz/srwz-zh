"""Check the live map handoff twice and replay setup against both EE traces."""

import argparse
from collections import Counter
import csv
import gzip
import io
import json
from pathlib import Path
import struct

from capture_setup import (
    CASES,
    PLAYER,
    choice_build,
    choice_record,
    CTX_SIZE,
    ROOT,
    SETUP,
    RAM,
    addresses,
    ctx_ranges,
    discover,
    digest,
    eq,
    field,
    match,
    memory,
    once,
    probes,
    sb,
    setup_record,
    stage_id,
)
from check_setup import mem
import setup_replay

HERE = Path(__file__).resolve().parent
CSV = HERE / "map-setup.csv"
ARITY = {
    "pilot_portrait": 2,
    "resolve_squad": 2,
    "has_variants": 2,
    "list_variants": 6,
    "use_response": 3,
    "use_barrier": 3,
    "response_cost": 3,
    "barrier_cost": 3,
    "choose_form": 2,
    "combined_cost": 2,
    "link_id": 2,
    "link_slot": 2,
}
REGS = ("a0", "a1", "a2", "a3", "t0", "t1")
OUTPUTS = {"choose_form": {1: 4}, "list_variants": {3: 42, 4: 2, 5: 42}}


def raw(data, offset, fmt="I"):
    return struct.unpack_from("<" + fmt, data, offset)[0]


def values(row, n):
    return [field(row, v) for v in REGS[:n]]


def load(root, key, case, seed, original, version):
    path = root / key / case
    meta = json.loads((path / "meta.json").read_text())
    compressed = (path / "trace.jsonl.gz").read_bytes()
    for name, value in dict(
        edition=key,
        case=case,
        stage=stage_id(key),
        seed=digest(seed.read_bytes()),
        reference=digest(original),
        joined=version["gnu"],
        checked=version["mw"]["checked_bytes"],
        trace=digest(compressed),
    ).items():
        eq(meta[name], value, key + " " + case + " " + name)
    raw_events = gzip.decompress(compressed)
    meta["events_sha"] = digest(raw_events)
    return meta, [json.loads(line) for line in raw_events.splitlines()]


def checked(key, pc, events, meta):
    blocks = [tuple(b) for b in meta["blocks"]]
    points = probes(key, pc, blocks)
    start = meta["start"]
    frame, cycle = start, -1
    for e in events:
        if not frame <= e["frame"] <= start + 102 or e["cycle"] <= cycle:
            raise ValueError("out-of-order EE event")
        frame, cycle = e["frame"], e["cycle"]
        name, spans = points[field(e, "pc")]
        eq(e["name"], name, "probe PC")
        sizes = {memory(*m) if isinstance(m, tuple) else m for m in spans}
        eq(set(e.get("mem", {})), sizes, "captured ranges")
        for desc in sizes:
            eq(len(mem(e, desc)), int(desc.split(":")[1]), desc)
    entry = events[0]
    eq(entry["name"], "begin_battle_setup", "capture start")
    eq(events[-1]["name"], "battle_tick", "capture end")
    world = once(events, "start_battle")
    eq(once(events, "battle_tick")["a0"], world["a0"], "active world")
    done = once(events, "setup_return")
    opened = once(events, "open_animation")
    eq(
        events[:3],
        [entry, once(events, "init_battle_info"), once(events, "prepare_animation")],
        "setup order",
    )
    eq(
        events[events.index(done) - 2 : events.index(done)],
        [once(events, "configure_playback"), once(events, "select_animation_mode")],
        "setup exit",
    )
    eq(field(events[1], "a0"), pc["map_animation"], "init context")
    eq(field(opened, "a0"), pc["map_animation"], "open context")
    clock = [e["frame"] - start for e in (entry, done, opened, world, events[-1])]
    if not 0 < clock[0] == clock[1] < clock[2] < clock[3] <= clock[4]:
        raise ValueError("handoff frame order")
    ram = bytearray(RAM)
    for a, n in blocks:
        if a < 0x100000 or not 1 <= n <= 4096 or a + n > RAM:
            raise ValueError("invalid traced range")
        ram[a : a + n] = mem(entry, memory(a, n))
    active = events[: events.index(done)]
    eq(discover(ram, active, key, pc), blocks, "reachable map inputs")
    eq(raw(ram, pc["stage_id"], "H"), stage_id(key), "stage")
    for m in ctx_ranges(key, pc):
        eq(mem(done, memory(*m)), mem(opened, memory(*m)), "context before open")
    return active, done, clock, ram


def service(e, t):
    n = e["name"]
    eq(t["name"], "after_" + n, "external return")
    eq(field(e, "ra"), field(t, "pc"), "return address")
    eq(field(t, "sp"), field(e, "sp"), "stack restore")
    args = values(e, ARITY.get(n, 1))
    entry = dict(name=n, args=args, result=field(t, "v0"), write={})
    if n == "get_effect":
        if not 0x100000 <= entry["result"] <= RAM - 10:
            raise ValueError("effect address")
        entry["read"] = t["mem"]["v0:10"]
    for i, length in OUTPUTS.get(n, {}).items():
        b = mem(t, "sp:240" if n == "choose_form" else "sp:144")
        offset = args[i] - field(t, "sp")
        if not 0 <= offset <= len(b) - length:
            raise ValueError(n + " local buffer")
        entry["write"][i] = b[offset : offset + length].hex()
        args[i] = None
    return entry


def replay_choice(key, ram, e, active, i, calls):
    """Consume a matched helper, retaining calls to shared map services."""
    n = e["name"]
    summary = dict(name=n)
    if n == "choose_form":
        pc = next(
            int(r[key], 0) + 8
            for r in match.rows(choice_build.W / "calls.tsv")
            if r["symbol"] == "weapon_available"
        )
        examined = []
        winner = -1
        while i < len(active) and active[i]["name"] == "weapon_available":
            item = active[i]
            entry = service(item, active[i + 1])
            eq(field(item, "ra"), pc, "weapon probe caller")
            i += 2
            calls.append(entry)
            slot = entry["args"][0]
            index = len(examined)
            if index >= 21 or winner >= 0:
                raise ValueError("weapon scan did not stop")
            eq(slot, field(e, "a0") + 8 * index, "weapon slot")
            info = raw(ram, slot)
            eq(
                entry["result"],
                int(raw(ram, info + 10, "H") != 0),
                "weapon availability",
            )
            flags = ram[info + 26]
            if not entry["result"]:
                group = 0
            elif flags & 8:
                group = 4
            elif ram[info + 27]:
                group = 1
            elif flags & 1:
                group = 3
            else:
                group = 2
            examined.append(group)
            if group == 4:
                winner = index
        if winner < 0 and len(examined) != 21:
            raise ValueError("incomplete weapon scan")
        result = service(e, active[i])
        eq(result["result"], winner & 0xFFFFFFFF, "preferred weapon")
        if winner >= 0:
            chosen = winner
        else:
            chosen = max(
                (j for j, c in enumerate(examined) if c),
                key=lambda j: (examined[j], j),
                default=0,
            )
            eq(raw(bytes.fromhex(result["write"][1]), 0), chosen, "fallback weapon")
        summary.update(slot=chosen, examined=examined)
    elif n == "list_variants":
        item = active[i]
        eq(item["name"], "member_variants", "tail call")
        eq(field(item, "ra"), field(e, "ra"), "tail return")
        args = values(e, 6)
        if args[1] >= 3:
            raise ValueError("squad index")
        args[1] = raw(ram, args[0] + 8 + 4 * args[1])
        eq(values(item, 6), args, "forwarded arguments")
        # Same stack buffers and return PC as the wrapper.
        i += 1
        result = service(e, active[i])
        result["name"] = "member_variants"
        result["args"][1] = args[1]
        calls.append(result)
    elif n == "link_slot":
        result = service(e, active[i])
        idx, unit = values(e, 2)
        summary.update(group=idx & 255, model=unit & 65535, slot=result["result"])
    else:
        raise ValueError(n)
    return summary, i + 1


def plan_for(key, case, pc, active, done, ram):
    def blocks(r):
        return [[int(n.split(":")[0][1:], 16), v] for n, v in r["mem"].items()]

    edges = match.rows(sb.V / "calls.tsv")
    services = {r["symbol"] for r in edges if r["scope"] == "external"}
    choices = "weapon_available" in pc
    helpers = []
    if choices:
        services.difference_update(choice_build.UNITS)
        services.update(["weapon_available", "member_variants"])
    allowed = {(r["symbol"], int(r[key], 0) + 8) for r in edges if r["op"] == "jal"}
    # The initializer is a tail J and inherits the map's return address.
    for name, off in (
        ("begin_battle_setup", 8),
        ("init_battle_info", 8),
        ("prepare_animation", 16),
    ):
        allowed.add((name, sb.CALLERS[key] + off))
    calls = []
    i = 0
    while i < len(active):
        e = active[i]
        i += 1
        n = e["name"]
        if (n, field(e, "ra")) not in allowed:
            raise ValueError("unexpected call to " + n)
        if choices and n in choice_build.UNITS:
            item, i = replay_choice(key, ram, e, active, i, calls)
            helpers.append(item)
        elif n in services:
            if choices and n == "secondary_form":
                end = field(e, "a0") + 21 * 8
                slot = field(e, "a0")
                chosen = -1
                while i < len(active) and active[i]["name"] == "weapon_available":
                    test = service(active[i], active[i + 1])
                    if slot >= end or chosen >= 0:
                        raise ValueError("TRI selector did not stop")
                    eq(field(active[i], "ra"), pc[n] + 0x2C, "TRI predicate caller")
                    eq(test["args"], [slot], "TRI slot")
                    info = raw(ram, slot)
                    eq(
                        test["result"],
                        int(raw(ram, info + 10, "H") != 0),
                        "TRI availability",
                    )
                    if test["result"] and ram[info + 26] & 4:
                        chosen = (slot - field(e, "a0")) // 8
                    slot += 8
                    i += 2
                if chosen < 0 and slot != end:
                    raise ValueError("incomplete TRI weapon scan")
                eq(field(active[i], "v0"), chosen & 0xFFFFFFFF, "TRI selected weapon")
            if i == len(active):
                raise ValueError("missing return")
            calls.append(service(e, active[i]))
            i += 1
    return dict(
        edition=key,
        name=key + "-" + case,
        services=sorted(services),
        helpers=helpers,
        calls=calls,
        input=blocks(active[0]),
        arguments=values(active[0], 2),
        initialized=blocks(active[2]),
        finished=blocks(done),
    )


def teams_for(key, pc, ctx, work, ram, plan, base):
    enter, result = plan["arguments"]
    eq(
        struct.unpack_from("<I4xI4xI", work),
        (pc["map_animation"], enter, result),
        "setup bindings",
    )
    order = [raw(ram, enter + off) for off in (8, 1244)]
    side = int(ram[order[0] + 37] > ram[order[1] + 37])
    eq(raw(work, 24), side, "first side")
    eq(ctx[base + 3264 + 916], side, "playback side")
    layers = [c for c in plan["calls"] if c["name"] == "squad_layer"]
    eq(len(layers), 2, "layer queries")
    teams = []
    seen = set()
    for i, call in enumerate(layers):
        squad = order[i ^ side]
        grid_squad = call["args"][0]
        x, y = ram[grid_squad + 108 : grid_squad + 110]
        tile = ram[raw(ram, pc["map_grid"]) + 8 * (44 * y + x) + 1]
        layer = ram[grid_squad + 117]
        forced = call["result"] == 2
        index = 1 if forced else layer
        if not 0 <= index <= 2:
            raise ValueError("unsupported terrain layer")
        bg = ram[raw(ram, pc["terrain"]) + 28 * tile + 25 + index]
        group = ram[squad + 37]
        shade = 0 if group < 4 else 2 if group < 8 else 3 if group < 12 else 1
        start = base + 1628 * i
        flags, background, team, n, color = struct.unpack_from("<5I", ctx, start + 1608)
        eq(
            (flags, background, team, color),
            (int(not forced and layer != 0), bg, ram[squad + 25] & 3, shade),
            "tile to background",
        )
        actors = []
        count = raw(work, 32 + i * 4)
        if not 1 <= count <= 8:
            raise ValueError("invalid team size")
        for j in range(8):
            actor = start + 8 + 200 * j
            unit, other, length, states = struct.unpack_from("<hBBH", ctx, actor + 192)
            if j >= count:
                eq(unit, -1, "inactive unit ID")
                continue
            a = raw(work, 40 + 32 * i + j * 4)
            if a in seen or not 1 <= length <= 7:
                raise ValueError("duplicate member or bad pilot count")
            seen.add(a)
            eq(unit, raw(ram, raw(ram, a + 168), "h"), "model ID")
            hpMax, hp, enMax, en = struct.unpack_from("<IIHH", ctx, actor + 180)
            eq(
                (hpMax, hp, enMax, en),
                struct.unpack_from("<II20xHH", ram, a + 212),
                "HP/EN",
            )
            faces = [raw(ctx, actor + 28 + 24 * p, "h") for p in range(length)]
            actors.append(
                dict(unit=unit, hp=hp, en=en, other=other, states=states, faces=faces)
            )
        eq(n, sum(not a["other"] for a in actors), "regular actor count")
        teams.append(
            dict(
                x=x,
                y=y,
                tile=tile,
                layer=layer,
                forced=forced,
                background=bg,
                flags=flags,
                key=team,
                color=color,
                actors=actors,
            )
        )
    return teams


def turns_for(pc, ctx, work, ram, plan, base, active):
    result = plan["arguments"][1]
    actions = base + 3264
    total = raw(ram, result + 10084)
    eq(raw(ctx, actions + 912), total, "action count")
    starts = [e for e in active if e["name"] == "build_action"]
    eq(len(starts), total, "build_action count")
    eq(
        mem(once(active, "configure_playback"), memory(pc["action_work"], 204)),
        work[104:],
        "packed work",
    )

    def source(p):
        member, mode, cost, weapon = struct.unpack_from("<BBHi", ctx, p)
        return [member, mode, cost, weapon]

    slots = {
        field(e, "a0"): e for e in active if e["name"] in ("fill_target", "no_target")
    }

    def hit(p):
        slot = slots.pop(pc["map_animation"] + p)
        member, expense, flag, amount, kind = struct.unpack_from("<B15xBBxxIB", ctx, p)
        empty = slot["name"] == "no_target"
        if empty:
            eq((expense, flag, amount, kind), (0, 0, 0, 0), "cover slot")
        else:
            target = raw(ram, field(slot, "a2") + 8)
            if raw(ram, target + 4):
                eq(amount, raw(ram, target + 12), "damage")
        return [member, amount, flag, kind, expense, int(empty)]

    turns = []
    for i, start in enumerate(starts):
        a = actions + 304 * i
        eq(
            values(start, 3),
            [pc["map_animation"] + a, pc["action_work"] + 68 * i, i],
            "action input",
        )
        header = struct.unpack_from("<7I5B", ctx, a + 256)
        eq(header, struct.unpack_from("<12I", work, 104 + 68 * i), "action packing")
        (
            selected,
            skip,
            count,
            targets,
            layers,
            side,
            mode,
            split,
            triple,
            wide,
            paired,
            intro,
        ) = header
        if not (0 <= count <= 4 and 0 <= targets <= 3 and 0 <= layers <= 2):
            raise ValueError("invalid slots")
        events = [
            raw(ram, result + 240 + 12 * i + 4 * j)
            for j in range(raw(ram, result + 2 * i, "h"))
        ]
        codes = [raw(ram, r) for r in events]
        eq(layers, sum(bool(f & 0x8000) for f in codes), "split slots")
        eq(split, int(layers > 0), "split flag")
        turns.append(
            dict(
                side=side,
                mode=mode,
                skip=skip,
                selected=selected,
                wide=wide,
                triple=triple,
                paired=paired,
                intro=intro,
                flags=[hex(f) for f in codes],
                sources=[source(a + 16 * j) for j in range(count)],
                hits=[hit(a + 64 + 32 * j) for j in range(targets)],
                split=[source(a + 160 + 16 * j) for j in range(layers)],
                separate=[hit(a + 192 + 32 * j) for j in range(layers)],
            )
        )
    eq(slots, {}, "all target writes")
    return turns


def result_for(key, case, meta, events, *, choices=False):
    pc = addresses(key, choices)
    active, done, clock, ram = checked(key, pc, events, meta)
    plan = plan_for(key, case, pc, active, done, ram)
    ctx = b"".join(mem(done, memory(*m)) for m in ctx_ranges(key, pc))
    eq(len(ctx), CTX_SIZE[key], "context length")
    work = mem(done, memory(pc["setup_output"], 308))
    base = 80 if key == "sp" else 64
    teams = teams_for(key, pc, ctx, work, ram, plan, base)
    turns = turns_for(pc, ctx, work, ram, plan, base, active)
    cue = ram[pc["stage_info"] + 48 * stage_id(key)]
    sequence = int(bool(ram[pc["stage_bits"]] & 8))
    mode = int(key == "sp")
    args = [pc["map_animation"], mode, sequence] + ([0] if mode else []) + [cue, 0]
    eq(values(active[-1], len(args)), args, "stage playback mode")
    stats = Counter(r["name"] for r in active if r["name"] in SETUP)
    counts = {n: stats[n] for n in SETUP if stats[n]}
    row = dict(
        edition=key,
        case=case,
        stage=meta["stage"],
        begin=clock[0],
        finish=clock[1],
        open=clock[2],
        start=clock[3],
        tick=clock[4],
        mode=mode,
        sequence=sequence,
        cue=cue,
        side=raw(work, 24),
        services=len(plan["calls"]),
        context=len(ctx),
        checked=meta["checked"],
        joined=meta["joined"],
        context_sha=digest(ctx),
        work_sha=digest(work),
        counts=counts,
        teams=teams,
        turns=turns,
        seed=meta["seed"],
        trace=meta["trace"],
    )
    if choices:
        row["helpers"] = plan["helpers"]
        counts.update(Counter(r["name"] for r in plan["helpers"]))
    return row, plan


def check(args):
    versions = (choice_record if args.choices else setup_record).report()["versions"]
    project = choice_build if args.choices else sb
    rows = []
    plans = setup_replay.crew_cases()
    if args.choices:
        plans.extend(setup_replay.weapon_cases())
    for key, cases in CASES.items():
        original, text = sb.reference(args.elf_dir, key)
        version = versions[key]
        image = (args.build / key / "joined.elf").read_bytes()
        eq(digest(image), version["gnu"], "joined ELF")
        ranges = match.joined_ranges(image, text, *project.settings(key))
        eq(
            sum(map(len, ranges.values())),
            version["mw"]["checked_bytes"],
            "joined ranges",
        )
        player = PLAYER if args.choices and key == "sp" else ()
        for case in [*cases, *player]:
            pair = []
            if (args.capture / key / case / "trace.jsonl.gz").samefile(
                args.repeat / key / case / "trace.jsonl.gz"
            ):
                raise ValueError("same trace path reused")
            for root, mainline, sp, pads in (
                (args.capture, args.mainline, args.sp, args.player),
                (args.repeat, args.mainline2, args.sp2, args.player2),
            ):
                seed = (
                    (pads if case in player else sp) / (case + ".p2s")
                    if key == "sp"
                    else mainline / key / "ready.p2s"
                )
                data = load(root, key, case, seed, original, version)
                row, plan = result_for(key, case, *data, choices=args.choices)
                row["events_sha"] = data[0]["events_sha"]
                pair.append(row)
                plans.append(plan)
            a, b = pair
            # A deterministic recording can even have identical gzip headers.
            # Check independent seeds, then compare the uncompressed contents.
            if a["seed"] == b["seed"]:
                raise ValueError("same seed reused")
            for k in ("seed", "trace", "events_sha"):
                a["repeat_" + k] = b[k]
            for k in b:
                if k not in ("seed", "trace"):
                    eq(a[k], b[k], case + " repeat " + k)
            rows.append(a)
            print(
                key,
                case,
                len(a["counts"]),
                "functions",
                a["services"],
                "service calls",
                a["context"],
                "B",
            )
    seen = set().union(*(r["counts"] for r in rows))
    eq(seen & set(SETUP), set(SETUP), "observed setup entries")
    if args.choices:
        print("weapon helpers", sorted(seen & choice_build.UNITS))
    setup_replay.execute(plans, choices=args.choices)
    output = io.StringIO()
    writer = csv.DictWriter(output, rows[0], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: json.dumps(v, separators=(",", ":"))
                if isinstance(v, (dict, list))
                else v
                for k, v in row.items()
            }
        )
    data = output.getvalue()
    ledger = HERE / "choices.csv" if args.choices else CSV
    if args.write:
        ledger.write_text(data)
    else:
        eq(data, ledger.read_text(), "capture ledger")
    print(
        len(rows),
        "cases × 2 captures × 2 optimizations × 2 memory fills, C output MATCH",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    p.add_argument("repeat", type=Path)
    p.add_argument("build", type=Path)
    p.add_argument("--elf-dir", type=Path, default=ROOT / "work/re1")
    p.add_argument("--mainline", type=Path, default=ROOT / "work/re1/re1u-cold")
    p.add_argument("--mainline2", type=Path, default=ROOT / "work/re1/re1u-live")
    p.add_argument("--sp", type=Path, default=ROOT / "work/re1/re1v-pad")
    p.add_argument("--sp2", type=Path, default=ROOT / "work/re1/re1v-seeds")
    p.add_argument("--choices", action="store_true")
    p.add_argument("--player", type=Path, default=ROOT / "work/re1/re1w-seeds")
    p.add_argument("--player2", type=Path, default=ROOT / "work/re1/re1w-seeds2")
    p.add_argument(
        "--write",
        action="store_true",
        help="record fresh seed/trace hashes after both passes agree",
    )
    check(p.parse_args())
