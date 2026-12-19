"""Rewind and verify the first/last sequence ticks against a fresh full TWP readback."""

from replay import BASE, ROOT, Armsx2Session, F, Path, hashlib, json, sys
from twptrace import sequences


def check(folder, first, last):
    meta = json.loads((folder / "run.json").read_text())
    raw = (F / "raw" / f"TWP{meta['n']:04}").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
    o = folder / "boundary"
    o.mkdir()
    with Armsx2Session(
        ROOT / "build/iso/test/battle-wide-v4-sp.iso",
        ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2",
        o,
        command_timeout=180,
    ) as v:
        v.run(170)
        v.cmd("load " + str(folder / "pre.p2s"))
        v.cmd("trace 2ff5b0")
        start = v.frame
        v.press("start")
        addresses = sequences(raw)
        # Replay may shift after loading. Bracket both ends, verify all nearby ticks.
        for t in sorted(
            {(first + last) // 2} | {x + i for x in (first, last) for i in range(-4, 5)}
        ):
            v.run(start + t - v.frame)
            v.shot(str(t))
            if abs(t - first) <= 4 or abs(t - last) <= 4:
                if v.read_ram(BASE, len(raw)) != raw:
                    raise ValueError(("TWP changed", t))
        v.cmd("tracedump " + str(o / "trace"))

        def hits(path, offset):
            with path.open() as lines:
                return [
                    (r["frame"] - offset, addresses[int(r["v0"], 16)])
                    for r in map(json.loads, lines)
                    if int(r["pc"], 16) == 0x2FF5B0 and int(r["v0"], 16) in addresses
                ]

        a = hits(o / "trace", start)
        b = hits(folder / "trace.jsonl", meta["start"])
        if not a or not b or (b[0][0], b[-1][0]) != (first, last):
            raise ValueError("missing or incorrect boundaries")
        shift = a[0][0] - first
        if abs(shift) > 3 or a != [(t + shift, i) for t, i in b]:
            raise ValueError("different target sequence execution")
        (o / "verified.json").write_text(
            json.dumps([a[0][0], a[-1][0], len(a), meta["sha256"]])
        )
        print(folder.name, first, last, len(a), shift)


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), int(sys.argv[2]), int(sys.argv[3]))
