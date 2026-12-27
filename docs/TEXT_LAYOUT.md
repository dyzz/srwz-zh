# 文字排版规则

本文规定各画面的行宽、行数、断行和缩进。字形与补丁见 [文字绘制](TEXT_RENDERING.md)，
字节编码见 [编码规则](VISIBLE_TEXT_ENCODING_RULES.md)。

## 1. 统一引擎

- 浏览器、Node 和 Python 共用 `shared/text-layout/engine.mjs`。
  Python 经 `tools/srwz/js_layout.py` 调用，构建检查在 `tools/srwz/build_layout.py`。
- 语料保存最终断行。对白在构建时只检查，不自动改写。
- 配置在 `config/text-layout/`：`rendering-mode.json`、`native-scene-contracts.json`、`zh-layout-profiles.json` 和词表。
  `contracts.mjs`、`proportional-metrics.mjs` 等由 `tools/text_layout/export_*.py` 生成，不手改；用
  `export_js_contracts.py --check` 查漂移。
- 审校网站使用同步的引擎副本，由网站工程的 `npm run layout:sync` 更新。
- 宽度按实际像素计算，包括引号、标点、缩进和最后一个字的外沿。

## 2. 各画面参数

| 画面 | 字格 | 每行上限 | 行数 |
| --- | ---: | ---: | --- |
| 剧情对白 | 21×12 | 483 px／23 格 | 3 |
| 地图对白 | 20×11 | 420 px／21 格，行尾标点可多 4 px | 3 |
| 战斗字幕 | 22×11 | 462 px／21 格，行尾标点另计 | 2 |
| 本篇与 SP 流程梗概 | 16×10 | 480 px／30 格 | 按字段；SP 窗口最多 11 行 |
| 本篇滚动字幕 | 24×12 | 528 px／22 格 | 按字段 |
| `summary/03/000`、`summary/04/000` | 24×12 | 504 px／21 格 | 按字段 |
| SP 滚动旁白 | 25×12 | 575 px／23 格 | 按字段 |
| 人物图鉴 | 21×12 | 336 px／16 格 | 可滚动，窗口 9 行 |
| 机体图鉴 | 21×10 | 546 px／26 格 | 可滚动，窗口 5 行 |
| 词典 | 21×12 | 525 px／25 格 | 可滚动，窗口 5 行 |
| 武器列表 | 本篇 20×9，SP 16×9 | 按原位置居中测宽 | 1 |
| 关键词列表 | 18×12 | 按原位置居中测宽 | 1 |

地图对白指关卡文本第 1 区，即编号含 `/dialogue/01.` 的记录；其他剧情对白用普通窗口。

以下画面用固定格，不走比例排版：

- HSFC 短梗概：3 段，每段 66 字节，相当于 32 格。
- VT1 第 40、50 号教学页：每行 56 字节，即 28 个双字节字，再加换行。40 号共 9 行（标题、7 行正文、提示），
  50 号共 7 行。由 `fixed_grid_prose.py` 排版，不加字号控制。SP 的 `sd/vt1/40/0` 是另一份正文。

## 3. 英数和标点

