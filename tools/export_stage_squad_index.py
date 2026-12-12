"""Export per-chunk squad slots from both stock discs and audit the locked inventory."""
import argparse
import csv
import json
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.refreeze_stage_default_formation_inventory import _decoded_chunks
from tools.srwz.iso9660 import member_map, scan_iso9660
from tools.srwz.stage_formations import squad_table_offsets, load_locked_stage_default_formations
from tools.srwz.text import load_text_table


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def disc(edition):
    path = ROOT / f"build/iso/sources/{edition}.iso"
    members = member_map(scan_iso9660(path))
    with path.open("rb") as stream:
        def read(name):
            member = members[name]
            stream.seek(member.extent_lba * 2048)
            return stream.read(member.size)
        stage, hb = read("DATA/STAGE.BIN"), read("HEDBDY/HB.BIN")
    return stage, hb, _decoded_chunks(stage, hb)


def hx(value):
    return f"0x{value:06X}"


def candidates(data):
    # Independent shape scan. No dictionary, adjacent-row or list-head requirement.
    for r in range(0, len(data) - 51, 4):
        if data[r+4] >= 30 or not data[r+5] or data[r+37] or any(data[r+50:r+52]):
            continue
        raw = data[r+5:r+38].rstrip(b"\0")
        if len(raw) % 2 or b"\0" in raw:
            continue
        try:
            text = raw.decode("cp932")
        except UnicodeDecodeError:
            continue
        if all(ord(c) >= 0x3000 and not 0xe000 <= ord(c) <= 0xf8ff for c in text):
            yield r+5, text


def write(out, name, header, rows):
    with (out / (name + ".tsv")).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(header.split())
        writer.writerows(rows)


def main(out):
    inv = load("config/stage-default-formation-inventory.json")
    langs = [load(f"corpus/{lang}/menu/stage-default-formations.json")["translations_by_source_text"]
             for lang in ("zh", "zh-hant", "zh-hant-hk")]
    stage, hb, original = disc("original")
    best = disc("best")[2]
    table = load_text_table(ROOT / "vendor/upstream-python/project/tbl_all.json")
    groups = load_locked_stage_default_formations(stage, hb, table, inv)
    auto = {(g.stage_index, c.offset): c.source_text for g in groups
            if g.layout == "formation18+33+1" for c in g.cells}
    if set(original) != set(range(205)) or set(best) != set(original):
        raise ValueError("STAGE coverage drift")
    extras = []
    for edition, chunks, base in (("Original", original, 0x7566F0), ("Best", best, 0x756EF0)):
        owned = {(i, a) for i, b in chunks.items() for a in squad_table_offsets(b, base=base)}
        raw = {(i, a): t for i, b in chunks.items() for a, t in candidates(b)}
        if owned != auto.keys() or any(raw.get(k) != t for k, t in auto.items()):
            raise ValueError(f"{edition} squad coverage or text drift")
        for i, a in sorted(raw.keys() - owned):
            b = chunks[i]
            cond = struct.unpack_from("<i", b, a-5)[0]
            pointer = struct.unpack_from("<I", b, a-1)[0]
            if len(raw[i, a]) == 1 and base <= pointer < base + len(b):
                reason = "地址字节与单字重叠 " + hx(pointer)
            elif len(raw[i, a]) == 16 and not -1 <= cond <= 65535:
                reason = "句末片段，条件值超出原盘样本范围"
            else:
                reason = "需人工复查"
            extras.append([edition, i, hx(a), raw[i, a], cond, reason])
    rows, other, summary = [], [], []
    for i, b in original.items():
        filename = b[48:64].split(b"\0")[0].decode("ascii")
        start, aux = len(rows), len(other)
        for g in groups:
            if g.stage_index != i:
                continue
            for c in g.cells:
                a, t = c.offset, c.source_text
                names = [t] + [lang[t] for lang in langs]
                if (i, a) in auto:
                    cond = struct.unpack_from("<i", b, a-5)[0]
                    fixed = (t in ("ガリア部隊", "レオパルド隊") or
                             (t == "炎のＭＳ乗り" and 16 <= i <= 21))
                    rows.append([i, filename, hx(a), a, hx(a-5), b[a-1], *names,
                                 cond, hx(0x7566F0+a), hx(0x756EF0+a), "补收" if fixed else ""])
                else:
                    other.append([i, filename, hx(a), a, *names, g.layout, g.slot_size])
        summary.append([i, filename, len(rows)-start, len(other)-aux,
                        len({r[6] for r in rows[start:]}), sum(bool(r[-1]) for r in rows[start:])])
    rows.sort(key=lambda r: (r[0], r[3]))
    other.sort(key=lambda r: (r[0], r[3]))
    out.mkdir(parents=True, exist_ok=True)
    write(out, "stages", "块号 文件 自动编队槽 其他槽 不同自动队名 补收", summary)
    write(out, "squads", "块号 文件 名称偏移 十进制 记录起点 队号原值 日文 简中 台繁 港繁 条件 原版名址 Best名址 本次", rows)
    write(out, "other", "块号 文件 名称偏移 十进制 日文 简中 台繁 港繁 布局 槽字节", other)
    write(out, "candidates", "版本 块号 偏移 解码内容 条件值 排查说明", extras)
    print(len(rows), len(other), Counter(r[-1].split()[0] for r in extras))
    return summary, rows, other


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
