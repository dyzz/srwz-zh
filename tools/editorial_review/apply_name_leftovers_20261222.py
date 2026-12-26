#!/usr/bin/env python3
"""Replace leftover name variants with the settled name (short forms, 2026-12-22).

Each rule is (locales, Japanese, old, new): a record changes only when its own
Japanese holds the name.  Default is a dry run; --apply writes corpus + receipt.
"""
import argparse, collections, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/editorial_review")]
import term_deviation_sweep as sweep

LOC = {"zh": "corpus/zh", "tw": "corpus/zh-hant", "hk": "corpus/zh-hant-hk"}
RECEIPT = ROOT / "config/editorial/name-leftovers-20261222.json"
A, R = ("zh", "tw", "hk"), ("tw", "hk")


# Titles sharing the runtime keyword (config/zh-hant/editorial-keeps.json) and one fixed-size COMPDATA slot.
KEEP = {"library-text/3047a5822bc88af9", "library-text/539973d146a5b600", "library-text/75ffde2e746d9399",
        "menu/Compdata/00/0177"}


def one(locales, ja, *pairs, skip=(), only=None):
    return [(l, ja, old, new, skip, only) for l in locales for old, new in pairs]


RULES = [
    *one(A, "ダッガー", ("达加", "达格"), ("達加", "達格")),
    *one(A, "ウッダー", ("乌达", "伍德"), ("烏達", "伍德")),
    *one(A, "バウンド・ド", ("巴乌德·多格", "猎犬"), ("巴烏德·多格", "獵犬")),
    *one(A, "マラサイ", ("马拉赛", "玛拉塞"), ("馬拉賽", "瑪拉塞")),
    *one(("zh",), "ヴェステンフルス", ("韦斯滕弗斯", "威斯藤夫鲁斯")),
    *one(("tw",), "ヴェステンフルス", ("韋斯滕弗斯", "威斯坦弗斯"), ("威斯藤夫魯斯", "威斯坦弗斯")),
    *one(("hk",), "ヴェステンフルス", ("韋斯滕弗斯", "西川"), ("威斯藤夫魯斯", "西川")),
    *one(("zh",), "ミハエル", ("米海尔", "迈克尔")),
    *one(A, "セイラン", ("赛兰", "塞兰"), ("賽蘭", "塞蘭")),
    *one(A, "ガチコ", ("加其科", "加奇科")),
    *one(("zh",), "オノゴロ", ("欧诺戈罗岛", "淤能碁吕岛")),
    *one(("tw",), "オノゴロ", ("歐諾戈羅島", "淤能碁呂島")),
    *one(("hk",), "オノゴロ", ("歐諾戈羅島", "奧羅歌諾島")),
    *one(A, "アングイス", ("安古伊斯", "安圭斯")),
    *one(("zh",), "シンゴ", ("真吾", "新吾")),
    *one(R, "シンゴ", ("真吾", "辛格"), ("新吾", "辛格")),
    *one(A, "モルゲンレーテ", ("摩根雷提社", "曙光社")),
    *one(("zh",), "ボルジャーノ", ("波尔加诺", "波佳诺")),
    *one(R, "ボルジャーノ", ("波爾加諾", "菠魯迦納"), ("波佳諾", "菠魯迦納")),
    *one(A, "キスラー", ("基斯勒", "基斯拉")),
    *one(("zh",), "フェイ率いる", ("菲率", "飞率")),
    *one(R, "フェイ率いる", ("菲率", "飛率")),
    *one(("zh", "tw"), "ヤキン・ドゥーエ", ("雅金·杜埃", "雅金·杜威")),
    *one(("hk",), "ヤキン・ドゥーエ", ("雅金·杜埃", "揚京·杜埃"), ("雅金·杜威", "揚京·杜埃")),
    *one(A, "タンパグンダ", ("丹帕冈达", "坦帕古达"), ("丹帕岡達", "坦帕古達")),
    *one(("zh",), "ヤーパン", ("亚邦", "雅邦")),
    *one(("tw",), "ヤーパン", ("亞邦", "雅邦")),
    *one(("zh",), "エクソダス", ("大迁徙", "大逃亡")),
    *one(("tw",), "エクソダス", ("大遷徙", "艾可達斯")),
    *one(("hk",), "エクソダス", ("大遷徙", "逃難行動")),
    *one(A, "スペースコロニー", ("太空殖民", "宇宙殖民"), only="library"),
    *one(("zh",), "スペースノイド", ("宇宙居民", "宇宙移民"), only="library"),
    *one(A, "リフボーダー", ("滑空手", "滑空者")),
    *one(A, "チェンガンで", ("链枪", "锯刃枪"), ("鏈槍", "鋸刃槍")),
    *one(A, "チェンガンチェーン", ("链枪链", "锯刃枪的链刃"), ("鏈槍鏈", "鋸刃槍的鏈刃")),
    *one(A, "フライング・リング", ("用飞环", "用飞行环"), ("用飛環", "用飛行環")),
    *one(A, "ダブルオール", ("双O", "双桨"), ("雙O", "雙槳")),
    *one(A, "ドーム", ("圆顶外", "穹顶外"), ("圓頂外", "穹頂外"), ("伊诺森特的圆顶", "伊诺森特的穹顶"),
         ("伊諾森特的圓頂", "伊諾森特的穹頂")),
    *one(A, "テストパイロット", ("试验驾驶员", "试飞员"), ("测试驾驶员", "试飞员"),
         ("試驗駕駛員", "試飛員"), ("測試駕駛員", "試飛員")),
    *one(A, "メモリーカード", ("存储卡", "记忆卡"), ("存儲卡", "記憶卡")),
    *one(A, "ペインを中心", ("范托姆佩因", "幻痛部队"), ("范托姆佩因", "幻痛部隊")),
    *one(("zh",), "スカルムーン基地", ("骷髅月球基地", "骷髅月基地")),
    *one(("tw",), "スカルムーン基地", ("骷髏月球基地", "斯卡蒙月球基地"), ("骷髏月基地", "斯卡蒙月球基地")),
    *one(("hk",), "スカルムーン基地", ("骷髏月球基地", "骷髏月基地")),
    *one(A, "ベーシックオーダー", ("基础指令", "基本方案"), ("基本指令", "基本方案"),
         ("基礎指令", "基本方案")),
    # regional names whose full form was settled but whose short form was not
    *one(("hk",), "シャア", ("夏亞", "馬沙")),
    *one(("tw",), "ロアノーク", ("羅阿諾克", "羅安那克"), ("羅亞諾克", "羅安那克")),
    *one(("hk",), "ロアノーク", ("羅阿諾克", "羅洛古"), ("羅亞諾克", "羅洛古")),
    *one(("tw",), "ネオ・ロアノーク", ("尼奧·", "尼歐·")),
    *one(("tw",), "コダマ", ("古塔瑪", "柯妲瑪")),
    *one(("hk",), "コダマ", ("古塔瑪", "高達瑪")),
    *one(("tw",), "フロスト", ("弗羅斯特", "佛羅斯特"), skip=("弗羅斯特組合",)),
    *one(("hk",), "フロスト", ("弗羅斯特", "福洛斯特"), skip=("弗羅斯特組合",)),
    *one(R, "ベルナル", ("貝爾納爾", "貝魯那魯")),
    *one(R, "ワトソン", ("沃森", "華生")),
    *one(R, "ハマー", ("哈默", "哈曼")),
    *one(R, "エイジ", ("艾吉", "艾基")),
    *one(R, "メンテナー", ("曼泰納", "門帝拿")),
    *one(("tw",), "ローラハ", ("達里達·羅拉哈·錢德拉", "達利達·洛拉帕·錢德拉")),
    *one(("hk",), "ローラハ", ("達里達·羅拉哈·察多拉", "達利泰·洛克哈·察多拉")),
    *one(("hk",), "ディアス", ("迪亞斯", "戴亞斯")),
    *one(("hk",), "ヤザン", ("亞贊", "日札")),
    *one(("hk",), "キングゲイナー", ("王者基拿", "帝皇基拿")),
    *one(("hk",), "ドームポリス", ("穹頂都市", "圓拱城邦"), skip=("world-map",)),
    *one(R, "トリプルメガソニック砲", ("三聯米加音速炮", "三重巨體音速槍")),
    *one(R, "第７次宇宙戦争", ("第7次宇宙戰爭", "第七次宇宙戰爭")),
    *one(("tw",), "ロゴス", ("LOGOS", "理法")),
    *one(("tw",), "ガルバルディ", ("加里波第", "卡爾巴迪")),
    *one(R, "プラント", ("PLANT", "P.L.A.N.T."), skip=("world-map",)),
    *one(("tw",), "オーバーデビル", ("超限惡魔", "極限惡魔")),
    *one(("tw",), "エゥーゴ", ("的奧古，", "的幽谷，")),
    *one(("hk",), "エゥーゴ", ("的奧古，", "的奧干，")),
    *one(("tw",), "ザンボット３", ("贊波特3", "桑波特3")),
    *one(("hk",), "ザンボット３", ("贊波特3", "珍寶3")),
    *one(("tw",), "シベリア鉄道", ("西伯利亞鐵路", "西伯利亞鐵道"), only="menu"),
    *one(("tw",), "ゲイン", ("該隱", "肯恩")),
    *one(("hk",), "ゲイン", ("該隱", "紀因")),
    *one(R, "アーガマ", ("阿伽瑪會合", "阿卡馬會合")),
    *one(R, "キエル", ("姬艾爾", "基艾爾")),
    *one(("hk",), "アウル", ("奧爾的", "亞路的")),
    *one(R, "ジエー", ("極艾", "吉耶")),
    *one(("tw",), "デュランダル", ("迪蘭達爾", "杜蘭朵")),
    *one(("hk",), "デュランダル", ("迪蘭達爾", "戴蘭達")),
    *one(R, "エウレカ", ("優萊卡", "艾蕾卡")),
    *one(("tw",), "ジブリール", ("吉布利爾", "吉布列")),
    *one(("hk",), "ジブリール", ("吉布利爾", "捷布利路")),
    *one(("tw",), "ドロシー", ("多蘿西", "桃樂絲")),
    *one(("hk",), "ドロシー", ("多蘿西", "多麗絲")),
    *one(R, "ノルブ", ("諾爾布", "諾魯布")),
    *one(("hk",), "シロッコ", ("西羅克", "斯洛哥")),
    *one(R, "レーベン", ("雷本", "雷朋")),
    *one(R, "ケンゴウ", ("肯剛", "建吾")),
    *one(R, "シルヴィア", ("西爾維婭", "西薇亞")),
    *one(R, "アネモネ", ("阿尼莫奈", "安妮莫奈")),
    *one(R, "アメリア", ("阿美利亞", "亞美利亞")),
    *one(("tw",), "ティターンズ", ("提坦斯", "迪坦斯")),
    *one(("hk",), "ティターンズ", ("提坦斯", "泰坦斯")),
    *one(R, "スペースノイド", ("宇宙移民", "宇宙居民")),
]


