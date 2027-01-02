import hashlib
import json
import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GUIDE = PROJECT_ROOT / "guide/srwz-z-flow-guide.html"
MANIFEST = PROJECT_ROOT / "guide/stage-guide-manifest.json"
HIDDEN = PROJECT_ROOT / "guide/data/hidden-elements.json"
PROGRESSION = PROJECT_ROOT / "guide/data/progression.json"
REFERENCE = PROJECT_ROOT / "guide/data/reference.json"


class StageGuideTests(unittest.TestCase):
    def test_secret_route_tags(self):
        import build as guide_builder

        routes = guide_builder._SECRET_ROUTES
        entries = json.loads(HIDDEN.read_text(encoding="utf-8"))["entries"]
        self.assertEqual(set(routes), {entry["id"] for entry in entries})
        self.assertEqual(routes["item-haro"], ("兰德限定", "加利亚", "搜寻兰顿", "ZEUTH／ZAFT"))
        self.assertEqual(routes["weapon-mega-bazooka"], ("太平洋提前",))
        self.assertEqual(routes["character-haman"], ("ZEUTH 限定",))
        for suffix in ("", "-tw", "-hk"):
            page = GUIDE.with_name(f"srwz-z-flow-guide{suffix}.html").read_text(encoding="utf-8")
            for key, labels in routes.items():
                header = page.split(f'id="secret-{key}"', 1)[1].split("</header>", 1)[0]
                self.assertTrue(labels)
                self.assertEqual(header.count('class="secret-route"'), len(labels), key)

    def test_route_analysis_and_point_ledgers(self):
        for suffix in ("", "-tw", "-hk"):
            page = GUIDE.with_name(f"srwz-z-flow-guide{suffix}.html").read_text(encoding="utf-8")
            overview = page.split('id="route-analysis">', 1)[1].split("</section>", 1)[0]
            self.assertNotIn("{", overview)
            for target in re.findall(r'href="#([^"]+)"', overview):
                self.assertEqual(page.count(f'id="{target}"'), 1)
            for key, stages in (
                ("aki", [[7, 8, 15, 18, 28, 33, 40, 42], [15, 18, 40, 42]]),
                ("zeuth", [[2, 8, 16, 29, 30, 35, 36, 38, 43, 47], [16, 29, 30, 36, 38, 43, 47]]),
                ("ending", [[41, 42, 43, 44, 45, 46, 47, 47], [48, 49, 50, 51, 52, 55, 57],
                            [48, 49, 50, 51, 53, 55, 56, 57], [58, 59]]),
            ):
                card = page.split(f'id="secret-system-{key}-points"', 1)[1].split("</article>", 1)[0]
                groups = re.findall(r"<section>(.*?)</section>", card, re.S)
                self.assertEqual([[int(n) for n in re.findall(r'#flow-stage-([0-9]+)', group)]
                                  for group in groups], stages)

                totals = [[int(n) for n in re.findall(r'class="point-total">[^<]*?(\d+)</strong>', group)]
                          for group in groups]
                if key == "aki":
                    self.assertEqual(totals, [[1, 6, 8, 9, 10, 13, 14], [2, 3, 5]])
                    self.assertEqual(re.findall(r'<span>[^<]*? (\d+)</span>', card),
                                     ["14", "13", "11", "10", "5", "4"])
                elif key == "zeuth":
                    self.assertEqual(totals, [[1, 2, 3, 5, 7, 8, 9, 11, 12], [1, 3, 4, 7, 8, 9]])
                else:
                    self.assertEqual(totals, [[2, 3, 4, 7, 9, 10, 11, 11],
                                              [12, 13, 14, 15, 17, 20, 21],
                                              [11, 12, 13, 14, 15, 18, 20, 21], []])
                    self.assertIn("雙翅" if suffix else "双翅", groups[0])
                    self.assertIn("兩翅" if suffix else "两翅", groups[1])

    def test_aki_counter_on_original_disc(self):
        import build as guide_builder
        import struct

        stages = {i: data for i, _, data, *_ in guide_builder._decoded_stages()[1]}
        sites = {}
        for i, data in stages.items():
            for offset in range(0, len(data) - 15, 16):
                op, amount, arg, dest = struct.unpack_from("<4I", data, offset)
                if dest == 0x9022 and op in (0x1390, 0x1391):
                    self.assertEqual((op, amount >> 16, arg), (0x1390, 0x9000, 0))
                    sites[i, offset] = amount & 0xffff
        self.assertEqual(sites, {
            (9, 0x7010): 1, (10, 0xa3d0): 5, (28, 0xea20): 1, (37, 0xa4f0): 1,
            (53, 0xb280): 1, (62, 0x6cf0): 3, (72, 0xa090): 1, (101, 0xbee0): 2,
        })
        # Stage 15 has an independent one-time battle award in native code.
        self.assertEqual(struct.unpack_from("<3I", stages[28], 0x98c),
                         (0x2404008a, 0x2405009e, 0x0c06e5c4))
        self.assertEqual(struct.unpack_from("<3I", stages[28], 0x9e4),
                         (0xa022880e, 0x24040016, 0x0c052d04))
        self.assertEqual(struct.unpack_from("<4I", stages[28], 0xea00),
                         (0x138a, 0x9204009e, 0x800, 0x90000000))
        # Stage 41 checks 7 points or the Rand-specific SR and points thresholds.
        for offset, word in ((0x8b0, 0x28420007), (0x8c4, 0x9022856e),
                             (0x8e0, 0x28420020), (0x8fc, 0x28420004)):
            self.assertEqual(struct.unpack_from("<I", stages[103], offset)[0], word)
        self.assertEqual(struct.unpack_from("<4I", stages[104], 0xee90),
                         (0x138a, 0x90020260, 0x800, 0x90000001))

    def test_ending_counter_on_original_disc(self):
        import build as guide_builder
        import struct

        stages = {i: data for i, _, data, *_ in guide_builder._decoded_stages()[1]}
        # Each script site, before resolving IF/ELSE and alternative event handlers.
        sites = {}
        for i, data in stages.items():
            for offset in range(0, len(data) - 15, 16):
                op, amount, arg, dest = struct.unpack_from("<4I", data, offset)
                if dest == 0x9027 and op in (0x1390, 0x1391):
                    self.assertEqual((amount >> 16, arg), (0x9000, 0))
                    sites.setdefault(i, []).append((amount & 0xffff) * (1 if op == 0x1390 else -1))
        self.assertEqual(sites, {
            103: [1, 1, -1], 105: [-1, 1], 107: [1, 1, 1], 108: [1, 1, 1],
            109: [1], 110: [1], 111: [1], 112: [1], 113: [1], 117: [-1, 1, -1],
            118: [1], 119: [1, 1], 122: [-1], 126: [1], 127: [1], 128: [1, -1],
            131: [1], 133: [1, 1, 1], 136: [1, 1], 138: [1, -1, 1],
            139: [1, 1], 140: [-15, -15],
        })
        # Aki's point is native code in the transition to 42. Global flag
        # 0x260 is set, then the ending byte at 0x558813 is incremented.
        self.assertEqual(struct.unpack_from("<8I", stages[103], 0x918),
                         (0x24040260, 0x0c052cac, 0, 0x3c010056, 0x80228813,
                          0x24420001, 0x3c010056, 0xa0228813))
        # Apollo vs Futaba, not Moroha. Both brothers must be at zero HP.
        self.assertEqual(struct.unpack_from("<2I", stages[107], 0xc98), (0x2404025a, 0x24050279))
        for resource, offset in ((119, 0x116e0), (127, 0x13e80)):
            self.assertEqual(struct.unpack_from("<8I", stages[resource], offset),
                             (0x138a, 0x9200015b, 0x800, 0x90000000,
                              0x1389, 0x9200015c, 0x800, 0x90000000))
        for resource in (142, 147):
            for limit in (7, 18):
                self.assertIn(struct.pack("<III", 0x9027, 0x804, 0x90000000 + limit), stages[resource])

    def test_zeuth_counter_writes_on_original_disc(self):
        import build as guide_builder
        import struct

        # Every aligned immediate add/sub to ZEUTH (0x9021), including alternate
        # branches. These are instruction sites, NOT a sum of obtainable points.
        stages = {i: data for i, _, data, *_ in guide_builder._decoded_stages()[1]}
        writes = {}
        for i, data in stages.items():
            for offset in range(0, len(data) - 15, 16):
                op, amount, arg, dest = struct.unpack_from("<4I", data, offset)
                if dest == 0x9021 and op in (0x1390, 0x1391):
                    self.assertEqual((amount >> 16, arg), (0x9000, 0))
                    writes.setdefault(i, []).append((offset, (amount & 0xffff) * (1 if op == 0x1390 else -1)))
        self.assertEqual(writes, {
            2: [(0x9ab0, 1)], 10: [(0xa290, 1)], 29: [(0x9610, 1)],
            54: [(0xc5b0, 1), (0xc660, 1)], 55: [(0xdf20, 1), (0xdfb0, 1)],
            61: [(0x8fd0, 1)], 66: [(0xe2a0, 1), (0xe2f0, 1)],
            69: [(0x12470, 2), (0x12540, 1)], 80: [(0x9540, 2), (0x9560, 1)],
            82: [(0x9c80, 1)], 95: [(0xac20, 2), (0xac50, -1), (0xb270, 1)],
            98: [(0x10dc0, -1), (0x10e50, 1)], 105: [(0x52a0, -1), (0x5320, 1)],
        })
        # Two independent defeat events in each Setsuko map, not an IF/ELSE.
        for i, a, b in ((54, 0xc5b0, 0xc660), (55, 0xdfb0, 0xdf20)):
            for offset, pilot in ((a, 0x19a), (b, 0x1a2)):
                self.assertEqual(struct.unpack_from("<4I", stages[i], offset + (48 if i == 54 else 32)), (0x18, 2, pilot, 0))
            self.assertIn(struct.pack("<4I", 0xb, 0, 0, 0), stages[i][min(a,b):max(a,b)])
        # Rand 29 uses ELSE. Rand 36 reads the battle dialogue flag separately.
        self.assertEqual(struct.unpack_from("<I", stages[80], 0x9550)[0], 0x138b)
        self.assertEqual(struct.unpack_from("<4I", stages[95], 0x4450), (0x41, 0x1a4, 0, 0))
        self.assertEqual(struct.unpack_from("<4I", stages[95], 0xb260),
                         (0x1389, 0x900201a4, 0x800, 0x90000001))

    def test_reference_annotations_follow_current_terminology_and_ui(self):
        import build as guide_builder

        terms, _ = guide_builder._load_terms()
        reference, _ = guide_builder._expand_reference_terms(
            json.loads(REFERENCE.read_text(encoding="utf-8")), terms
        )
        skill_names = {item["name"] for item in reference["rare_pilot_skills"]}
        self.assertIn(terms["skill/category-f"], skill_names)
        self.assertNotIn("伪新人类", skill_names)
        original = json.loads(REFERENCE.read_text(encoding="utf-8"))
        current_effects = guide_builder._json(guide_builder.REMAINING_UI)[
            "leadership_effect_by_offset"
        ]
        for source, rendered in zip(
            original["rare_leadership_effects"], reference["rare_leadership_effects"]
        ):
            offset = source["effect"].removeprefix("{{leadership-effect/").removesuffix("}}")
            self.assertEqual(rendered["effect"], current_effects[offset])

    def test_stage_guide_coverage_and_evidence_contract(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        coverage = manifest["coverage"]
        self.assertEqual(coverage["playable_title_count"], 107)
        self.assertEqual(coverage["playable_resource_number_count"], 107)
        self.assertEqual(coverage["playable_chunk_count"], 153)
        self.assertEqual(coverage["flow_condition_count"], 658)
        self.assertEqual(coverage["all_parsed_condition_count"], 670)
        self.assertEqual(coverage["condition_corpus_count"], 670)
        self.assertEqual(coverage["hidden_entry_count"], 36)
        self.assertEqual(coverage["hidden_step_count"], 160)
        self.assertEqual(coverage["progression_entry_count"], 135)
        self.assertEqual(coverage["progression_stage_card_count"], 101)
        self.assertEqual(coverage["akurasu_correction_count"], 1)
        self.assertEqual(coverage["akurasu_hidden_text_correction_count"], 7)
        self.assertEqual(coverage["akurasu_correction_card_count"], 1)
        self.assertEqual(coverage["reference_upgrade_carryover_count"], 20)
        self.assertEqual(coverage["reference_full_upgrade_bonus_count"], 14)
        self.assertEqual(coverage["reference_pilot_skill_count"], 45)
        self.assertEqual(coverage["reference_pilot_skill_level_table_count"], 15)
        self.assertEqual(coverage["reference_rare_pilot_skill_count"], 12)
        self.assertEqual(coverage["reference_leadership_category_count"], 15)
        self.assertEqual(coverage["reference_leadership_effect_count"], 59)
        self.assertEqual(coverage["reference_rare_leadership_effect_count"], 19)
        self.assertEqual(coverage["reference_mech_ability_count"], 45)
        self.assertEqual(coverage["reference_bazaar_part_count"], 28)
        self.assertEqual(coverage["reference_bazaar_unit_count"], 15)
        self.assertEqual(coverage["reference_team_attack_count"], 12)
        verified = coverage["progression_verification_counts"]
        self.assertGreater(
            verified["stage-script"] + verified["stage-script-partial"],
            verified["guide-supplement"],
        )
        self.assertEqual(sum(coverage["evidence_level_counts"].values()), 160)
        self.assertGreaterEqual(coverage["used_global_term_count"], 200)

    def test_every_playable_resource_has_a_locked_stage_witness(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(
            set(manifest["resources"]),
            {f"{number:03d}" for number in range(1, 108)},
        )
        for number, chunks in manifest["resources"].items():
            self.assertTrue(chunks)
            for chunk in chunks:
                self.assertRegex(chunk["resource_name"], rf"^stg_{number}[a-z]?\.bin$")
                self.assertRegex(chunk["function_address"], r"^0x[0-9A-F]{8}$")
                self.assertRegex(chunk["stored_sha256"], r"^[0-9a-f]{64}$")
                self.assertRegex(chunk["decoded_sha256"], r"^[0-9a-f]{64}$")

    def test_guide_entries_are_rendered_and_globally_term_bound(self):
        source = json.loads(HIDDEN.read_text(encoding="utf-8"))
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        page = GUIDE.read_text(encoding="utf-8")
        ids = [entry["id"] for entry in source["entries"]]
        self.assertEqual(len(ids), 36)
        self.assertEqual(len(set(ids)), 36)
        for entry_id in ids:
            self.assertIn(f'id="secret-{entry_id}"', page)
        placeholders = set()
        for source_path in (HIDDEN, PROGRESSION, REFERENCE, HIDDEN.parent / "sr-triggers.json"):
            placeholders.update(
                re.findall(
                    r"\{\{([^{}]+)\}\}",
                    source_path.read_text(encoding="utf-8"),
                )
            )
        self.assertEqual(placeholders, set(manifest["terminology"]["used_ids"]))
        self.assertEqual(set(manifest["terminology"]["sources"]), placeholders)

    def test_player_names_units_and_weapons_use_global_term_ids(self):
        page = GUIDE.read_text(encoding="utf-8")
        progression = PROGRESSION.read_text(encoding="utf-8")
        hidden = HIDDEN.read_text(encoding="utf-8")
        reference = REFERENCE.read_text(encoding="utf-8")

        for term_ref in (
            "{{people/leben}}",
            "{{unit/chaos-leo}}",
            "{{people/anemone}}",
            "{{people/sara-tyrell}}",
            "{{unit/brockary}}",
            "{{unit/baldios}}",
            "{{weapon/0235}}",
        ):
            with self.subTest(term_ref=term_ref):
                self.assertIn(term_ref, progression + hidden + reference)

        for stale in (
            "勒温",
            "混沌利奥",
            "安妮莫奈",
            "莎拉·泰瑞尔",
            "布拉卡利",
            "巴尔迪奥斯",
        ):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, page)

        self.assertIn("雷本驾驶混沌·雷欧参战", page)
        self.assertIn("阿尼莫奈", page)
        self.assertIn("莎拉·泰雷尔", page)
        self.assertIn("布洛克利", page)
        self.assertIn("巴鲁迪奥斯", page)
        self.assertIn("百式默认解锁超级米加发射器", page)

    def test_player_ui_has_ten_views_and_no_collapsed_content(self):
        page = GUIDE.read_text(encoding="utf-8")
        self.assertEqual(page.count('<a class="mode-tab'), 10)
        self.assertEqual(page.count('class="guide-panel"'), 10)
        self.assertNotIn("<details", page)
        self.assertNotIn("<summary", page)
        self.assertNotIn('class="hero', page)
        self.assertNotIn('class="toolbar', page)
        self.assertNotIn('type="search"', page)
        self.assertNotIn("证据定位", page)
        self.assertNotIn("全局术语绑定", page)
        self.assertIn("加入／取得", page)
        self.assertIn("临时参战", page)
        self.assertIn("离队／换机", page)
        self.assertIn("强化／新能力", page)
        self.assertIn("本话隐藏进度", page)
        self.assertIn("周目继承", page)
        self.assertIn("剧情换机改造继承", page)
        self.assertIn("通用全改造奖励", page)
        self.assertIn("小队长能力", page)
        self.assertIn("游戏内全部45项特殊技能", page)
        self.assertIn("游戏内有名称的机体特殊能力", page)
        self.assertIn("常规强化零件", page)
        self.assertIn("可购买机体", page)
        self.assertIn("合体攻击一览", page)
        self.assertNotIn("驾驶员数据库", page)
        self.assertIn("Akurasu 资料差异", page)
        self.assertNotIn("胜败／SR条件", page)
        self.assertNotIn('class="conditions-block"', page)
        self.assertNotIn('class="condition-kind"', page)
        self.assertEqual(page.count('class="stage-block correction"'), 1)
        self.assertNotIn("英文拼写混用", page)
        self.assertNotIn("英文武器名拼写", page)
        self.assertNotIn("Gundam XX", page)
        self.assertNotIn("Chaos Caper", page)
        self.assertIn("同一格重复列出", page)

    def test_pilot_skill_effects_and_rare_holders_are_rendered(self):
        page = GUIDE.read_text(encoding="utf-8")
        seed = page.split("<h3>SEED</h3>", 1)[1].split("</article>", 1)[0]
        extended = page.split("<h3>扩展人</h3>", 1)[1].split("</article>", 1)[0]
        commander = page.split("<h3>指挥官</h3>", 1)[1].split("</article>", 1)[0]
        genius = page.split("<h3>天才</h3>", 1)[1].split("</article>", 1)[0]
        extreme = page.split("<h3>极</h3>", 1)[1].split("</article>", 1)[0]
        double_action = page.split("<h3>二次行动</h3>", 1)[1].split(
            "</article>", 1
        )[0]
        self.assertIn("最终伤害变为1.1倍", seed)
        self.assertIn("最终命中率、回避率和暴击率＋20%", seed)
        self.assertNotIn("技能等级", seed)
        self.assertNotIn('class="skill-level-detail"', seed)
        self.assertIn("技能等级越高，效果越强", extended)
        self.assertIn("命中率、回避率和暴击率提高", extended)
        self.assertIn('class="skill-level-detail"', extended)
        self.assertIn("L7", extended)
        self.assertIn("本作没有L8、L9数据", extended)
        self.assertIn("距离5", commander)
        self.assertIn("L4", commander)
        self.assertIn("持有人：真、阿斯兰、基拉、拉克丝", seed)
        self.assertIn("持有人：斯汀、奥尔、史黛拉", extended)
        self.assertIn("持有人：桑德曼（我方常驻）", genius)
        self.assertIn("持有人：金卡拉姆（客串友军；无常驻我方持有者）", extreme)
        self.assertIn("敌方专用", double_action)
        self.assertIn("我方常驻与可控客串角色均无人持有", double_action)
        self.assertIn(
            "持有人：桂、苏茜亚、卡洛德、凯吉南（客串友军）、贝克（客串友军）",
            page,
        )
        self.assertEqual(page.count('class="skill-level-detail"'), 15)
        self.assertEqual(page.count('class="rare-badge"'), 31)
        self.assertIn("持有人：托比", page)
        self.assertIn("持有人：兰德", page)
        self.assertIn("持有人去重后不超过5人的技能标为稀有", page)
        self.assertIn("Akurasu 把指挥官写成最高L9", page)
        self.assertIn("Akurasu 把扩展人概括为最高L9", page)
        self.assertIn("拉克丝的舰长效果", page)
        self.assertIn("漏掉托比效果的“援护时”限定", page)

    def test_single_file_page_has_no_runtime_network_dependency(self):
        page = GUIDE.read_text(encoding="utf-8")
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertIn('<script type="application/json" id="guide-manifest">', page)
        self.assertIsNone(
            re.search(r"<(?:script|img)[^>]+src=[\"']https?://", page, re.I)
        )
        self.assertIsNone(re.search(r"<link[^>]+href=[\"']https?://", page, re.I))
        self.assertNotIn("@import", page)
        self.assertNotIn("fetch(", page)
        for ordinal in range(107):
            self.assertIn(f'id="stage-{ordinal:03d}"', page)

    def test_regional_character_and_unit_identities(self):
        for suffix, expected, stale in (
            ("", ("查尔斯／蕾", "查尔斯、蕾", "雷／塔丽亚", "比亚路I世", "巴尔特菲尔德驾驶村雨"),
             ("查尔斯／雷", "查尔斯、雷", "塔莉亚", "比亚I世")),
            ("-tw", ("查爾斯／蕾", "雷／妲莉雅", "哥連卡普爾", "奇拉姆攻擊航艦", "費加大王號的HP"),
             ("科倫卡普爾", "奇拉姆攻擊航母", "費加大王的HP")),
            ("-hk", ("查爾斯／蕾", "尼爾／泰莉亞", "哥連卡布爾", "比加大王號的HP", "大鐵牛", "擊墜日札"),
             ("科倫卡普爾", "波士機械人", "擊墜亞贊", "比加大王的HP")),
        ):
            with self.subTest(edition=suffix):
                page = (GUIDE.parent / f"srwz-z-flow-guide{suffix}.html").read_text(encoding="utf-8")
                body = page.split("<body>", 1)[1].split("<script", 1)[0]
                for name in expected:
                    self.assertIn(name, body, name)
                for name in stale:
                    self.assertNotIn(name, body, name)
                self.assertIn(
                    'data-art-id="display-name/pilot/0685/display" data-art-ja="レイ" data-art-name="蕾"',
                    body, "Ray Beams must use the Eureka Seven pilot record",
                )

    def test_sr_changes_by_battle_and_difficulty(self):
        for page in GUIDE.parent.glob("srwz-z-flow-guide*.html"):
            with self.subTest(page=page.name):
                cards = dict(re.findall(
                    r'id="stage-(\d{3})">.*?<section class="sr-goal">(.*?)</section>',
                    page.read_text(encoding="utf-8"), re.S,
                ))
                self.assertEqual(len(cards), 107)
                self.assertEqual(sum('<p><b class="later"' in v for v in cards.values()), 54)
                self.assertEqual(sum("sr-victory" in v for v in cards.values()), 17)
                self.assertEqual(sum(v.count('<p><b class="later">') for v in cards.values()), 59)
                self.assertIn('？？？</p><p><b class="later">→ ', cards["000"])
                self.assertIn("第4回合", cards["052"])
                self.assertEqual(cards["024"].count('class="later"'), 2)
                self.assertIn("20%", cards["024"])
                self.assertIn("第3回合", cards["024"])
                self.assertIn("Y≥21", cards["041"])
                self.assertIn("Y＜28", cards["057"])
                self.assertEqual(cards["031"].count("<li>"), 1)
                self.assertIn("BIG-FAU", cards["101"])
                self.assertIn("The Big", cards["101"])
                self.assertIn("4000", cards["000"])
                self.assertRegex(cards["058"], r"前半</b>[无無]</p><p><b>[后後]半</b>.*4回合")
                self.assertRegex(cards["096"], r"前半</b>.*5回合.*[后後]半</b>[无無]")
                self.assertNotIn("→", cards["093"])
                for mode, turns in (("HARD", 5), ("NORMAL", 6), ("EASY", 7)):
                    self.assertRegex(cards["093"], rf"{mode}</b>[^<]*{turns}回合")

    def test_sr_phase_witnesses_and_localized_triggers(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(manifest["coverage"]["sr_transition_count"], 59)
        labels = json.loads((GUIDE.parent / "data/sr-triggers.json").read_text(encoding="utf-8"))
        resources = manifest["resources"]
        self.assertEqual(resources["001"][0]["sr_phases"][1]["set_part_offsets"], ["0x5480"])
        self.assertEqual([p["sr"] for p in resources["086"][-1]["sr_phases"]], [0, 0, 0, 1, 1, 0])
        self.assertEqual([p["sr"] for p in resources["094"][-1]["sr_phases"]], [0, 1, 2] * 4)
        import build as guide_builder

        self.addCleanup(guide_builder._use_edition, "zh")
        for code, suffix in (("zh", ""), ("zh-hant", "-tw"), ("zh-hant-hk", "-hk")):
            guide_builder._use_edition(code)
            terms, _ = guide_builder._load_terms()
            page = (GUIDE.parent / f"srwz-z-flow-guide{suffix}.html").read_text(encoding="utf-8")
            for number, chunks in resources.items():
                card = page.split(f'id="stage-{int(number)-1:03d}">', 1)[1].split("</article>", 1)[0]
                for chunk in chunks:
                    index = chunk["archive_index"]
                    phases = chunk.get("sr_phases", [])
                    for phase in phases:
                        if phase["part"]:
                            self.assertTrue(phase["set_part_offsets"])
                    if index == 130:
                        continue
                    for slot in {p["sr"] for p in phases} - {0}:
                        key = f"story/{index:03d}/condition/02/{slot:02d}"
                        self.assertIn(guide_builder._expand_terms(labels[key][code], terms, set()), card, key)

    def test_manifest_input_hashes_are_current(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for relative, lock in manifest["inputs"].items():
            payload = (PROJECT_ROOT / relative).read_bytes()
            self.assertEqual(len(payload), lock["size"])
            self.assertEqual(hashlib.sha256(payload).hexdigest(), lock["sha256"])


    def test_three_editions_are_built_and_linked(self):
        import build as guide_builder

        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        expected = {
            "zh": ("srwz-z-flow-guide.html", "zh-Hans", "流程图", "超级机器人大战"),
            "zh-hant": ("srwz-z-flow-guide-tw.html", "zh-Hant-TW", "流程圖", "超級機器人大戰"),
            "zh-hant-hk": ("srwz-z-flow-guide-hk.html", "zh-Hant-HK", "流程圖", "超級機械人大戰"),
        }
        self.assertEqual(set(manifest["editions"]), set(expected))
        for code, (name, lang, tab, title) in expected.items():
            with self.subTest(edition=code):
                payload = (PROJECT_ROOT / "guide" / name).read_bytes()
                self.assertEqual(
                    hashlib.sha256(payload).hexdigest(), manifest["editions"][code]["sha256"]
                )
                page = payload.decode("utf-8")
                self.assertIn(f'<html lang="{lang}">', page)
                self.assertIn(tab, page)
                self.assertIn(title, page)
                self.assertEqual(page.count('<a class="mode-tab'), 10)
                self.assertEqual(page.count('class="guide-panel"'), 10)
                self.assertEqual(page.count("data-edition="), 3)
                # Picture slots only: the site fills them; no game art in this repo.
                self.assertEqual(page.count('<span class="art-slot"'), 38 + 15 + 29 + 40)
                for panel, count in (("bazaar", 15), ("team-attacks", 29), ("upgrade-carryover", 40)):
                    body = page.split(f'data-panel-content="{panel}"', 1)[1].split('data-panel-content="', 1)[0]
                    self.assertEqual(body.count('data-art-kind="unit"'), count)
                self.assertEqual(page.count('class="unit-op"'), 17)
                self.assertNotIn("data:image/", page)
                self.assertIn(f'href="{name}" data-edition="{code}"', page)
                self.assertRegex(page, rf'data-edition="{code}"[^>]*aria-current="page"')
                for ordinal in range(107):
                    self.assertIn(f'id="stage-{ordinal:03d}"', page)
                if code != "zh":
                    for simplified in ("流程图", "隐藏要素", "临时参战", "本话隐藏进度", "合体攻击一览"):
                        self.assertNotIn(simplified, page)
                    self.assertIn(f'href="/?lang={code}"', page)

    def test_regional_guide_data_mirror_simplified(self):
        import build as guide_builder

        try:
            for code in ("zh-hant", "zh-hant-hk"):
                with self.subTest(edition=code):
                    guide_builder._use_edition(code)
                    status = guide_builder._regional_data_status()
                    self.assertEqual(set(status), set(guide_builder.GUIDE_DATA_NAMES))
        finally:
            guide_builder._use_edition("zh")


if __name__ == "__main__":
    unittest.main()
