"""Bring the pilot name-plate dictionary in line with the approved full names (user 2026-12-22).

remaining-ui.json ``display_names_by_source_text`` feeds the in-game pilot names. Its surnames were
written before the regional name table and kept the old renderings. Updates the dictionary, matching display-name
entries and, for Taiwan/Hong Kong, the SP name references. Default is a dry run; --apply writes.
"""
import argparse, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SP = "config/products/special-disc/"
NAMES = {
    "zh": {"ダリダ・ローラハ": "达里达·罗拉哈"},
    "tw": {
        "アッカマン": "阿卡曼", "アディール": "安迪爾", "アルザミール": "阿魯扎米爾", "カクーラー": "卡庫拉",
        "ガジット": "卡吉特", "キラー・ザ": "奇拉薩", "クン": "昆", "グーニー": "葛尼", "ゲネラール": "蓋涅拉魯",
        "グレース・フリード": "葛芮絲·弗瑞德", "フリード": "弗瑞德", "コジロー": "克吉洛", "コダマ": "柯妲瑪",
        "サルサミル": "薩魯薩米爾", "シス": "希斯", "シデン": "西登", "セアック": "謝亞克", "タイレル": "泰瑞爾",
        "ダリダ・ローラハ": "達利達·洛拉帕", "トライン": "特萊因", "ド・アリシア": "朵·艾利西亞",
        "ノーティラス": "羅迪拉斯", "ハマー": "哈曼", "ファラオ": "法拉歐", "フォーラ": "弗勒", "フロスト": "佛羅斯特",
        "ブルターク": "布爾塔克", "ベッケナー": "貝凱納", "ベルナル": "貝魯那魯", "ボルジャーノ": "菠魯迦納",
        "ミーム": "彌姆", "ムンザ": "蒙札", "メンテナー": "門帝拿", "モリ": "莫里", "リリアント": "利利安多",
        "ルーシェ": "路歇", "レジェ": "雷潔", "ロアノーク": "羅安那克", "ロイ": "洛伊", "ロンド": "隆德",
        "ワトソン": "華生", "ヴェステンフルス": "威斯坦弗斯"},
    "hk": {
        "アッカマン": "阿卡曼", "アディール": "安迪爾", "アルザミール": "阿魯沙米", "カクーラー": "格古拿",
        "ガジット": "卡吉特", "キラー・ザ": "奇拉薩", "クン": "昆", "グーニー": "葛尼", "ゲネラール": "蓋涅拉魯",
        "グレース・フリード": "葛芮絲·弗蕾特", "フリード": "弗蕾特", "コジロー": "哥支朗", "コダマ": "高達瑪",
        "サルサミル": "薩魯薩米爾", "シス": "希斯", "シーン": "仙", "セアック": "謝亞克", "タイレル": "泰尼爾",
        "ダニンガン": "達寧安", "ダリダ・ローラハ": "達利泰·洛克哈", "トライン": "特萊因",
        "ド・アリシア": "朵·艾利西亞", "ノーティラス": "羅迪拉斯", "ハマー": "哈曼", "バウアー": "包維",
        "ファラオ": "花拉奧", "フォーラ": "佛拉", "フロスト": "福洛斯特", "ブルターク": "保路特",
        "ベルナル": "貝魯那魯", "ボルジャーノ": "菠魯迦納", "ミーム": "彌姆", "ムンザ": "蒙札", "メンテナー": "門帝拿",
        "モリ": "莫里", "リリアント": "利利亞", "ルーシェ": "露茜", "レジェ": "雷潔", "ロアノーク": "羅洛古",
        "ロイ": "洛伊", "ワトソン": "華生", "ヴェステンフルス": "西川"},
}
LOC = {"zh": "corpus/zh", "tw": "corpus/zh-hant", "hk": "corpus/zh-hant-hk"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jp", type=Path, required=True)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    by_sha = json.loads(a.jp.read_text())["by_sha"]
    log = []

    def edit(rel, visit):
        path = ROOT / rel
        raw = path.read_text(encoding="utf-8")
        doc = json.loads(raw)
        indent = len(re.match(r"\{\n( +)", raw).group(1))
        dump = lambda: json.dumps(doc, ensure_ascii=False, indent=indent) + ("\n" if raw.endswith("\n") else "")
        if dump() != raw:
            raise SystemExit(f"{rel}: not in canonical JSON form")
        visit(doc, lambda what, old, new: log.append({"file": rel, "name": what, "before": old, "after": new}))
        if a.apply:
            path.write_text(dump(), encoding="utf-8")

    def entries(node):
        if isinstance(node, dict):
            yield node
            for v in node.values():
                yield from entries(v)
        elif isinstance(node, list):
            for v in node:
                yield from entries(v)

    for loc, names in NAMES.items():
        def dictionary(doc, note):
            table = doc["display_names_by_source_text"]
            for ja, new in names.items():
                if table[ja] != new:
                    note(ja, table[ja], new); table[ja] = new
            for e in entries(doc):
                if "source_text_sha256" in e and re.search("^display-name/pilot/.*/family$", e.get("id", "")):
                    new = names.get(by_sha.get(e["source_text_sha256"]))
                    if new and e.get("translation") != new:
                        note(e["id"], e["translation"], new); e["translation"] = new
        edit(f"{LOC[loc]}/menu/remaining-ui.json", dictionary)

        def reference(doc, note):
            for ja, new in names.items():
                if ja in doc["pilots"] and doc["pilots"][ja] != [new]:
                    old = doc["pilots"][ja]
                    if len(old) != 1:
                        raise SystemExit(f"{loc} {ja}: several names {old}")
                    note(ja, old[0], new); doc["pilots"][ja] = [new]
        base = "" if loc == "zh" else f"config/zh-hant/sp-configs/{loc}/"
        edit(base + SP + "shared-name-reference.json", reference)
        if loc == "zh":
            continue

        def unified(doc, note):
            for e in doc["entries"]:
                new = names.get(e.get("source_text"))
                if new and e.get("field") == "family" and e["translation"] != new:
                    note(e["source_text"], e["translation"], new); e["translation"] = new
        edit(base + SP + "name-unification-20261017.json", unified)

        def strings(doc, note):
            for e in doc["entries"]:
                new = names.get(e.get("japanese"))
                if not new:
                    continue
                if e["kind"] == "string":     # fixed byte range: two bytes a character, zero filled
                    room = int(e["end"], 16) - int(e["offset"], 16) - 2 * len(new)
                    if room < 0:
                        raise SystemExit(f"{loc} {e['japanese']}: {new} does not fit at {e['offset']}")
                    new += "{00}" * room
                if e["text"] != new:
                    note(e["japanese"], e["text"], new); e["text"] = new
        edit(f"config/zh-hant/sp-strings/{loc}.json", strings)
    if a.apply:
        (ROOT / "config/editorial/pilot-name-dict-20261222.json").write_text(json.dumps(
            {"schema_version": 1, "date": "2026-12-22", "basis": "姓名牌字典按已批准的全名译名同步；依据 config/zh-hant/regional-names.json 与图鉴全名。",
             "changes": log}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in log:
        print(r["file"].split("/")[-1][:26], r["file"].split("/")[1:4:2], r["name"], r["before"], "→", r["after"])
    print(len(log))


if __name__ == "__main__":
    main()
