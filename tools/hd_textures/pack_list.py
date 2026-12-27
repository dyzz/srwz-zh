"""List what becomes of every picture of an old HD pack, one line each.

    python3 pack_list.py conversion-table.tsv.gz PACK LIST.csv

Needs Pillow and whole-textures.tsv.gz beside the table. The names of the
new files are in the table itself: filter its column "source".
"""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from pathlib import Path

from cut_pack import choose, pictures

HEAD = "包内文件夹", "旧文件", "转换方式", "新文件数", "输出文件夹", "游戏内来源", "说明"


def listed(table, wholes, found, twice=()):
    """Rows of HEAD for the pictures of a pack; found maps their names to paths."""
    made = defaultdict(list)
    for r in choose(table, found):
        made[r["source"]].append(r)
    known = {w["source"]: w for w in wholes}
    pictured = {s.split("-")[0] for s in known}
    for name, path in sorted(found.items(), key=lambda f: (f[1].parent.name, f[0])):
        rows, origin, note = made[name], known.get(name, {}).get("origin", ""), ""
        cut = sum("-r" in r["name"] for r in rows)
        how = "切分" if cut == len(rows) else "切分 + 整图改名" if cut else "整图改名"
        if not rows:
            if name in known:
                how, note = "不需要", "它的部件都由包里另一张图提供"
            elif name.split("-")[0] in pictured:
                how, note = "不能转", "图认得，但没有画面用这套配色"
            else:
                how, note = "不能转", "没找到用这张图的画面"
        if name in twice:
            others = "、".join(p.parent.name for p in twice[name] if p != path)
            note = "；".join(filter(None, (note, f"重名，没用 {others} 里的那张")))
        folders = "/".join(sorted({f"{r['folder']}-regions" for r in rows}))
        yield path.parent.name, name, how, len(rows), folders, origin, note


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("table", type=Path)
    ap.add_argument("pack", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--prefer", action="append", default=[], metavar="FOLDER",
                    help="of pictures with one name and size take the one in this folder")
    o = ap.parse_args()
    found, twice = pictures(o.pack, [], o.prefer)
    with gzip.open(o.table, "rt", newline="") as f, \
            gzip.open(o.table.with_name("whole-textures.tsv.gz"), "rt", newline="") as g:
        rows = list(listed(*(csv.DictReader(t, delimiter="\t") for t in (f, g)), found, twice))
    with open(o.out, "w", encoding="utf-8-sig", newline="") as f:  # the mark lets Excel read Chinese
        csv.writer(f).writerows([HEAD, *rows])
    for (how, note), n in Counter((r[2], r[6].split("；")[0] if not r[3] else "") for r in rows).most_common():
        print(n, how, note)


if __name__ == "__main__":
    main()
