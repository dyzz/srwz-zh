#!/usr/bin/env python3
"""写入 2026-12-22 旧账清理（简体本篇 + SP 同句）。默认只预演，--write 才写。

线上意见定过的句子一律保留，只有 ONLINE_WRONG 里确认写错的例外。
"""
import collections, glob, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "work/review/full-polish-20261222"
sys.path.insert(0, str(W))
import check  # noqa: E402

flat = lambda s: re.sub(r"[\s　/]|\\n|<[^>]+>", "", s or "")
ONLINE_WRONG = {  # id: (定稿或 None=用拟稿, 错在哪里)
    "battle:03876": (None, "机体名写错，应为阿斯塔隆"),
    "story/014/dialogue/02.01/0164": (None, "人名写错，应为梅黛尤"),
    "battle:24641": ("“吉良谦！/你这杂种能懂老夫的什么梦想！”", "“能懂老夫的梦想的什么”是病句；只调语序，保留采纳的措辞"),
}
HOLD = {}
for i in ("001/01.08/0009", "002/01.05/0015", "002/01.21/0001", "004/01.29/0018"): HOLD[i] = "“明、明白”与“收、收到”都对，不统一"
for i in ("battle:06044", "battle:06061", "battle:06210"): HOLD[i] = "King Gainer 喊机体名，保留英文"
for i in ("145/02.01/1249", "150/02.01/1334"): HOLD[i] = "罗杰招牌台词，和试点一起定"
HOLD["battle:10700"] = "原文所指不明"
HOLD["010/01.11/0021"] = "译名表人工定案为“高机动型基恩II”，改成“金”是误改，已撤回"
HOLD["battle:22355"] = "2026-08-30 按语境专门定稿，并有测试锁定"
for i in ("111/01.21/0000", "111/01.25/0004", "111/01.28/0004", "111/01.31/0004", "111/01.37/0000"): HOLD[i] = "阿萨基姆的“呼呼呼”线上采纳过，同一人保持一致"
short = lambda i: i.replace("story/", "").replace("/dialogue", "")

def restyle(cur, new):
    """按原记录的换行写法落盘（选项句没有续行缩进）。"""
    if "\\n" in cur: return new.replace("/", "\\n　" if "\\n　" in cur else "\\n")
    if "\n" in cur: return new.replace("/", "\n　" if "\n　" in cur else "\n")
    return None

def main():
    write = "--write" in sys.argv
    online = json.load(open(W / "evidence/online-snapshot-20261222.json"))
    seen = {o["targetId"] for o in online if o["locale"] == "zh"}
    picks = [x for x in json.load(open(W / "picks.json")) if x["sec"] == "旧账"]
    want, kept = {}, []
    for x in picks:
        for i in x["ids"] + x["twins"]:
            new = x["new"]
            if i in seen and i not in ONLINE_WRONG: kept.append((i, "线上意见定过，不是错译")); continue
            if short(i) in HOLD: kept.append((i, HOLD[short(i)])); continue
            if i in ONLINE_WRONG and ONLINE_WRONG[i][0]: new = ONLINE_WRONG[i][0]
            want[i] = (x, new)
    rows, bad, sp_index = [], [], {}
    for i, (x, new) in want.items(): sp_index[(flat(x["ja"]), flat(x["old"]))] = (i, x, new)
    files = sorted(glob.glob(str(ROOT / "corpus/zh/story-dialogue/stage-*.json"))) + [str(ROOT / "corpus/zh/battle/srvc-lines.json")]
    files += [str(ROOT / f"corpus/zh/special-disc/{n}.json") for n in ("story-dialogue", "challenge-dialogue", "battle-lines")]
    for f in files:
        raw = open(f, encoding="utf-8").read(); doc = json.loads(raw); hit = 0
        for e in doc["entries"]:
            i, cur = e["id"], e["translation"]
            if i in want: x, new = want[i]
            elif i.startswith("sd") and len(flat(e["source_text"])) > 9 and (flat(e["source_text"]), flat(cur)) in sp_index: _, x, new = sp_index[(flat(e["source_text"]), flat(cur))]
            else: continue
            if flat(cur) != flat(x["old"]): bad.append((i, "现译已变", cur)); continue
            t = restyle(cur, new)
            if t is None: t = new.replace("/", "\\n　" if "battle" in i else "\n　")
            if not i.startswith("sd"):
                m = [k for k in check.issues(i, new) if "字母数字" not in k]
                if m: bad.append((i, m, new))
            rows.append({"id": i, "group": x["grp"], "before": cur, "after": t, "reason": x["why"], **({"online_review_error": ONLINE_WRONG[i][1]} if i in ONLINE_WRONG else {})})
            e["translation"] = t; hit += 1
        if hit:
            out = json.dumps(doc, ensure_ascii=False, indent=2) + ("\n" if raw.endswith("\n") else "")
            if len(out.splitlines()) != len(raw.splitlines()): bad.append((f, "文件格式不一致", ""))
            if write and not bad: open(f, "w", encoding="utf-8").write(out)
    lost = set(want) - {r["id"] for r in rows}
    print("写入" if write and not bad else "预演", len(rows), collections.Counter(r["id"].split("/")[0].split(":")[0] for r in rows), "保留", len(kept), "没找到", lost)
    for b in bad: print("BAD", *b)
    if write and not bad:
        json.dump({"schema_version": 1, "review_id": "legacy-polish-20261222", "authorization": "用户 2026-12-22 同意旧账处理方案，并要求线上审阅采纳过的句子除非错了都不改", "status": "written_simplified_corpus_not_built", "changes": rows, "kept": [{"id": i, "reason": r} for i, r in kept]},
                  open(ROOT / "config/editorial/legacy-polish-20261222.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return bool(bad)

if __name__ == "__main__": sys.exit(main())
