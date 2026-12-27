# 已修复的缺陷

每节写现象、原因和修复所在。地址为 EE 虚拟地址，注明“文件”的是 ELF 文件偏移。

## BEST 剧情流程打开后黑屏

- **现象**：The Best 从资料库打开“剧情流程”后黑屏（issue #21，反馈：AL-E）。
- **原因**：`DATA/HSFC.BIN` 有两份偏移表，梗概和剧情流程各用一份。归档重排后只更新了梗概那份。
- **修复**：剧情流程那份（文件 Original `0x33BE20`、Best `0x33C610`，由 Best `0x1A6C60` 读取）在 `config/editions/best/source-layout.json` 里登记为别名表，`tools/srwz/best_build.py` 同步更新并核对。梗概那份在 `0x3476A0` / `0x347E90`。`0x33C630` 起是解压后大小，不随归档改动。

发布证据：[BEST_SCENARIO_CHART_FIX_20260909.md](BEST_SCENARIO_CHART_FIX_20260909.md)。

## BEST 第 47 话标题后黑屏

- **现象**：The Best 第 47 话（STAGE 111，`stg_083`）标题后黑屏；STAGE 150（`stg_106c`）地图事件不触发（反馈：贴吧用户_a6bM8ty）。
- **原因**：这两块沿用 Original 的中文文本布局，文本尾部夹着一张 10 项的事件分发表，表里仍是 Original 的地址。
- **修复**：`tools/srwz/stage_dispatch.py` 把表留在 Original 的位置，写入 Best 的跳转目标，并改 `LUI/ADDIU` 指向它。表的块内偏移：111 为 `0x21160`（Best 原位 `0x21150`），150 为 `0x19D60`（Best 原位 `0x19D40`）。
- **防回归**：ISO 回读检查全部 205 个 STAGE 块的分发表目标。

发布证据：[BEST_STAGE47_BLACKSCREEN_CAUSE_20260917.md](BEST_STAGE47_BLACKSCREEN_CAUSE_20260917.md)。

## 内心独白的说话人姓名没有颜色

- **现象**：台词以全角括号开头（内心独白）时，姓名显示成普通文字颜色（反馈：bgcnh）。
- **原因**：识别程序（Original `0x220E70`）按日文 `「`、`（` 的编码判断，中文引号和括号的编码不同。
- **修复**：识别块换成中文编码 `91 41`、`8F E8`；文件偏移 Original `0x33E258`、Best `0x33EA48`、SP `0x3B0ED8`。代码在 `tools/srwz/dialogue_speaker_colors.py`，构建时与编码器的实际输出核对。对话回看共用同一处，一并修复。

## Q&A 红字与句号分行

- **现象**：Q&A 里红字后的句号、逗号单独落到下一行行首（issue #22）。
- **原因**：颜色边界把一句话分成几条记录，排版把边界当成了可换行处。
- **修复**：收尾标点跟随同段的前一条记录，见 `tools/srwz/nisv_strategy_qa.py` 和 `qa_typography.py`。固定列表和放不下的行不移动。

发布证据：[QA_PUNCTUATION_FIX_20260909.md](QA_PUNCTUATION_FIX_20260909.md)。

## 小队名 THE HEAT 乱码

- **现象**：本篇小队名“THE HEAT”中空格之后显示错乱（issue #31，反馈：黑泽小皮）。
- **原因**：小队名按双字节读取，单字节空格 `0x20` 使后面的字全部错位。改用双字节空格又超出 16 字节的槽。
- **修复**：把“E＋空格”合成一个字（编码 `97F0`，字形 4400），整名 15 字节：`82 73 82 67 97 F0 82 67 82 64 82 60 82 73 00`。代码 `tools/srwz/squad_name_ligature.py`，只用于本篇来源为“ザ・ヒート”的小队名。SP 的槽有 28 字节，正常写入。
- **旧存档**：队名存在存档里，不会自动更新；在游戏里改名即可。

## 自动编队名称漏翻

- **现象**：部分自动编成的小队名仍是日文，如“炎のＭＳ乗り”“ガリア部隊”“レオパルド隊”。
- **原因**：提取时靠记录前后的字节特征识别，漏掉了特征不同的记录。
- **修复**：改为从关卡的指针表逐条读取，见 [STAGE_NAME_TABLES.md](STAGE_NAME_TABLES.md#小队名表)。

## 集市广告漏翻

- **现象**：部分关卡的集市滚动广告仍是日文（issue #9，反馈：白鸟九十九）。
- **原因**：按固定前缀搜索，而前缀并不是记录的标志。
- **修复**：从整备脚本的指针定位，见 [STAGE_NAME_TABLES.md](STAGE_NAME_TABLES.md#集市滚动广告)。

## BEST 第 20 话盖纳告白没有字幕

- **现象**：The Best 盖纳告白一段只有语音，没有字幕（反馈：盛装的艾露迪）。
- **范围**：STAGE 040，`CCC` 语音 31、32、33。
- **修复**：`tools/event_subtitles/gainer.py`、`gainer.S` 在三合一合盘时加入，按语音播放时间显示。字幕在 `config/event-subtitles/best-gainer.tsv`、`best-gainer-tw.tsv`、`best-gainer-hk.tsv`，每种语言 34 行。代码位于 `0x793000`，钩子在 `0x1E7CC0` 和 `0x1431B4`。只有 The Best 需要。

## SP 主程序的跳转表被当成文字

- **现象**：主程序里 7 处数据被误提取为文字，写回会破坏跳转表。
- **位置**（文件偏移）：`0x3B2060`、`0x3B2088`、`0x3B3590`、`0x3B35B0`、`0x3B3620`、`0x3C0D44`、`0x3C0D48`。
- **规则**：这些位置永远不写入。检查工具 `tools/special_disc/verification/audit_exe_non_text.py`。

## 战斗台词对错了人

- **现象**：卡兹对莎拉的台词会对西罗克说；卡西马尔援护恩盖与援护基兹的两句互换；初版百鬼兵把挑衅魔神的话说给盖塔。
- **原因**：原盘的触发条件写错。
- **修复**：`tools/srwz/srvc_selector_fixes.py` 修正角色块 59、60、335 的条件，台词、权重和语音不变。The Best 的 335 原盘已正确。SP 不套用。
