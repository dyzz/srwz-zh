"""Stand-ins for the menu pictures our discs changed, which no old HD pack has.

    python3 zh_placeholders.py OLD_PACK/replacements PICTURES OUTPUT/replacements \\
        --disc hans=ISO --disc hant=ISO [--title REF ...]

Give one single-language disc per script; the pictures are the same in Original
and BEST. PICTURES gets one picture to paint on per page and script, four times
the size: the old pack's own where the disc kept the Japanese one, the disc's
enlarged elsewhere. Menu pages are grey there, their colours are added here.
Pictures already there are used as they are, so paint over them and run again.
OUTPUT/ui-zh-regions is written anew; nothing else there is touched.
"""

import argparse
import base64
import json
from pathlib import Path
import subprocess
import zlib

import build_table as B  # first: it sets the paths
from build_table import CSM1, OVERLAY, PROFILES, ROOT, SOURCES, np, xxh
from PIL import Image
from srwz.codec import decode_production
from srwz.iso9660 import member_map, scan_iso9660
from srwz.tim2 import parse_tim2

S = 4
PAGES = 1, 2, 3, 4, 5, 6, 7  # chunks of KVMDATA with letters our discs changed
FRAMES = 1  # this one is frames and icons but for one label: only what changed is made
OPAQUE, SCENARIO_OPAQUE = "36f2d5094877f186", "178b28d2bd534f82"  # white on black in the old pack
TITLES = "c5d97859a8d8763b", "fbcc017b59df2313"
TITLE = "f8a74f305c3ca40c", "d39dce73c5a902d4"


def enlarge(a):
    """One plane of floats at S times the size."""
    im = Image.fromarray(np.asarray(a, np.float32), "F")
    return np.asarray(im.resize((im.width * S, im.height * S), Image.LANCZOS))


def around(changed, n=2):
    """The changed texels and those up to n away, at S times the size."""
    p = np.pad(changed, n)
    h, w = changed.shape
    out = np.zeros_like(changed)
    for y in range(2 * n + 1):
        for x in range(2 * n + 1):
            out |= p[y:y + h, x:x + w]
    return out.repeat(S, 0).repeat(S, 1)


def steep(level):
    """The old pack's letters have harder edges than plain enlarging gives."""
    return ((level - 0.34) / 0.4).clip(0, 1)


def is_ramp(colours):
    """Whether a palette runs steadily from one colour to another. Frames have
    others, where a value between two neighbours is not a colour between them;
    those come straight from the disc and ignore the grey picture."""
    steps = np.diff(np.ascontiguousarray(colours).view(np.uint8).reshape(16, 4).astype(int), axis=0)
    return bool(((steps >= 0).all(0) | (steps <= 0).all(0)).all())


def paint(grey, index, colours):
    """A grey picture in the colours of one 16-step palette. What is clear comes
    from the game's own picture, as a trace of grey on the background would show
    as a black box; strokes painted beyond it count too."""
    level = grey.astype(np.float32) / 17
    table = np.ascontiguousarray(colours).view(np.uint8).reshape(16, 4)
    rgba = np.stack([np.interp(level, range(16), table[:, c]) for c in range(4)], 2)
    alpha = Image.fromarray(table[index, 3]).resize(level.shape[::-1], Image.BILINEAR)
    rgba[..., 3] = np.maximum(alpha, np.where(level >= 4, rgba[..., 3], 0))
    return rgba


def picture(index, colours):
    """Any palette: enlarge the colours, weighted by alpha."""
    rgba = colours[index].astype(np.float32)
    alpha = enlarge(rgba[..., 3])
    rgb = [enlarge(rgba[..., c] * rgba[..., 3]) / np.maximum(alpha, 1) for c in range(3)]
    return np.stack([*rgb, alpha.clip(0, 128)], 2)


class Out:
    def __init__(self, old, pictures, folder):
        self.old, self.pictures, self.folder, self.names = old, pictures, folder, set()

    def hd(self, tex, clut):
        path = next((self.old / "ui").glob(f"{tex}-{clut}-*.png"), None)
        return path and np.asarray(Image.open(path).convert("RGBA"))

    def picture(self, name, make):
        """The picture to paint on: made once, then read back."""
        to = self.pictures / f"{name}.png"
        if not to.exists():
            to.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(make().round().clip(0, 255).astype(np.uint8)).save(to)
        return np.asarray(Image.open(to))

    def write(self, name, rgba, rect=None):
        if name not in self.names:
            self.names.add(name)
            x, y, w, h = (S * v for v in rect) if rect else (0, 0, *rgba.shape[1::-1])
            Image.fromarray(rgba[y:y + h, x:x + w].round().clip(0, 255).astype(np.uint8)).save(self.folder / name)


def edition(disc):
    return "best" if any(str(m).startswith("SLPS_732") for m in member_map(scan_iso9660(Path(disc)))) else "original"