- 语料直接写英文、数字和标点，不加 `<z>` 或收窄标签；比例字距由程序处理。
- 英文单词、数字、编号、小数、百分比和受保护的专名不得拆开。
- 压缩中文标点的规则见 [文字绘制](TEXT_RENDERING.md#3-比例字距补丁)。
- 行首不得出现句末标点和闭合括号，行末不得出现开引号和开括号。对白可由人工断成以 `……` 开头的行；
  自动断行不会这样做。

## 4. 剧情和地图对白

- **以日文分行和已审定断行为准，不能因为一行放得下就合并。**
- 优先在与日文断点对应的中文标点后断行；对应标点偏离较远时才选其他词界。
- 不在 `$n` 一类变量之后、`·` 两侧、英数串内部或受保护词内断开；也不把“了、的、着”等字单独带到下一行。
- 续行开头写一个全角空格。首行以 `“‘（《【` 开头时，写盘改用 16 px 宽的空白字 `0x93FD`，使续行与正文对齐。
  实现为 `continuation_indent.py`。选项行不缩进，已有对齐结构的卡片原样保留。
- 本篇简体、繁体的剧情和地图对白还用字形真实墨迹检查窗口边缘。`outside`、`clipped` 和无法判断的行都不通过；
  距边缘 4 px 以内标为贴边。实现为 `shared/text-layout/story-ink.mjs`。
- 只有日文原文带关键词链接时，`《…》` 才按链接处理，两个书名号不占宽度。

处理顺序：

1. 写回译文。
2. 运行 `check_story_dialogue_layout.py`。
3. 用 `relayout_story_breaks.py` 按日文和审定意见恢复断行；只处理词内断行时用
   `rebalance_story_dialogue.py`，地图超宽用 `reflow_map_dialogue.py`。
4. SP 对白由 `normalize_sp_dialogue.py` 处理，再更新 `tools/special_disc/event_gallery/author_talk.py` 的事件鉴赏文本。
5. 构建并回读。

词表 `zh-story-unbroken-words.json` 由 `build_story_unbroken_words.py` 从常用词和专名表生成，不直接编辑。

### 地点字幕

`〜基地　通路〜` 使用 U+301C，在窗口内居中，规则在 `chinese_layout.location_caption`。
`normalize_location_captions.py --write` 会改动大量现有记录，必须先看 `--check` 的差异，不能直接批量执行。

## 5. 战斗字幕

- 最多两行；行数不必与日文相同，也不影响字幕时长。
- 已有断行多数是有意安排，不因一行放得下就全部合并。只有第二行仅剩一个字或标点时才考虑合并。
- 续行缩进为一个整格 `0x8140`，行首 `“` 也占整格，两行正文因此对齐。
- 自动断行按 462 px。检查现有文本时，行尾标点的步进可超过上限以下数值，前提是墨迹不碰到 X640：

| 标点 | 允许超出 |
| --- | ---: |
| `？》` | 20 px |
| `：】` | 21 px |
| `”）` | 22 px |
| `。` | 23 px |
| `、` | 24 px |
| `，；` | 26 px |
| `！` | 27 px |

`…`、`—`、汉字和英数没有余量。

## 6. 梗概、滚动字幕和图鉴

- 每段首行缩进一个全角空格，保留段落和空行。
- 除段落末行外尽量排满，可以在词语中间断开；标点规则和英数保护仍然有效。
- 同一条文本优先选能让非末行宽度一致的共同行宽。比例排版时，只有所有非末行距上限都不超过一格才采用较窄的共同行宽。
- `：` 或 `；` 后特意另起、且下一行不缩进的断行要保留。
- 构建检查允许行尾 `，。、；：？！` 悬出 12 px，正文本身不能超过上限。
- 图鉴中少数成组名称另有防拆规则，见 `build_layout._library_protected_terms`。

工具为 `apply_prose_layout.py`、`reflow_flow_scroll.py`、`reflow_fixed_summary.py` 和 `audit_uniform_prose.py`。
SP 流程的窗口参数在 `flow-layout.json`。

### 滚动空行

空行必须保留原来的全角空格 `0x8140`，个数和行位置都不能变。零长度行会让整块滚动文字消失（issue #29，黑泽小皮反馈）。

- 本篇共有 14 行，分布在 `summary/00`、`01`、`05`、`07`。
- SP 旁白共有 8 行：`000` 两行，`001` 一行（21 个空格），`002` 一行，`003` 两行，`008`、`009` 各一行。

`validate_scroll_placeholders()` 在构建时检查，也可运行 `audit_scroll_placeholders.py`。

### 世界史字段容量

MTV_PROS 每个字段有自己的字节数，不能互借。同一屏可能由几个字段拼成，例如第 09、10 组分别显示 3、2、2 行。
重排要同时满足行宽、每个字段的行数和字节数，由 `summary_layout_capacity.py` 与 `reflow_fixed_summary.py` 处理。

## 7. 检查

```sh
python3 tools/text_layout/export_js_contracts.py --check
python3 tools/text_layout/build_story_unbroken_words.py --check
python3 tools/text_layout/check_story_dialogue_layout.py
python3 tools/text_layout/audit_scroll_placeholders.py
node --test shared/text-layout/engine.test.mjs
```

正式构建还会在 `build_story_component.py` 和 `verify_full_story_iso_content.py` 中检查写回结果。
`docs/issue-assets/` 下的 `prose-step-audit-20261026/layout-report.json`、
`shared-js-layout-20261028/prose-width-evidence.json` 和 `mixed-compact-20261028/evidence.json`
是这些工具和测试的输入，不能删除。
