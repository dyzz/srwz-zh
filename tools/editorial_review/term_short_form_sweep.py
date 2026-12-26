#!/usr/bin/env python3
"""简称与全名对照：全名里的片假名成分单独出现时，译文应与某个全名的译法有共同字。

term_deviation_sweep 只学两字以上、占多数的译法，像「ジン」全译成“金”（一个字、又是多数）就查不到。
这里反过来查：以全名（术语表、机体/武器/人名等短条目）的译法为准，列出简称对不上的行。

    python3 tools/editorial_review/term_short_form_sweep.py --jp JP.json --out OUT.json
"""
from __future__ import annotations
import argparse, collections, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import term_deviation_sweep as d  # noqa: E402

RUN = re.compile(r"[ァ-ヺー]{2,}")
CLAUSE = re.compile(r"[。、！？!?「」『』（）…\n]|[ぁ-ゖ]{2,}")


def grams(zh: str) -> set[str]:
    s = "".join(re.findall(r"[一-鿿A-Za-z0-9]", zh))
    return {s[i:i + 2] for i in range(len(s) - 1)} or ({s} if s else set())


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--jp", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    owners: dict[str, dict[str, set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    def own(jp, zh):
        for run in set(RUN.findall(jp)):
            owners[run][jp].add(zh)
    for t in d.load_global_glossary(d.GLOSSARY_DIR):
        for s in t["source_terms"]: own(str(s), d.normalized_zh(str(t["translation"])))
    records = d.load_records(a.jp); prose = {}
    for r in records:
        jp = d.logical(r["jp"])
        if len(jp) <= 24 and not CLAUSE.search(jp) and r["surface"] not in ("story-dialogue", "battle"): own(jp, r["zh_norm"])
        else: prose.setdefault((jp, r["zh_norm"]), []).append((r["id"], r["surface"]))
    ref = {p: set().union(*(grams(z) for zs in o.values() for z in zs)) for p, o in owners.items()}
    total, miss = collections.Counter(), collections.defaultdict(list)
    for (jp, zh), ids in prose.items():
        for run in set(RUN.findall(jp)):
            if run not in ref or run in d.GENERIC_KATAKANA: continue
            total[run] += 1
            if not (ref[run] & grams(zh)): miss[run].append({"jp": jp, "zh": zh, "ids": [i for i, _ in ids]})
    out = [{"term": p, "rows": total[p], "missing": len(m), "names": {k: sorted(v)[:3] for k, v in list(owners[p].items())[:4]}, "lines": m} for p, m in miss.items()]
    out.sort(key=lambda x: (-x["missing"] / x["rows"], -x["missing"]))
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("成分", len(total), "有对不上的", len(out), "行", sum(x["missing"] for x in out)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