def pattern(old):
    # a stored row break (real or literal) may fall inside the name
    return re.compile(r"(?:\\n　?|\n　?)?".join(re.escape(c) for c in old))


def swap(new, keep_split):
    """Keep a row break that fell inside the old name: same place, or after the name in dialogue."""
    def go(m):
        hit = re.search(r"\\n　?|\n　?", m.group())
        if not hit:
            return new
        at = min(hit.start(), len(new)) if keep_split else len(new)
        return new[:at] + hit.group() + new[at:]
    return go


def digits(text):
    return text.translate({ord(c): ord(c) + 0xFEE0 for c in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ."})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jp", type=Path, required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    out, edits, missing = [], collections.defaultdict(dict), []
    for loc, root in LOC.items():
        sweep.CORPUS_ROOT = ROOT / root
        for r in sweep.load_records(a.jp):
            if loc != "zh" and r["id"] in KEEP:
                continue
            text = r["zh"]
            jp = r["jp"].replace("\n", "")  # library source is hard-wrapped, a name may straddle rows
            for l, ja, old, new, skip, only in RULES:
                if l != loc or ja not in jp or any(s in r["id"] or s in text for s in skip):
                    continue
                if only and not r["surface"].startswith(only):
                    continue
                for o in {old, digits(old)}:
                    text = pattern(o).sub(swap(new, not re.search("story|dialogue|battle", r["surface"])), text)
            if text == r["zh"]:
                continue
            path = Path(r["file"])
            path = path if path.is_absolute() else ROOT / path
            edits[path][r["zh"]] = text
            out.append({"locale": loc, "id": r["id"], "file": str(path.relative_to(ROOT)), "ja": r["jp"],
                        "before": r["zh"], "after": text})
    for path, pairs in edits.items():
        body = path.read_text(encoding="utf-8")
        for old, new in pairs.items():
            x, y = json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False)
            if x not in body:
                missing.append((str(path), old[:60]))
            body = body.replace(x, y)
        json.loads(body)
        if a.apply:
            path.write_text(body, encoding="utf-8")
    if a.apply:
        RECEIPT.write_text(json.dumps({"schema_version": 1, "date": "2026-12-22",
            "basis": "名字表／术语表已定的译名，简称或个别记录漏改；用户 2026-12-22 要求先排除此类问题。",
            "changes": out}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        json.dump(out, sys.stdout, ensure_ascii=False)
    print(len(out), "records", len(edits), "files; not found in file:", missing, file=sys.stderr)


if __name__ == "__main__":
    main()