def menus(out, stock, script, disc):
    (pages, records), (ours, more) = (tuple(B.menu_members(d, edition(d))) for d in (stock, disc))
    rects = B.menu_rects(records) | B.menu_rects(more)
    for number in PAGES:
        a, b = B.menu_page(pages[number]), B.menu_page(ours[number])
        tex, new = B.whole_hash(a, 1), B.whole_hash(b, 1)
        hd = out.hd(f"{tex:x}", OPAQUE)

        def make():
            if hd is None:
                return enlarge(b) * 17
            return np.where(around(a != b), steep(enlarge(b) / 15) * 255, hd[..., 0])

        grey = out.picture(f"menu-{number}-{script}", make)
        here = [q[1:] for q in rects if q[0] == number]
        # The palettes of page 2 are used on other pages too.
        for colours in [*B.palettes(ours[number]), *B.palettes(ours[2])[:2]]:
            clut = xxh(colours)
            # Cells the old pack has are left to it, frames to the game.
            left = number == FRAMES or out.hd(f"{tex:x}", f"{clut:x}") is not None
            had = {n for n, _ in B.menu_cells(a, clut, here)} if left else ()
            if is_ramp(colours):
                painted = paint(grey, b, colours)
            else:
                painted = picture(b, np.ascontiguousarray(colours).view(np.uint8).reshape(16, 4))
            if number != FRAMES:
                out.write(f"{new:x}-{clut:x}-00002214.png", painted)
            for cell, rect in B.menu_cells(b, clut, here):
                if cell not in had:
                    out.write(cell, painted, rect)


def scenario(out, stock, script, disc):
    a, b = (B.effect(d, edition(d), B.SCENARIO) for d in (stock, disc))
    hd = out.hd(f"{a.whole(0):x}", SCENARIO_OPAQUE)
    changed = around(a.pictures[0] != b.pictures[0])
    grey = out.picture(f"scenario-{script}", lambda: np.where(changed, steep(enlarge(b.pictures[0]) / 15) * 255, hd[..., 0]))
    for csa in range(16):
        colours = b.palette(0, csa)
        if colours is not None:
            out.write(f"{b.whole(0):x}-{xxh(colours):x}-00002214.png", paint(grey, b.pictures[0], colours))


def battle_titles(out, stock, script, disc):
    a, b = B.overlay_pack(stock), B.overlay_pack(disc)
    old, new = a.pictures[0], b.pictures[0]
    assert f"{a.whole(0):x}" == TITLES[0]
    clut = int(TITLES[1], 16)
    colours = next(c for c in (b.palette(bank, csa) for bank in range(8) for csa in range(16)) if c is not None and xxh(c) == clut)
    hd = out.hd(*TITLES)
    ours = out.picture(f"battle-{script}", lambda: np.where(
        around(old != new)[..., None], picture(new, colours.copy().view(np.uint8).reshape(16, 4)), hd))
    for x, y, w, h in OVERLAY[TITLES]:
        part = new[y:y + h, x:x + w]
        if not np.array_equal(part, old[y:y + h, x:x + w]):
            out.write(f"{xxh(part):x}-{TITLES[1]}-r{w}x{h}-00002254.png", ours, (x, y, w, h))


def title(out, stock, ref):
    """The title background with the version of one commit or tag printed in it."""
    badge = json.loads(subprocess.check_output(
        ["git", "show", f"{ref}:config/assets/title-menu-zh.json"], cwd=ROOT))["version_badge"]
    exe, outer, _ = PROFILES[edition(stock)]
    files = member_map(scan_iso9660(Path(stock)))
    with open(stock, "rb") as f:
        def read(name):
            f.seek(files[name].extent_lba * 2048)
            return f.read(files[name].size)
        base = B.read_words(read(exe), outer, 8)
        data = read("DATA/VT1.BIN")[base[6]:base[7]]
    data, at = bytes(decode_production(data).output), -1
    for _ in range(badge["record_index"] + 1):
        at = data.find(b"TIM2", at + 1)
    p = parse_tim2(data, offset=at).pictures[0]
    start = p.offset + p.header_size
    a = np.frombuffer(data, np.uint8, 640 * 448, start).reshape(448, 640).copy()
    c = np.frombuffer(data, "<u4", 256, start + a.size)[CSM1]
    assert xxh(c) == int(TITLE[1], 16)
    x, y, w, h = badge["rectangle"]
    mask = np.frombuffer(zlib.decompress(base64.b64decode(badge["mask_zlib_base64"])), np.uint8).reshape(h, w)
    hd = out.hd(*TITLE)[:448 * S, :640 * S].astype(np.float32)
    box = np.s_[y * S:(y + h) * S, x * S:(x + w) * S]
    for level in (1, 2):
        index = badge["palette_indexes"][level - 1]
        a[y:y + h, x:x + w][mask == level] = index
    order = (1, 2) if (mask == 1).sum() > (mask == 2).sum() else (2, 1)  # the outline first, the letters over it
    for n, level in enumerate(order):
        cover = enlarge(mask > 0 if n == 0 else mask == level).clip(0, 1)[..., None]
        colour = c[[badge["palette_indexes"][level - 1]]].view(np.uint8).astype(np.float32)
        hd[box][..., :3] = hd[box][..., :3] * (1 - cover) + colour[:3] * cover
    name = f"{xxh(a):x}-{TITLE[1]}-r640x448-00002693.png"
    out.write(name, out.picture(f"title-{badge['text']}", lambda: hd))
    print(badge["text"], name)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", type=Path)
    ap.add_argument("pictures", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--disc", action="append", required=True, metavar="SCRIPT=ISO")
    ap.add_argument("--title", action="append", default=[], metavar="REF", help="commit or tag whose title version to make")
    o = ap.parse_args()
    folder, stock = o.out / "ui-zh-regions", str(SOURCES / "original.iso")
    folder.mkdir(parents=True, exist_ok=True)
    out = Out(o.old, o.pictures, folder)
    for script, disc in (d.split("=", 1) for d in o.disc):
        for part in (menus, scenario, battle_titles):
            part(out, stock, script, disc)
    for ref in o.title or ["HEAD"]:
        title(out, stock, ref)
    for p in folder.glob("*.png"):
        if p.name not in out.names:
            p.unlink()
    print(len(out.names), "files")


if __name__ == "__main__":
    main()
