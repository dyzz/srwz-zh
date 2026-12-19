"""Run positive and negative menu controls with the same selection edits."""

import csv

from replay import BASE, CASES, ROOT, Armsx2Session, F, G, Path, json, struct, sys


def trial(v, n, u, s, p, simple, out):
    v.cmd("load " + str(G / ("infinity/pre.p2s" if simple else "boot/menu.p2s")))
    if not simple:
        v.press("circle")
        v.run(132)
    assert v.read_ram(0x4CB494, 1) == bytes([not simple])
    for a in (0xFB9000, 0xFB90A0):
        for off, b in [(8, struct.pack("<II", u, p)), (68, bytes([s]))]:
            v.cmd(f"poke {a + off:x} {b.hex()}")
    v.run(26)
    for pc in ["4342f0 sp:144", "42f9b4", "143b30", "432048"]:
        v.cmd("trace " + pc)
    v.press("start")
    v.run(360)
    v.shot(str(n))
    t = out / f"{n}.jsonl"
    v.cmd("tracedump " + str(t))
    v.cmd("untrace")
    r = list(map(json.loads, t.open()))
    tables = [x for x in r if x["pc"].endswith("4342f0")]
    reason = "no list"
    if tables:
        row = tables[0]
        a = bytes.fromhex(row["mem"]["sp:144"])
        m = int(row["v0"], 16)
        slots = struct.unpack_from(f"<{m}h", a, 80)
        reason = a[48 + slots.index(s)] if s in slots else "absent"
    raw = (F / "raw" / f"TWP{n:04}").read_bytes()
    return [
        n,
        "simple" if simple else "normal",
        u,
        s,
        p,
        int.from_bytes(v.read_ram(0x791E00 + 42 * u + s * 2, 2), "little"),
        reason,
        next((x["v0"] for x in r if x["pc"].endswith("42f9b4")), "none"),
        v.read_ram(0x7633E0, 4).hex(),
        int.from_bytes(v.read_ram(0x5A2BB8, 4), "little"),
        int(v.read_ram(BASE, len(raw)) == raw),
    ]


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    out.mkdir()
    with (out / "controls.csv").open("w") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(
            "TWP mode unit slot pilot record listReason confirm errorBytes sceneAt363 residentAt363".split()
        )
        for simple, cases in [
            (False, {201: (64, 6, 121), 349: (6, 7, 14), 878: (512, 8, 420)}),
            (True, CASES),
        ]:
            sub = out / str(int(simple))
            sub.mkdir()
            with Armsx2Session(
                ROOT / "build/iso/test/battle-wide-v4-sp.iso",
                ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2",
                sub,
                command_timeout=180,
            ) as v:
                v.run(170)
                for n, c in cases.items():
                    row = trial(v, n, *c, simple, sub)
                    print(row, flush=True)
                    w.writerow(row)
