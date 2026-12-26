"""Recreate the normal settings seed used by replay.py (SP v4)."""

from replay import ROOT, Armsx2Session, Path, sys

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
with Armsx2Session(
    ROOT / "build/iso/test/battle-wide-v4-sp.iso",
    ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2",
    out,
    command_timeout=180,
) as v:
    v.run(1800)
    v.cmd("poke 81da50 01000000")
    for key, delay in [
        ("start", 150),
        ("right", 55),
        ("down", 55),
        ("circle", 150),
        ("circle", 180),
        ("cross", 55),
    ]:
        v.press(key)
        v.run(delay)
    v.shot("viewer")
    v.cmd("state " + str(out / "menu.p2s"))
    v.press("circle")
    v.run(132)
    if v.read_ram(0x5A2BB8, 4) != bytes([73, 0, 0, 0]) or v.read_ram(
        0x4CB494, 1
    ) != bytes([1]):
        raise RuntimeError("not normal viewer")
    v.shot("settings")
