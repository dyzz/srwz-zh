from __future__ import annotations

import base64
import hashlib
import json
import struct
import unittest
import zlib
from pathlib import Path

from tools.build_full_story_components import (
    ALL_COMPONENT_MEMBERS,
    COMPONENT_BUILD_GROUPS,
)
from tools.editorial_review.apply_confirmed_z2_shared_terms import (
    FEI_PERSON_SOURCE_IDS,
)
from tools.srwz.title_menu import (
    RAMP_LEVEL_COUNT,
    SELECTED_RAMP_BASE,
    TITLE_LABEL_HEIGHT,
    TITLE_LABEL_WIDTH,
    TITLE_TEXTURE_HEIGHT,
    TITLE_TEXTURE_WIDTH,
    UNSELECTED_RAMP_BASE,
    apply_title_menu_masks,
)
from tools.srwz.compact_authoring import unscoped_text
from tools.srwz.stage import STAGE_BASE_ADDRESS
from tools.srwz.stage_formations import _scan_packed8_groups
from tools.srwz.text import encode_text, load_text_table
from tools.srwz.release_font import (
    audit_entry_font,
    baseline_with_protected_original_glyphs,
)
from tools.srwz.release_font_policy import (
    DEFAULT_WIDTH_CLASS,
    allocation_width_class,
)
from tools.srwz.font import GLYPH_SIZE, standard_glyph_index
from tools.srwz.chinese_layout import (
    dialogue_line_widths,
    fit_chinese_dialogue_layout,
    logical_dialogue_text,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load(relative: str) -> dict:
    return json.loads((PROJECT_ROOT / relative).read_text(encoding="utf-8"))


def _mapping_sha256(assignments: list[dict]) -> str:
    rows = sorted(
        (item["character"], item["code"], item["glyph_index"])
        for item in assignments
    )
    return hashlib.sha256(
        json.dumps(
            rows,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


class ReleaseWorkflowTest(unittest.TestCase):
    def test_dialogue_layout_reflows_without_shortening_text(self) -> None:
        source = "“我们也对迪兰达尔议长的所作所为心存疑虑。”"
        fitted = fit_chinese_dialogue_layout(source)
        self.assertEqual(fitted.preserved_reason, "reflowed_to_fit")
        self.assertEqual(
            logical_dialogue_text(fitted.text),
            logical_dialogue_text(source),
        )
        self.assertLessEqual(len(fitted.line_widths), 3)
        self.assertLessEqual(max(fitted.line_widths), 21)

    def test_dialogue_layout_preserves_valid_manual_breaks(self) -> None:
        source = "“第一行。”\n　第二行。”"
        fitted = fit_chinese_dialogue_layout(source)
        self.assertEqual(fitted.preserved_reason, "already_fits")
        self.assertEqual(fitted.text, source)
        self.assertEqual(fitted.line_widths, dialogue_line_widths(source))

    def test_protected_stock_punctuation_is_valid_localized_text(self) -> None:
        class Table:
            inverse_characters = {"」": 0x8176}
            characters = {0x8176: "」"}

        baseline = {
            "table": Table(),
            "extended_entries": (),
            "font": b"\x01" * (
                (standard_glyph_index(0x8176) + 1) * GLYPH_SIZE
            ),
            "base_assignments": {},
            "proposal_assignments": {},
        }
        protected = baseline_with_protected_original_glyphs(
            baseline,
            {
                "protected_source_characters": "」",
                "protected_original_codes": ["8176"],
            },
        )
        coverage = audit_entry_font(
            [{"id": "bazaar", "translation": "」"}],
            protected,
        )
        self.assertEqual(coverage["missing_character_count"], 0)
        self.assertEqual(coverage["original_font_visible_character_count"], 0)
        self.assertEqual(coverage["selected_font_visible_character_count"], 1)

    def test_v030_044_missing_glyphs_use_unique_default_width_slots(self) -> None:
        snapshot = _load("config/encoding/zh-release-font-assignments.json")
        expected = {
            "齑": ("9670", 4080),
            "糗": ("9674", 4084),
            "犊": ("9675", 4085),
            "阎": ("9678", 4088),
            "黾": ("9689", 4105),
            "锄": ("968A", 4106),
            "剿": ("968F", 4111),
            "噫": ("9690", 4112),
            "欸": ("9691", 4113),
            "炬": ("969B", 4123),
        }
        rows = {
            row["character"]: row
            for row in snapshot["primary_assignments"]
            if row["character"] in expected
        }
        self.assertEqual(
            {
                character: (row["code"], row["glyph_index"])
                for character, row in rows.items()
            },
            expected,
        )
        self.assertTrue(
            all(
                row["allocation_width_class"] == DEFAULT_WIDTH_CLASS
                and allocation_width_class(int(row["code"], 16))
                == DEFAULT_WIDTH_CLASS
                for row in rows.values()
            )
        )
        self.assertEqual(len({row["code"] for row in rows.values()}), 10)
        self.assertEqual(len({row["glyph_index"] for row in rows.values()}), 10)
        remaining_codes = {
            row["code"] for row in snapshot["remaining_allocation_candidates"]
        }
        self.assertTrue(
            remaining_codes.isdisjoint(
                expected_code for expected_code, _ in expected.values()
            )
        )

    def test_bazaar_confirmation_fragments_keep_corner_brackets(self) -> None:
        remaining = _load("corpus/zh/menu/remaining-ui.json")
        fragments = remaining["slps_context_ui_by_offset"]
        self.assertEqual(fragments["0x33DA60"], "」将被购买。")
        self.assertEqual(fragments["0x33DA98"], "」售　")

    def test_v030_039_stage_107_feedback_decisions(self) -> None:
        stage = _load("corpus/zh/story-dialogue/stage-107.json")
        translations = {
            entry["id"]: entry["translation"] for entry in stage["entries"]
        }
        expected = {
            "story/107/dialogue/02.03/0054": (
                '“然后，我一直惦记着你……\n\u3000一直想为那天的事跟你说声对不起……”'
            ),
            "story/107/dialogue/02.03/0091": (
                '“然后，我一直惦记着你……\n\u3000一直想为那天的事跟你说声对不起……”'
            ),
            "story/107/dialogue/02.03/0053": (
                '“胜平……我被外星人追杀，\n\u3000落到了他们手里，眼睁睁看着好多人死掉。”'
            ),
            "story/107/dialogue/02.03/0090": (
                '“胜平……我被外星人追杀，\n\u3000落到了他们手里，眼睁睁看着好多人死掉。”'
            ),
            "story/107/dialogue/01.26/0007": (
                '“就靠巨大的身躯撞过去，\n\u3000连同亚空间力场一起碾碎……！”'
            ),
            "story/107/dialogue/01.26/0002": (
                '“是亚空间力场……！人工太阳正\n\u3000利用过剩的能量扭曲着周围的时空！”'
            ),
            "story/107/dialogue/01.69/0002": (
                '“是亚空间力场……！人工太阳正\n\u3000利用过剩的能量扭曲着周围的时空！”'
            ),
            "story/107/dialogue/01.25/0000": (
                '“这样磨磨蹭蹭地打下去，\n　什么时候才是个头！”'
            ),
            "story/107/dialogue/01.84/0002": (
                '“迪拉尔是个堂堂正正战斗的男子汉！\n\u3000你和他比差得远呢！”'
            ),
            "story/107/dialogue/01.16/0026": "“看来小菲果然是个好孩子呢。”",
            "story/107/dialogue/01.17/0026": "“看来小菲果然是个好孩子呢。”",
            "story/107/dialogue/01.06/0021": (
                '“各位，请抓紧了！\n　我们的逃脱地点就在那里！”'
            ),
        }
        self.assertEqual(
            {entry_id: translations[entry_id] for entry_id in expected},
            expected,
        )

    def test_v030_041_stage_001_tieba_floor_320_decisions(self) -> None:
        stage = _load("corpus/zh/story-dialogue/stage-001.json")
        translations = {
            entry["id"]: entry["translation"] for entry in stage["entries"]
        }
        expected = {
            "story/001/dialogue/02.01/0012": (
                '“哼……看你那副害怕的样子……\n\u3000看来你很清楚我们是谁啊。”'
            ),
            "story/001/dialogue/02.01/0017": (
                "“果然，这帮家伙还是更适合玩‘洋娃娃’。”"
            ),
            "story/001/dialogue/02.01/0036": (
                '“我们重要的新人被人找茬，\n　我怎么能干看着。”'
            ),
            "story/001/dialogue/02.01/0124": (
                '“……那就别着急。\n\u3000人嘛，从自己力所能及的事做起就行了。”'
            ),
        }
        self.assertEqual(
            {entry_id: translations[entry_id] for entry_id in expected},
            expected,
        )

    def test_v030_043_site_feedback_priority_decisions(self) -> None:
        translations = {}
        for stage_index in (13, 14, 15, 16, 17, 108):
            stage = _load(
                f"corpus/zh/story-dialogue/stage-{stage_index:03d}.json"
            )
            translations.update(
                {entry["id"]: unscoped_text(entry["translation"]) for entry in stage["entries"]}
            )

        expected = {
            "story/013/dialogue/01.03/0007": (
                "“第二次了，你还敢用那个名字叫我！”"
            ),
            "story/013/dialogue/01.13/0009": (
                '“我要把你彻底解体！\n　连一颗螺丝都不留地拆开！！”'
            ),
            "story/014/dialogue/01.03/0001": (
                '“$n！\n\u3000别兴奋过头一下打到穹顶都市上嗷！”'
            ),
            "story/014/dialogue/02.02/0076": (
                '“总之，停下来很危险。\n\u3000哪怕只是勉强撑着往前挪，\n\u3000也得一边开一边修……”'
            ),
            "story/015/dialogue/01.19/0003": (
                '“$n，梅尔！\n　钢铁齿轮，现已抵达！”'
            ),
            "story/015/dialogue/02.02/0059": "“……跟我无关啊……”",
            "story/016/dialogue/01.16/0008": (
                '“我豁出去了……！拼了啊！！\n\u3000把所有妨碍我的家伙干掉，\n\u3000让他们承认我的力量！！”'
            ),
            "story/017/dialogue/01.05/0003": (
                '“真是的！\n　都被扭曲传送到这儿来了，\n　就别再把战火带过来啊，混蛋！”'
            ),
            "story/108/dialogue/02.01/0035": (
                '“大致情况我了解。\n\u3000但这件事，应该直接去问奎因斯坦博士本人。”'
            ),
            "story/108/dialogue/02.01/0100": (
                '“那时，S-1星人应该是在那场\n\u3000时空震动中被卷入，跨越了时间，\n\u3000才抵达这个多元世界的吧。”'
            ),
            "story/108/dialogue/02.01/0320": (
                '“我们伊诺森特应用那项技术，创造了生存\n\u3000在佐拉大地上的新人类，也就是平民。”'
            ),
            "story/108/dialogue/02.02/0072": (
                '“只是不断宣扬些逃避现实的无聊想法，\n\u3000浪费时间而已。\n\u3000……你其实早就明白了吧？”'
            ),
            "story/108/dialogue/02.02/0073": (
                '“大众根本就不在乎什么真相。\n\u3000大众不会因为真相而采取行动。他们需要的，\n\u3000是足够响亮的呼声和强烈的刺激！”'
            ),
        }
        self.assertEqual(
            {entry_id: translations[entry_id] for entry_id in expected},
            expected,
        )

    def test_v030_043_remaining_site_feedback_adjustments(self) -> None:
        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_translations = {
            entry["id"]: entry["translation"] for entry in battle["entries"]
        }
        battle_expected = {
            "battle:24510": (
                "“切换——盖塔波塞冬！！\\n　"
                "SWITCH　ON！！”"
            ),
            "battle:24481": "“毕竟是对上我的盖塔狮虎，没办法啊。”",
            "battle:22668": "“你对上了兜甲儿！”",
            "battle:22157": "“先拿你开始血祭！”",
            "battle:24663": '“你吃奶的劲也打不倒我哦？\\n\u3000呼呼呼呼…”',
            "battle:24648": '“区区比亚路星人的遗产，\\n\u3000我定要彻底粉碎！”',
            "battle:24642": '“杰利……你这毛头小子\\n\u3000休想超越老夫…！”',
            "battle:24640": '“说到底，你只是人类之敌。\\n\u3000呼呼呼呼呼…！”',
            "battle:24626": "“别碍老夫的事啊啊啊！”",
            "battle:24247": "“可恶！真是出大糗了！”",
            "battle:24110": "“看好，给你们开开眼！”",
            "battle:18104": '“阿芙罗蒂亚！\\n\u3000看那片蓝色大海，你难道毫无反应吗！？”',
            "battle:18092": "“闭上你那张臭嘴！”",
            "battle:18085": "“就算是你们，敢妨碍我们的话…！”",
            "battle:18064": "“上了，你们两个！”",
            "battle:02138": "“那厮由我！”",
            "battle:02128": "“这次必打倒你！”",
            "battle:00819": "“就现在！”",
            "battle:25088": "“还没完！见识我们全部力量吧！”",
            "battle:24527": "“把所有谜团都吐出来！！”",
            "battle:24423": "“让你见识什么叫实力差距！”",
            "battle:01703": "“太天真！”",
            "battle:18243": "“觉悟吧，布莱大帝！”",
            "battle:18242": "“希德拉元帅，休想逃！”",
            "battle:18241": "“我饶不了你，希德拉元帅！”",
            "battle:18203": "“瞄准首轮攻击制造的破绽……！”",
            "battle:24542": "“我定杀你！”",
            "battle:22662": "“剩口气我也要打倒你！”",
            "battle:07343": "“见识下我们的力量！”",
            "battle:21949": "“月到头，运也到头……了吗！？”",
            "battle:22015": "“哈哈哈！去死吧！”",
            "battle:22014": "“去死！”",
            "battle:22020": "“你的勇气不管用！”",
            "battle:22033": "“古连泰沙！见阎王去吧！”",
            "battle:22052": "“哈哈哈！拿你血祭！”",
            "battle:22067": "“天真，太天真！”",
            "battle:22101": "“该死，这是什么力量！”",
            "battle:05279": "“那家伙是我对手！”",
            "battle:23209": "“让你见识机械铁甲鬼的力量！”",
        }
        self.assertEqual(
            {
                entry_id: battle_translations[entry_id]
                for entry_id in battle_expected
            },
            battle_expected,
        )

        story_translations = {}
        for stage_index in (13, 16, 108):
            stage = _load(
                f"corpus/zh/story-dialogue/stage-{stage_index:03d}.json"
            )
            story_translations.update(
                {entry["id"]: entry["translation"] for entry in stage["entries"]}
            )
        story_expected = {
            "story/108/dialogue/02.01/0175": (
                '“……关于疑似阿瑟·兰克那人的所在地，\n\u3000已经有了线索。”'
            ),
            "story/016/dialogue/01.15/0004": "“你、你在胡说什么！”",
            "story/013/dialogue/01.02/0003": (
                '“啊〜啊〜……现在正在测试麦克风。\n\u3000今天是个晴天……\n\u3000水黾好红啊，啊伊乌诶哦……”'
            ),
            "story/108/dialogue/02.01/0058": (
                '“没错！锄强扶弱，勇气为伴，迎战巨恶！\n\u3000这才是男人的浪漫！”'
            ),
            "story/108/dialogue/01.09/0003": (
                '“是飞・心露啊。\n\u3000你一个逃兵，现在可没资格\n\u3000在我面前摆长官架子……！”'
            ),
            "story/108/dialogue/02.01/0059": (
                '“我爱超级机器人，就像爱纳豆和牛丼一样！\n\u3000我会连同飞队长和伙伴们一起，\n\u3000拼上性命去战斗！”'
            ),
        }
        self.assertEqual(
            {
                entry_id: story_translations[entry_id]
                for entry_id in story_expected
            },
            story_expected,
        )

    def test_v030_042_escape_wording_is_context_bound(self) -> None:
        story_expected = {
            "story/028/dialogue/01.14/0010": (
                '“但今天也不一定是友军。\n\u3000桂，回格罗玛！\n\u3000趁现在逃离吧！”'
            ),
            "story/031/dialogue/02.01/0078": (
                '“……被黑色夹住的棋子会翻过来变成黑色。\n\u3000迅速撤离，密涅瓦号……\n\u3000这是谁给的？”'
            ),
            "story/032/dialogue/01.12/0004": "“本舰将突破敌方防卫部队，\n　撤离奥布！”",
            "story/032/dialogue/01.18/0001": "“引擎最大出力！\n　趁现在撤离奥布！”",
            "story/032/dialogue/02.03/0051": (
                '“和平号也归航了。但是，\n\u3000撤离奥布的大天使号依然下落不明。”'
            ),
            "story/032/dialogue/02.03/0117": (
                '“彼此彼此。\n\u3000撤离奥布后的战斗表现，\n\u3000议长也很满意。”'
            ),
            "story/032/dialogue/02.03/0160": (
                '“彼此彼此。\n\u3000撤离奥布后的战斗表现，\n\u3000议长也很满意。”'
            ),
            "story/036/dialogue/01.37/0001": "“哼！命更重要！\n　快逃生！！”",
            "story/043/dialogue/01.33/0000": (
                '“可恶啊啊啊！\n\u3000结果到最后还是一直输！\n\u3000干不下去了！逃生！！”'
            ),
            "story/043/dialogue/01.34/0000": (
                '“我、我可是坚持到最后了！\n\u3000相信评分不会降低！\n\u3000逃生！！”'
            ),
            "story/043/dialogue/01.35/0000": (
                '“我、我要写调职申请，离开西伯利亚！\n　逃生！”'
            ),
            "story/048/dialogue/01.27/0010": "“逃吧，独眼鬼！\n　至少我们得逃出去！”",
            "story/055/dialogue/01.13/0004": (
                '“户高一佐，我们逃吧！\n\u3000不管用什么手段，\n\u3000我都要把他贬职！”'
            ),
            "story/055/dialogue/01.13/0012": "“我、我不知道！\n　随你便！我要逃了！”",
            "story/083/dialogue/01.20/0004": "“快逃生，老把头！\n　那台机体撑不住了！”",
            "story/107/dialogue/01.09/0001": "“就这样逃出去！”",
            "story/108/dialogue/01.17/0004": (
                '“撤离吧，吉布利尔！\n　继续战斗只会让情况更糟！”'
            ),
            "story/108/dialogue/01.17/0005": "“但、但是！\n　就算撤离，又能去哪里！？”",
            "story/108/dialogue/01.20/0000": "“本机已经到极限了！\n　逃生后从地面指挥！”",
            "story/108/dialogue/02.01/0005": (
                '“……我拒绝了逃生……\n\u3000应该就这样被击坠了才对……”'
            ),
            "story/108/dialogue/02.02/0024": "“我去追诺尔布！\n　吉隆，你先逃出去！！”",
            "story/112/dialogue/01.13/0000": "“唔哦哦哦哦！\n　古拉博士，快逃！”",
            "story/112/dialogue/01.13/0002": (
                '“博士还有完成时空控制装置的重任！\n\u3000这里交给我，您快逃！！”'
            ),
            "story/118/dialogue/01.38/0000": "“咕哦哦哦！弹射逃生！！”",
            "story/128/dialogue/01.39/0000": "“唔哦哦哦！\n　古拉博士，快逃！”",
            "story/128/dialogue/01.39/0005": (
                "“来吧，古拉博士！\n　这里交给我，您快逃！！”"
            ),
            "story/138/dialogue/01.91/0000": "“住手吧，雷！\n　快弹射逃生！”",
            "story/138/dialogue/01.168/0000": "“住手吧，雷！\n　快弹射逃生！”",
            "story/139/dialogue/02.01/0082": (
                '“我和阿斯兰都错了很多次……\n\u3000逃离奥布后的战斗，\n\u3000也绝不能说是正确的……”'
            ),
            "story/141/dialogue/01.05/0003": (
                '“全员，准备撤离！\n\u3000事已至此，就算用本舰撞上去，\n\u3000也要打倒她！”'
            ),
            "story/146/dialogue/01.05/0003": (
                '“全员，准备撤离！\n\u3000事已至此，就算用本舰撞上去，\n\u3000也要打倒她！”'
            ),
        }
        story_actual = {}
        for stage_number in {
            entry_id.split("/")[1] for entry_id in story_expected
        }:
            stage = _load(f"corpus/zh/story-dialogue/stage-{stage_number}.json")
            story_actual.update(
                {entry["id"]: entry["translation"] for entry in stage["entries"]}
            )
        self.assertEqual(len(story_expected), 31)
        self.assertEqual(
            {entry_id: story_actual[entry_id] for entry_id in story_expected},
            story_expected,
        )

        stage_004 = _load("corpus/zh/story-dialogue/stage-004.json")
        stage_004_translations = {
            entry["id"]: entry["translation"] for entry in stage_004["entries"]
        }
        self.assertEqual(
            stage_004_translations["story/004/dialogue/01.31/0001"],
            "“爱玛中尉……顺利撤离了吗……”",
        )

        battle_expected = {
            "battle:00113": "“可恶！快脱出！”",
            "battle:02429": "“到此为止了吗！逃生！！”",
            "battle:02505": "“可恶，不行吗！逃生！”",
            "battle:03190": "“快、快逃生！！”",
            "battle:03194": "“全员撤离！！”",
            "battle:03704": "“快、快逃生！”",
            "battle:04049": "“超出极限了吗！我要逃生！”",
            "battle:05241": "“可恶…逃生！！”",
            "battle:06192": '“呃啊啊啊啊啊！！\\n\u3000得逃生…得逃生才行！”',
            "battle:07179": "“超出极限！逃生！！”",
            "battle:07595": "“啊啊…！全员撤离！”",
            "battle:07598": "“全员，以防万一做好撤离准备！”",
            "battle:07771": "“啊啊！快、快逃生！”",
            "battle:08443": "“这下完了！逃生！”",
            "battle:08965": "“唔……逃生！”",
            "battle:09563": "“不行！快逃生！！”",
            "battle:09600": "“逃生！后面就拜托了！”",
            "battle:10564": "“不行！得逃生！”",
            "battle:10999": "“被干掉了吗…！得逃生！”",
            "battle:12039": '“呃啊啊！\\n\u3000不、不行了！我要逃生！”',
            "battle:13080": "“全员撤离！”",
            "battle:13109": "“逃、逃生！”",
            "battle:13114": "“只能逃生了！”",
            "battle:13762": '“呃…到此为止了吗！\\n\u3000星1号，逃生！”',
            "battle:14208": "“糟了，快逃生！”",
            "battle:15177": "“我、我要逃生了！”",
            "battle:16113": "“小的们，快逃生！”",
            "battle:16444": "“不、不行了〜！逃生！！”",
            "battle:16672": "“被打中了！？快逃生！！”",
            "battle:18408": '“准、准备逃生！\\n\u3000先确保我的安全！”',
            "battle:19690": '“收拾好行李，梅尔！\\n\u3000情况不妙就逃！”',
            "battle:19702": '“快逃，梅尔！\\n\u3000别忘了值钱的东西！！！”',
            "battle:20447": "“任务失败……！逃生！”",
            "battle:21390": "“多萝西，万一的时候你就先逃！”",
            "battle:21397": "“不必多说。逃生吧。”",
            "battle:21605": '“逃生！\\n\u3000不能在这里被打倒！”',
            "battle:21743": "“呃！逃生！！”",
            "battle:22355": "“多谢款待。…逃出来了吧？”",
            "battle:23573": "“战斗不能！大家快逃生！”",
            "battle:24244": "“可、可恶！逃生！”",
            "battle:24888": "“哇啊！？快、快逃生…！！”",
        }
        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_actual = {
            entry["id"]: entry["translation"] for entry in battle["entries"]
        }
        self.assertEqual(len(battle_expected), 41)
        self.assertEqual(
            {entry_id: battle_actual[entry_id] for entry_id in battle_expected},
            battle_expected,
        )
        self.assertEqual(
            battle_actual["battle:19220"],
            '“不能让他们送命！\\n\u3000下令撤退！”',
        )

    def test_pending_review_high_linkage_copyedits_stay_consistent(self) -> None:
        stage_109 = _load("corpus/zh/story-dialogue/stage-109.json")
        stage_110 = _load("corpus/zh/story-dialogue/stage-110.json")
        stage_111 = _load("corpus/zh/story-dialogue/stage-111.json")
        entries_109 = {
            entry["id"]: entry["translation"] for entry in stage_109["entries"]
        }
        entries_110 = {
            entry["id"]: entry["translation"] for entry in stage_110["entries"]
        }
        entries_111 = {
            entry["id"]: entry["translation"] for entry in stage_111["entries"]
        }

        self.assertNotIn("小生", "\n".join(entries_109.values()))
        self.assertEqual(
            {
                entry_id: entries_109[entry_id]
                for entry_id in (
                    "story/109/dialogue/01.42/0000",
                    "story/109/dialogue/01.50/0004",
                    "story/109/dialogue/01.80/0001",
                )
            },
            {
                "story/109/dialogue/01.42/0000": (
                    "“来吧，谁来做在下的对手！？”"
                ),
                "story/109/dialogue/01.50/0004": (
                    '“再会了，$c！\n\u3000下次可要好好领教在下的真本事！”'
                ),
                "story/109/dialogue/01.80/0001": (
                    '“真是可笑！\n　在下和倒X岂会被你这种小鬼击落！”'
                ),
            },
        )
        for entry_id in (
            "story/109/dialogue/01.41/0000",
            "story/109/dialogue/01.50/0003",
            "story/109/dialogue/01.57/0002",
        ):
            self.assertIn("Turn系机体", unscoped_text(entries_109[entry_id]).replace("\n　", ""))
            self.assertNotIn("倒转类型", entries_109[entry_id])

        message_ids = (
            "story/109/dialogue/02.03/0005",
            "story/109/dialogue/02.03/0006",
            "story/109/dialogue/02.03/0062",
            "story/109/dialogue/02.03/0067",
            "story/109/dialogue/02.03/0108",
            "story/109/dialogue/02.03/0133",
        )
        for entry_id in message_ids:
            self.assertIn("讯息", entries_109[entry_id])
        self.assertIn("情报", entries_109["story/109/dialogue/02.03/0133"])

        name_line = (
            '“终于到了使用蒂珐·阿迪尔\n　力量的时候了……”'
        )
        self.assertEqual(
            entries_110["story/110/dialogue/02.01/0089"],
            name_line,
        )
        self.assertEqual(
            entries_111["story/111/dialogue/02.01/0089"],
            name_line,
        )
        self.assertNotIn(
            "掰",
            entries_111["story/111/dialogue/02.01/0231"],
        )

    def test_zambot_weapon_terms_follow_approved_community_wording(self) -> None:
        glossary = _load("corpus/glossary/weapons-v1.json")
        terms = {entry["id"]: entry for entry in glossary["terms"]}
        expected_terms = {
            "weapon/0134": ("赞波特冲击镖", "赞波特爆破炮"),
            "weapon/0136": ("双尖叉攻击", "双铁尺组合攻击"),
            "weapon/0137": ("赞波特月环攻击", "月环攻击"),
            "weapon/0138": ("重型飞拳", "臂击"),
            "weapon/0139": ("赞波特突击枪", "赞波特重击"),
            "weapon/zambot-grap": ("赞波特钗", "赞波特双铁尺"),
        }
        for term_id, (translation, deprecated) in expected_terms.items():
            self.assertEqual(terms[term_id]["translation"], translation)
            self.assertIn(deprecated, terms[term_id]["deprecated_translations"])

        menu = _load("corpus/zh/menu/weapons.json")
        menu_entries = {
            entry["id"]: entry["translation"] for entry in menu["entries"]
        }
        self.assertEqual(
            {
                entry_id: menu_entries[entry_id]
                for entry_id in (
                    "menu/Compdata/02/0134",
                    "menu/Compdata/02/0136",
                    "menu/Compdata/02/0137",
                    "menu/Compdata/02/0138",
                    "menu/Compdata/02/0139",
                )
            },
            {
                "menu/Compdata/02/0134": "赞波特冲击镖",
                "menu/Compdata/02/0136": "双尖叉攻击",
                "menu/Compdata/02/0137": "赞波特月环攻击",
                "menu/Compdata/02/0138": "重型飞拳",
                "menu/Compdata/02/0139": "赞波特突击枪",
            },
        )

        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_entries = {
            entry["id"]: entry["translation"] for entry in battle["entries"]
        }
        expected_battle = {
            "battle:22828": "“赞波特冲击镖！！”",
            "battle:22844": "“赞波特突击枪！！”",
            "battle:22847": "“让你见识一下华丽的赞波特钗格斗技！”",
            "battle:22848": "“这里该用突击枪，嘿呀！！”",
            "battle:22856": '“赞波特\\n\u3000月环攻击——！！”',
            "battle:22857": '“用月环攻击一口气解决，\\n\u3000胜平！”',
            "battle:22859": "“月环攻击！！”",
            "battle:23007": "“吃我一记赞波特冲击镖！”",
            "battle:23014": "“赞波特突击枪——！！”",
            "battle:23060": "“赞波特钗！”",
        }
        self.assertEqual(
            {entry_id: battle_entries[entry_id] for entry_id in expected_battle},
            expected_battle,
        )

        active_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((PROJECT_ROOT / "corpus" / "zh").rglob("*.json"))
        )
        for deprecated in (
            "赞波特爆破炮",
            "双铁尺组合攻击",
            "赞波特重击",
            "赞波特双铁尺",
        ):
            self.assertNotIn(deprecated, active_text)

    def test_chapter_intertitles_keep_linear_index_storage(self) -> None:
        corpus = _load("corpus/zh/chapter-intertitles.json")
        self.assertEqual(
            corpus["render"]["storage_layout"],
            "linear_row_major_despite_psmt8_header",
        )
        self.assertEqual(
            corpus["visible_japanese_text_chunk_indices"],
            [21, 22],
        )
        for entry in corpus["entries"]:
            self.assertIn("source_linear_indexes_sha256", entry)
            self.assertIn("output_linear_indexes_sha256", entry)
            self.assertNotIn("source_logical_indexes_sha256", entry)
            self.assertNotIn("output_logical_indexes_sha256", entry)

    def test_short_formation_table_requires_its_owner_record(self) -> None:
        table = load_text_table(
            PROJECT_ROOT / "vendor/upstream-python/project/tbl_all.json"
        )
        source = "ファクトリー"
        text_offset = 64
        encoded = encode_text(source, table, terminate=True)
        data = bytearray(96)
        data[text_offset : text_offset + len(encoded)] = encoded

        self.assertEqual(
            _scan_packed8_groups(
                bytes(data),
                table,
                stage_index=23,
                source_texts=frozenset({source}),
            ),
            (),
        )

        # The 32-byte formation owner places its name pointer at byte 16.
        data[8:10] = b"\xFF\xFF"
        data[14:16] = b"\xFF\xFF"
        struct.pack_into("<I", data, 16, STAGE_BASE_ADDRESS + text_offset)
        struct.pack_into("<I", data, 20, 0xFF)
        groups = _scan_packed8_groups(
            bytes(data),
            table,
            stage_index=23,
            source_texts=frozenset({source}),
        )
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].layout, "pointer8-16")
        self.assertEqual(
            [(cell.offset, cell.source_text) for cell in groups[0].cells],
            [(text_offset, source)],
        )

        # Indexed squad-member records use a different tail, and owner-first
        # discovery must not require the missing source to be pre-registered.
        source = "ゲイナー救出隊"
        data = bytearray(96)
        encoded = encode_text(source, table, terminate=True)
        data[text_offset : text_offset + len(encoded)] = encoded
        data[8:10] = b"\xFF\xFF"
        data[14:16] = b"\xFF\xFF"
        struct.pack_into("<I", data, 16, STAGE_BASE_ADDRESS + text_offset)
        struct.pack_into("<I", data, 20, 0x00FF0201)
        struct.pack_into("<I", data, 24, 0xFFFFFFFF)
        groups = _scan_packed8_groups(
            bytes(data),
            table,
            stage_index=128,
            source_texts=None,
        )
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].layout, "pointer8-16")
        self.assertEqual(
            [(cell.offset, cell.source_text) for cell in groups[0].cells],
            [(text_offset, source)],
        )

    def test_formation_inventory_covers_all_owned_slots(self) -> None:
        corpus = _load("corpus/zh/menu/stage-default-formations.json")
        terms = corpus["translations_by_source_text"]
        self.assertEqual(len(terms), 330)
        self.assertEqual(terms["エゥーゴ１"], "奥古1")
        self.assertEqual(terms["アイアン・ギアー組"], "钢铁齿轮组")
        self.assertEqual(terms["アーサー親衛隊"], "阿瑟亲卫队")
        self.assertEqual(terms["ソレイユ（味方）"], "太阳号（我方）")
        self.assertEqual(terms["修理屋"], "修理工")
        self.assertEqual(terms["ガウリ隊"], "高富利队")
        self.assertEqual(terms["ゲイナー救出隊"], "盖纳救援队")
        self.assertEqual(terms["炎のＭＳ乗り"], "火焰MS驾驶员")
        self.assertEqual(terms["∞ジャスティスガンダム"], "无限正义高达")

        inventory = _load("config/stage-default-formation-inventory.json")
        self.assertEqual(
            inventory["expected"],
            {
                "entry_count": 11599,
                "group_count": 858,
                "inventory_sha256": (
                    "2a41413642c0eac9214d423794a1dab75cdc0718814775fc8c4c84a056019ae8"
                ),
                "stage_count": 179,
                "unique_source_count": 330,
            },
        )

        sources = inventory["sources"]
        positions = {
            (group["stage_index"], offset): (sources[source_index], group["layout"])
            for group in inventory["groups"]
            for offset, source_index in group["cells"]
        }
        expected = {
            (33, 0x29B9): ("ガリア部隊", "formation18+33+1"),
            (33, 0x29ED): ("ガリア部隊", "formation18+33+1"),
            (33, 0x2A21): ("ガリア部隊", "formation18+33+1"),
            (33, 0x2A55): ("ガリア部隊", "formation18+33+1"),
            (33, 0x2A89): ("ガリア部隊", "formation18+33+1"),
            (33, 0x2ABD): ("ガリア部隊", "formation18+33+1"),
            (74, 0x1B5D): ("レオパルド隊", "formation18+33+1"),
            (76, 0x801D): ("レオパルド隊", "formation18+33+1"),
            (16, 0x7641): ("炎のＭＳ乗り", "formation18+33+1"),
            (17, 0x3E61): ("炎のＭＳ乗り", "formation18+33+1"),
            (18, 0x8C1): ("炎のＭＳ乗り", "formation18+33+1"),
            (19, 0x4681): ("炎のＭＳ乗り", "formation18+33+1"),
            (19, 0x4811): ("炎のＭＳ乗り", "formation18+33+1"),
            (20, 0x84C1): ("炎のＭＳ乗り", "formation18+33+1"),
            (20, 0x8651): ("炎のＭＳ乗り", "formation18+33+1"),
            (21, 0x7411): ("炎のＭＳ乗り", "formation18+33+1"),
            (9, 0xCF78): ("エゥーゴ２", "packed8-16"),
            (9, 0xCFA0): ("エゥーゴ１", "packed8-16"),
            (10, 0x15AA8): ("エゥーゴ１", "packed8-16"),
            (10, 0x15AB8): ("エゥーゴ２", "packed8-16"),
            (23, 0x7E10): ("ファクトリー", "pointer8-16"),
            (28, 0x1C8B8): ("グローマ隊", "packed8-16"),
            (28, 0x1C9C8): ("エクソダス組", "packed8-16"),
            (29, 0x13B68): ("　ゴッドシグマ", "packed8-24"),
            (31, 0xC510): ("カラバ", "pointer8-8"),
            (62, 0xD780): ("キング・ビアル", "pointer8-16"),
            (62, 0xD790): ("ゴッドシグマ", "pointer8-16"),
            (64, 0xA700): ("グランナイツ", "pointer8-16"),
            (65, 0xD158): ("キング・ビアル", "pointer8-16"),
            (65, 0xD168): ("グランナイツ", "pointer8-16"),
            (107, 0x25F30): ("アイアン・ギアー組", "packed8-32"),
            (108, 0x1BE40): ("アイアン・ギアー組", "packed8-32"),
            (108, 0x1BE78): ("アーサー親衛隊", "packed8-16"),
            (124, 0x17F0): ("フリーデン隊", "pointer8-16"),
            (137, 0x6F00): ("ソレイユ（味方）", "packed8-24"),
            (140, 0x1F2D8): ("ネゴシエイター", "pointer8-16"),
            (145, 0x18C40): ("ソレイユ（味方）", "packed8-32"),
            (159, 0xD10): ("ザンボット３", "pointer8-16"),
            (162, 0xA90): ("バルディオス", "pointer8-16"),
            (166, 0x1010): ("ニルヴァーシュ", "pointer8-16"),
            (169, 0x1D78): ("アクエリオン", "pointer8-16"),
            (170, 0x1CF8): ("アクエリオン", "pointer8-16"),
            (113, 0x1BAA8): ("ゲイナー救出隊", "packed8-16"),
            (116, 0x7020): ("ゲイナー救出隊", "packed8-16"),
            (128, 0x1E7C8): ("ゲイナー救出隊", "packed8-16"),
            (129, 0x8F60): ("ゲイナー救出隊", "packed8-16"),
            (15, 0xF7E0): ("サテライトキャノン", "packed8-24"),
            (91, 0x11B68): ("サテリコン", "packed8-24"),
            (109, 0x22450): ("∞ジャスティスガンダム", "packed8-24"),
            (203, 0x1F90): ("小隊１", "packed8-8"),
            (203, 0x1FD0): ("小隊９", "packed8-8"),
        }
        self.assertEqual(
            {position: positions.get(position) for position in expected},
            expected,
        )
        # This is runtime-keyword row 19, not a formation owner.
        self.assertNotIn((95, 0x106C8), positions)

    def test_confirmed_community_terms_are_consistent_across_active_surfaces(self) -> None:
        weapon_glossary = _load("corpus/glossary/weapons-v1.json")
        weapon_terms = {
            entry["id"]: entry["translation"]
            for entry in weapon_glossary["terms"]
        }
        self.assertEqual(weapon_terms["weapon/0233"], "长程步枪")
        self.assertEqual(weapon_terms["weapon/0239"], "米加火箭发射器")
        self.assertEqual(weapon_terms["weapon/0268"], "米加光束加农")

        speaker_glossary = _load("corpus/glossary/story-speakers-v1.json")
        speaker_terms = {
            entry["id"]: entry["translation"]
            for entry in speaker_glossary["terms"]
        }
        self.assertEqual(speaker_terms["people/speaker-89c5bc3f5768"], "玛雅")

        global_glossary = _load("corpus/glossary/global-variants-v1.json")
        global_terms = {
            entry["id"]: entry["translation"]
            for entry in global_glossary["terms"]
        }
        self.assertEqual(global_terms["people/mouar-pharaoh-full"], "玛雅·法拉奥")

        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_entries = {
            entry["id"]: entry["translation"] for entry in battle["entries"]
        }
        self.assertEqual(
            battle_entries["battle:19822"],
            '“可惜。\\n\u3000我这可是有防护罩的哦♪”',
        )
        self.assertEqual(
            battle_entries["battle:19823"],
            '“可惜。\\n\u3000我这可是有防护罩的♪”',
        )
        for entry_id in ("battle:16097", "battle:16120", "battle:16129"):
            self.assertIn("陆地战舰", battle_entries[entry_id])

        entries_110 = {
            entry["id"]: entry["translation"]
            for entry in _load("corpus/zh/story-dialogue/stage-110.json")["entries"]
        }
        entries_111 = {
            entry["id"]: entry["translation"]
            for entry in _load("corpus/zh/story-dialogue/stage-111.json")["entries"]
        }
        self.assertIn("贤人会议", entries_110["story/110/dialogue/02.02/0474"])
        self.assertIn("贤人会议", entries_111["story/111/dialogue/02.02/0285"])
        self.assertIn("贤人会议", entries_111["story/111/dialogue/02.02/0387"])

    def test_latest_community_polish_keeps_source_meaning_and_natural_chinese(self) -> None:
        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_entries = {
            entry["id"]: unscoped_text(entry["translation"]) for entry in battle["entries"]
        }
        expected_battle = {
            "battle:01955": "“这招能行吗！？”",
            "battle:03041": "“看来是想拖住我！”",
            "battle:04393": "“莎、莎拉！我也……我也……！”",
            "battle:04421": "“军队就是这样，从不尊重人的意志……！”",
            "battle:04601": "“这就让我来结束一切！”",
            "battle:04638": "“这招能行吗？”",
            "battle:04619": '“如果Z高达是将灵魂之力化为现实的\\n\u3000机器……！”',
            "battle:04745": '“蕾柯亚小姐！\\n\u3000你这样未免太任性了吧！？”',
            "battle:05962": '“提坦斯到底什么时候才会明白，\\n\u3000地球和殖民卫星并非连成一体！”',
            "battle:15431": '“啊啊啊！！\\n\u3000我讨厌大家……讨厌所有人！！”',
            "battle:15452": "“不肯坠落的话！”",
            "battle:15702": "“敌军进入射程！”",
            "battle:16012": "“我要打倒你，借此出人头地！”",
            "battle:16522": "“确认情况，继续前进！”",
            "battle:18653": "“瞄准这家伙的弱点了吗……！”",
            "battle:19868": '“既然这样\\n\u3000说什么也要跟到底！”',
            "battle:22367": "“切，我早说过会这样！”",
            "battle:22440": '“都说大块头脑子不灵……\\n\u3000你倒还挺能干嘛”',
        }
        self.assertEqual(
            {entry_id: battle_entries[entry_id] for entry_id in expected_battle},
            expected_battle,
        )

        expected_story = {
            "story/027/dialogue/01.20/0002": "“我可是听说你破坏狂的大名才雇你的！”",
            "story/027/dialogue/01.21/0011": "“你还真冷淡啊……”",
            "story/055/dialogue/01.22/0007": "“你为什么要这样！？”",
            "story/111/dialogue/01.37/0005": (
                '“决定了，阿萨基姆！\n\u3000你那扭曲的性子，就由我这个修理工来修好！”'
            ),
            "story/119/dialogue/01.44/0029": (
                '“你们就和那颗星球的黑暗未来\n　共存亡吧！！”'
            ),
            "story/122/dialogue/01.10/0032": (
                '“你们就和那颗星球的黑暗未来\n　共存亡吧！！”'
            ),
            "story/122/dialogue/01.22/0004": (
                '“看看$c遭到肃清的下场，\n\u3000你就应该明白这一点！”'
            ),
            "story/115/dialogue/02.01/0067": (
                '“决一雌雄的时候到了……我们、LOGOS\n\u3000和新联邦……胜利者将肩负人类的明天。”'
            ),
            "story/125/dialogue/02.01/0067": (
                '“决一雌雄的时候到了……我们、LOGOS\n\u3000和新联邦……胜利者将肩负人类的明天。”'
            ),
            "story/125/dialogue/01.03/0002": "“大家都赶来帮忙了啊！”",
            "story/125/dialogue/02.02/0048": (
                '“啊……也许我们已经被哈曼·卡恩\n\u3000释放出的压迫感震慑住了。”'
            ),
            "story/125/dialogue/02.02/0073": (
                '“现在的我是克瓦特罗·巴吉纳。\n\u3000不多不少，仅此而已。”'
            ),
        }
        story_entries: dict[str, str] = {}
        for stage in (27, 55, 111, 115, 119, 122, 125):
            payload = _load(f"corpus/zh/story-dialogue/stage-{stage:03d}.json")
            story_entries.update(
                {entry["id"]: unscoped_text(entry["translation"]) for entry in payload["entries"]}
            )
        self.assertEqual(
            {entry_id: story_entries[entry_id] for entry_id in expected_story},
            expected_story,
        )

    def test_gowri_name_is_consistent_across_current_corpus(self) -> None:
        glossary = _load("corpus/glossary/story-speakers-v1.json")
        entry = next(
            item
            for item in glossary["terms"]
            if item["id"] == "people/speaker-980ee4d20d74"
        )
        self.assertEqual(entry["translation"], "高富利")
        self.assertIn("高富力", entry["deprecated_translations"])

        stale_paths = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in (PROJECT_ROOT / "corpus" / "zh").rglob("*.json")
            if "高富力" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(stale_paths, [])

    def test_lalah_sune_uses_canonical_chinese_name(self) -> None:
        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_entries = {entry["id"]: entry for entry in battle["entries"]}
        self.assertEqual(
            battle_entries["battle:05982"]["translation"],
            '“这种感觉，阿姆罗·雷…\\n\u3000不，是拉拉·辛吗…！？”',
        )

        library = _load("corpus/zh/library/v0.2-reviewed.json")
        library_entries = {entry["id"]: entry for entry in library["entries"]}
        self.assertIn(
            "拉拉·辛",
            library_entries["library-text/a9ff296884773c4f"]["translation"],
        )

        stale_paths = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in (PROJECT_ROOT / "corpus" / "zh").rglob("*.json")
            if "拉拉·孙" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(stale_paths, [])

    def test_naikick_base_name_is_consistent_across_active_surfaces(self) -> None:
        glossary = _load("corpus/glossary/global-variants-v1.json")
        terms = {entry["id"]: entry for entry in glossary["terms"]}
        expected_terms = {
            "unit/naikick": ("奈基克", "耐基古"),
            "unit/naikick-athena": (
                "奈基克-雅典娜机",
                "耐基古-雅典娜机",
            ),
            "unit/naikick-olson": (
                "奈基克-奥尔森机",
                "耐基古-奥尔森机",
            ),
        }
        for term_id, (translation, deprecated) in expected_terms.items():
            self.assertEqual(terms[term_id]["translation"], translation)
            self.assertIn(deprecated, terms[term_id]["deprecated_translations"])

        display_names = _load("corpus/zh/display-names/units-full.json")
        unit_names: dict[int, str] = {}
        for segment in display_names["segments"]:
            start, end = segment["range"]
            self.assertEqual(len(segment["translations"]), end - start + 1)
            unit_names.update(
                {
                    start + offset: translation
                    for offset, translation in enumerate(segment["translations"])
                }
            )
        self.assertEqual(
            {index: unit_names[index] for index in (81, 82, 83)},
            {
                81: "奈基克-雅典娜机",
                82: "奈基克-奥尔森机",
                83: "奈基克",
            },
        )

        library = _load("corpus/zh/library/v0.2-reviewed.json")
        library_entries = {
            entry["id"]: entry["translation"] for entry in library["entries"]
        }
        self.assertEqual(
            library_entries["library-text/0004617f45ab7a01"],
            "奈基克-雅典娜机",
        )
        self.assertEqual(
            library_entries["library-text/7cd99f5c267d3b9f"],
            "奈基克-奥尔森机",
        )
        for entry_id in (
            "library-text/af9ca9b96d3e4807",
            "library-text/fc24ab37025308d4",
            "library-text/fd87ffb798fdecba",
        ):
            self.assertIn("奈基克", library_entries[entry_id])

        active_paths = sorted((PROJECT_ROOT / "corpus" / "zh").rglob("*.json"))
        active_paths.append(PROJECT_ROOT / "guide" / "srwz-z-flow-guide.html")
        stale_paths = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in active_paths
            if "耐基古" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(stale_paths, [])

    def test_singularity_uses_confirmed_source_bound_translation(self) -> None:
        stage_glossary = _load("corpus/glossary/stage-titles-v1.json")
        stage_terms = {entry["id"]: entry for entry in stage_glossary["terms"]}
        stage_term = stage_terms["technology/singularity"]
        self.assertEqual(stage_term["translation"], "特异点")
        self.assertIn("奇点", stage_term["deprecated_translations"])
        self.assertIn("battle", stage_term["domains"])

        glossary = _load("corpus/glossary/terms-v1.json")
        terms = {entry["id"]: entry for entry in glossary["terms"]}
        singularity = terms["technology/singularity"]
        self.assertEqual(singularity["translation"], "特异点")
        self.assertIn("奇点", singularity["deprecated_translations"])
        self.assertIn("battle", singularity["domains"])

        great_singularity = terms["technology/great-singularity"]
        self.assertEqual(great_singularity["translation"], "大特异点")
        self.assertIn("大奇点", great_singularity["deprecated_translations"])

        active_paths = sorted((PROJECT_ROOT / "corpus" / "zh").rglob("*.json"))
        active_paths.extend(
            (
                PROJECT_ROOT / "config" / "library" / "v0.2-editorial-overrides.json",
                PROJECT_ROOT / "guide" / "srwz-z-flow-guide.html",
                PROJECT_ROOT / "docs" / "STAGE_ROUTE_MAP.md",
            )
        )
        stale_paths = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in active_paths
            if "奇点" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(stale_paths, [])

    def test_big_web_uses_confirmed_shape_based_translation(self) -> None:
        weapon_glossary = _load("corpus/glossary/weapons-v1.json")
        weapon_terms = {entry["id"]: entry for entry in weapon_glossary["terms"]}
        big_web = weapon_terms["weapon/daitarn-big-web"]
        self.assertEqual(
            big_web["source_terms"],
            ["ビッグ・ウェッブ", "ビッグウェッブ"],
        )
        self.assertEqual(big_web["translation"], "巨型十字飞刃")
        self.assertTrue(
            {"大网", "巨型刃网", "巨面刃网"}.issubset(
                big_web["deprecated_translations"]
            )
        )
        self.assertIn("battle", big_web["domains"])
        self.assertIn("普通 Web", big_web["notes"])
        self.assertIn("Big Web", big_web["notes"])
        self.assertIn("Guard Web", big_web["notes"])

        battle = _load("corpus/zh/battle/srvc-lines.json")
        battle_entries = {
            entry["id"]: entry["translation"] for entry in battle["entries"]
        }
        self.assertEqual(battle_entries["battle:24981"], "“巨型十字飞刃！！”")

    def test_red_comet_uses_confirmed_translation(self) -> None:
        glossary = _load("corpus/glossary/story-dialogue-stage-001-v1.json")
        terms = {entry["id"]: entry for entry in glossary["terms"]}
        red_comet = terms["people/red-comet"]
        self.assertEqual(red_comet["source_terms"], ["赤い彗星"])
        self.assertEqual(red_comet["translation"], "赤色彗星")
        self.assertIn("红色彗星", red_comet["deprecated_translations"])
        self.assertTrue(
            {"battle", "library", "story"}.issubset(red_comet["domains"])
        )

        active_paths = sorted((PROJECT_ROOT / "corpus" / "zh").rglob("*.json"))
        stale_paths = [
            path.relative_to(PROJECT_ROOT).as_posix()
            for path in active_paths
            if "红色彗星" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(stale_paths, [])

    def test_latest_person_names_propagate_through_active_text(self) -> None:
        corpus_paths = sorted((PROJECT_ROOT / "corpus" / "zh").rglob("*.json"))
        stale_unambiguous = (
            "贝洛",
            "辛西娅",
            "亚蒂特",
            "高利",
            "继美",
            "塔荷",
            "菲伊",
            "菲·辛路",
            "菲・辛路",
            "菲·辛露",
            "菲・辛露",
            "菲·新路",
        )
        stale_paths = {
            stale: [
                path.relative_to(PROJECT_ROOT).as_posix()
                for path in corpus_paths
                if stale in path.read_text(encoding="utf-8")
            ]
            for stale in stale_unambiguous
        }
        self.assertEqual(stale_paths, {stale: [] for stale in stale_unambiguous})

        entries: dict[str, dict] = {}
        for path in corpus_paths:
            document = json.loads(path.read_text(encoding="utf-8"))

            def collect(node: object) -> None:
                if isinstance(node, dict):
                    entry_id = node.get("id")
                    if isinstance(entry_id, str):
                        entries[entry_id] = node
                    for value in node.values():
                        collect(value)
                elif isinstance(node, list):
                    for value in node:
                        collect(value)

            collect(document)

        missing = sorted(set(FEI_PERSON_SOURCE_IDS) - set(entries))
        stale_fei = sorted(
            entry_id
            for entry_id in FEI_PERSON_SOURCE_IDS
            if "菲" in str(entries.get(entry_id, {}).get("translation", ""))
            or "飞" not in str(entries.get(entry_id, {}).get("translation", ""))
        )
        self.assertEqual(missing, [])
        self.assertEqual(stale_fei, [])

    def test_repairer_labels_use_natural_chinese_person_term(self) -> None:
        paths = sorted((PROJECT_ROOT / "corpus/zh/story-dialogue").glob("*.json"))
        paths.append(PROJECT_ROOT / "corpus/zh/battle/srvc-lines.json")
        allowed_compounds = ("流浪的修理屋", "流浪修理屋")
        allowed_bare = {
            "story/026/dialogue/02.01/0134": (
                '“啊，是的。\n　这位是修理屋的$n。”'
            ),
        }
        unexpected: list[str] = []
        preserved: set[str] = set()
        preserved_bare: set[str] = set()
        # This direct appeal to the protagonist's repair skills was reviewed
        # as an occupation, rather than one of the retained titles below.
        stage_014 = _load("corpus/zh/story-dialogue/stage-014.json")
        self.assertEqual(
            next(
                entry["translation"] for entry in stage_014["entries"]
                if entry["id"] == "story/014/dialogue/02.02/0073"
            ),
            '“$n！\n\u3000你不是流浪修理工嘛！\n\u3000不能想想办法吗！”',
        )

        for path in paths:
            document = json.loads(path.read_text(encoding="utf-8"))
            for entry in document["entries"]:
                translation = entry.get("translation", "").replace("\n　", "")
                if "修理屋" not in translation:
                    continue
                remainder = translation
                for compound in allowed_compounds:
                    if compound in translation:
                        preserved.add(entry["id"])
                    remainder = remainder.replace(compound, "")
                if "修理屋" in remainder:
                    if allowed_bare.get(entry["id"], "").replace("\n　", "") == translation:
                        preserved_bare.add(entry["id"])
                    else:
                        unexpected.append(entry["id"])

        self.assertEqual(unexpected, [])
        self.assertEqual(preserved_bare, set(allowed_bare))
        self.assertEqual(
            preserved,
            {
                "story/083/dialogue/01.17/0002",
                "story/111/dialogue/02.01/0273",
                "story/149/dialogue/01.35/0026",
            },
        )

    def test_finalized_stage_150_repairer_departure(self) -> None:
        entries = {e["id"]: e["translation"] for e in _load("corpus/zh/story-dialogue/stage-150.json")["entries"]}
        for suffix in ("0363", "0749", "1142"):
            self.assertEqual(entries[f"story/150/dialogue/02.01/{suffix}"], "“是啊。\n　流浪修理工，又要上路了。”")

    def test_bazaar_status_labels_preserve_original_funds_texture(self) -> None:
        config = _load("config/assets/ui-bazaar-atlas-zh.json")
        corpus = _load("corpus/zh/ui-atlas/bazaar-v2.json")
        decisions = {entry["id"]: entry for entry in corpus["entries"]}
        labels = {
            entry["entry_id"]: entry
            for entry in config["additional_localized_labels"]
        }
        self.assertNotIn("ui-atlas/kvm5/funds", decisions)
        self.assertNotIn("ui-atlas/kvm5/funds", labels)
        self.assertEqual(
            (
                decisions["ui-atlas/kvm5/sr-points"]["source_text"],
                decisions["ui-atlas/kvm5/sr-points"]["translation"],
                labels["ui-atlas/kvm5/sr-points"]["mask"],
            ),
            ("ポイント", "点数", {
                "x": 174,
                "y": 42,
                "width": 53,
                "height": 21,
                "replacement_rgba": "00000000",
                "preserve_rgba": ["00000000"],
            }),
        )
        snapshot = _load(
            "config/assets/ui-bazaar-atlas-render-snapshot.json"
        )
        frozen = {
            entry["entry_id"]: entry for entry in snapshot["labels"]
        }
        self.assertNotIn("ui-atlas/kvm5/funds", frozen)
        points_template = frozen["ui-atlas/kvm5/sr-points"][
            "template_provenance"
        ]
        self.assertEqual(
            points_template["glyphs"],
            [
                {"character": "点", "glyph_index": 3487},
                {"character": "数", "glyph_index": 2964},
            ],
        )
        self.assertEqual(
            points_template["placement"],
            {
                "mask_width": 53,
                "mask_height": 21,
                "cell_width": 20,
                "cell_height": 20,
                "left_offsets": [6, 27],
                "top_offset": 0,
            },
        )
        self.assertEqual(
            sum(
                count
                for index, count in points_template[
                    "logical_index_counts"
                ].items()
                if 8 <= int(index) <= 15
            ),
            243,
        )
        self.assertTrue(points_template["source_palette_histogram_exact"])

    def test_every_component_member_has_one_build_group(self) -> None:
        members = [
            member
            for group in COMPONENT_BUILD_GROUPS
            for member in group["members"]
        ]
        self.assertEqual(len(members), len(set(members)))
        self.assertEqual(set(members), set(ALL_COMPONENT_MEMBERS))
        self.assertEqual(
            [group["id"] for group in COMPONENT_BUILD_GROUPS],
            [
                "core_runtime_members",
                "localized_data_members",
                "rendered_archive_members",
            ],
        )

    def test_release_menu_selection_is_source_bound_and_unique(self) -> None:
        corpus = _load("corpus/zh/menu/release-v0.3.json")
        entries = corpus["entries"]
        expected = corpus["expected"]
        self.assertEqual(corpus["release_id"], "v0.3.0")
        self.assertEqual(
            corpus["selection_authority"],
            "manual_v0.3.0_release_selection",
        )
        self.assertFalse(corpus["release_evidence"]["build_dependency"])
        self.assertEqual(len(entries), expected["entry_count"])
        self.assertEqual(len({entry["id"] for entry in entries}), len(entries))
        entry_by_id = {entry["id"]: entry for entry in entries}
        self.assertEqual(
            entry_by_id["menu/SLPS/00/0343"]["translation"],
            "%s%s",
        )
        self.assertEqual(
            entry_by_id["menu/SLPS/00/0343"]["target_count"],
            2,
        )
        self.assertTrue(
            all(
                len(entry["source_text_sha256"]) == 64
                and entry["target_count"] > 0
                for entry in entries
            )
        )
        member_counts = {
            member: sum(entry["member"] == member for entry in entries)
            for member in ("SLPS", "Compdata")
        }
        self.assertEqual(member_counts, expected["member_entry_counts"])
        raw_ascii_entries = [
            entry for entry in entries if "raw_ascii_characters" in entry
        ]
        self.assertEqual(
            len(raw_ascii_entries),
            expected["raw_ascii_compatible_entry_count"],
        )
        self.assertEqual(raw_ascii_entries[0]["raw_ascii_characters"], "Yo")

    def test_release_menu_codebook_is_one_to_one(self) -> None:
        codebook = _load("config/encoding/release-menu-codebook.json")
        assignments = codebook["assignments"]
        self.assertEqual(codebook["codebook_id"], "srwz-release-menu-v0.3")
        self.assertEqual(len(assignments), codebook["assignment_count"])
        self.assertEqual(
            len({item["character"] for item in assignments}),
            len(assignments),
        )
        self.assertEqual(
            len({item["code"] for item in assignments}),
            len(assignments),
        )
        self.assertEqual(
            len({item["glyph_index"] for item in assignments}),
            len(assignments),
        )
        self.assertEqual(_mapping_sha256(assignments), codebook["mapping_sha256"])

    def test_title_menu_contract_and_eight_slots_are_deterministic(self) -> None:
        contract = _load("config/assets/title-menu-zh.json")
        self.assertEqual(contract["status"], "reviewed_locked")
        self.assertEqual(
            [label["translation"] for label in contract["labels"]],
            ["开始", "读取", "继续", "资料库"],
        )
        masks = []
        for frozen in contract["masks"]:
            mask = zlib.decompress(base64.b64decode(frozen["zlib_base64"]))
            self.assertEqual(len(mask), frozen["size"])
            self.assertEqual(hashlib.sha256(mask).hexdigest(), frozen["sha256"])
            masks.append(mask)

        original = bytes(TITLE_TEXTURE_WIDTH * TITLE_TEXTURE_HEIGHT)
        output, slots = apply_title_menu_masks(original, masks)
        self.assertEqual(len(output), len(original))
        self.assertEqual(len(slots), 8)
        self.assertEqual(
            [slot["y"] for slot in slots],
            [index * TITLE_LABEL_HEIGHT for index in range(8)],
        )
        for slot in slots:
            ramp_base = (
                SELECTED_RAMP_BASE
                if slot["state"] == "selected"
                else UNSELECTED_RAMP_BASE
            )
            start = slot["y"] * TITLE_TEXTURE_WIDTH
            rows = b"".join(
                output[
                    start
                    + row * TITLE_TEXTURE_WIDTH : start
                    + row * TITLE_TEXTURE_WIDTH
                    + TITLE_LABEL_WIDTH
                ]
                for row in range(TITLE_LABEL_HEIGHT)
            )
            self.assertTrue(
                all(ramp_base <= value < ramp_base + RAMP_LEVEL_COUNT for value in rows)
            )


if __name__ == "__main__":
    unittest.main()
