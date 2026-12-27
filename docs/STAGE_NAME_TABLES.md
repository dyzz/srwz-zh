# 关卡内的小队名表与集市广告

两类文字都嵌在 `DATA/STAGE.BIN` 的各个块里，槽位固定，只能原位写入。都必须从程序实际使用的指针定位，不能靠搜索字节特征。

## 小队名表

本篇每条记录 `0x34`（52）字节：

| 偏移 | 内容 |
| --- | --- |
| `+0x00` | 条件（4 字节） |
| `+0x04` | 小队序号，有符号；负数表示表结束 |
| `+0x05` | 名称 33 字节：最多 16 个双字节字加结尾 `00` |
| `+0x26`–`+0x30` | 六个半字 |

- 每关有三个表：程序先从前两个里选一个，再加载共用的第三个。读取代码在 Original `0x1C8584–0x1C85AC`、`0x1C89BC`、`0x1C89CC`、`0x1C8B30–0x1C8C20`，最多 30 个位置。
- 非空名称每版 2,511 条，两版相同。
- 六个半字属于本条记录，不能用来判断下一条是否有效。
- 清单：`config/stage-default-formation-inventory.json`；重新冻结用 `tools/refreeze_stage_default_formation_inventory.py`；测试 `tests/test_stage_squad_tables.py`。
- 清单里的布局名 `formation18+33+1` 只是写入时核对前后字节的范围，不是记录边界。

改动初始编队译名后，清单的 SHA 会变，要依次更新：清单 → `zh-release-font-assignments.json`、`zh-release-font.json`、`full-story-components.json` 中的 SHA → SP 字体与 `config/editions/sp/inputs.json`。

## 集市滚动广告

98 个块各有一条，共 49 种句子。代码 `tools/srwz/bazaar_tickers.py`。

定位路径：

1. 关卡初始化函数表：文件 Original `0x2FF0B0`、Best `0x2FF830`。
2. 初始化函数把整备脚本指针写入 `0x594F98`（Best `0x595798`）。
3. 脚本由 12 字节命令组成：`+0` 操作码（s16），`+8` 指针。操作码 `0x0A` 是整备入口，指针可以为空；0、1、3 表示结束。
4. 指针指向 `0x220` 字节的记录：`+0x18C`、`+0x18E` 机体编号，`+0x190` 可选的事件指针，`+0x194` 起 140 字节是广告文字，以 `00` 结尾并补零。

- 记录前常见的 `FF` 不是标志，不能用来搜索。
- Best 有两块位置不同：块 26 `0x9324 → 0x93A4`，块 161 `0x1054 → 0x10B4`。
- 集市缺货提示是另一条文字，在 `remaining-ui.json`；条件是 `((byte[0x558570] & 0xF) >> 2) == 1`。

## SP 小队名

- 266 个日文名，1,451 个字段：STAGE 42 个块共 1,338 个，`NISVDATA` 块 4 共 113 个。
- 译文 `corpus/zh/special-disc/squad-names.json`，清单 `config/products/special-disc/squad-name-inventory.json`。
- `scan_squad_names.py` 扫描（`--freeze` 更新清单），`verify_squad_names.py` 回读，写入在 `stage_auxiliary.py` 和 `migrate_nisv.py`。
- 块 047 偏移 `0x3808` 的“桂”、块 040 带成员编号的记录需要单独处理。STAGE 块 0、`stg_500`、`stg_501` 不在范围内。
- 玩家自己取的队名和旧存档里的队名不会改变。
