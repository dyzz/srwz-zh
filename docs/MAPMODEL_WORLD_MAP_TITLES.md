# MAPMODEL：世界地图地名与战场地形名

`MAP/MAPMODEL.BIN` 里有两类文字：WORLD MAP 画面的地名是预先画好的贴图；战场地形信息里的名称（军事设施、森林等）是文本，用字库绘制。成员的地图和模型结构见 [`mapmodel_layout.py`](../tools/srwz/mapmodel_layout.py) 开头的说明。

## 成员表

| | 本篇、BEST | SP |
| --- | --- | --- |
| 偏移表（主程序文件偏移） | `0x2FAAD0`，197 项 `u32` | `0x3542F0`，202 项 `u32` |
| 地名贴图成员 | 81–195，共 115 个 | 同类成员按原图内容匹配 |
| 含地形名的成员 | 0–80 | 201 个成员中的 200 个 |

每个成员是独立压缩流，占固定的 16 字节对齐空间。写回不改偏移表、成员位置和总大小。

脚本用 opcode `0x0F` 显示 WORLD MAP：handler `0x1E5BD0` 读记录 `+0x08` 的参数（不是 `+0x04`），加 `0x50` 得到选择值，加载时再加 1 得到成员号。女主线第一关参数是 0，对应成员 81“月面 地球联邦军卢特提姆基地”。

## 地名贴图

解码后每个成员在相同位置有两块 512×32、线性 4bpp、低半字节在前的像素，行序上下颠倒，没有 TIM2 头：

| 内容 | 解码偏移 |
| --- | --- |
| 日文地名 | `[0x1DE0, 0x3DE0)` |
| 英文副标题（115 个成员都相同，不改） | `[0x3E40, 0x5E40)` |

- 78 种原图对应 115 个成员。70 种需要重画（101 个成员），8 种中日文字相同（14 个成员），原样保留。
- 重画时只清除原文字的外接矩形，中文居中放进同一矩形。字体是 HarmonyOS Sans SC Light，字号从 26 递减到 18，取第一个放得下的。
- 正式构建只用冻结的像素。压缩先尽量保留原盘的压缩记号，只改写受影响的部分；放不下再扩大重压范围，仍放不下就停止构建。
- SP 有 10 张地名不能按原图直接匹配本篇，用绑定表指定成员、位置和对应的本篇图片。

| 内容 | 位置 |
| --- | --- |
| 译名 | `corpus/zh/ui-atlas/world-map-titles-v1.json` |
| 冻结像素 | `config/world-map-title-render-snapshot.json` |
| SP 绑定表 | `config/assets/special-disc/world-map-title-bindings.json` |
| 写入 | `tools/srwz/world_map_titles.py` |

## 地形名

- 记录每条 `0x1C` 字节，名称在字段内以 NUL 结束。原文编码在中文字库下会显示成别的字（「軍事施設」曾显示成「軍事施Σ」），所以每条都必须译出，不是补贴图能解决的。
- 本篇 84 种名称、475 处。SP 89 种、621 处，其中 120 处是「ダミー」占位，玩家看不到。
- SP 不能只靠与本篇成员匹配来迁移：成员 76–79 是 SP 特有的内容。现在按固定清单逐条写入并从成品回读。

| | 清单 | 译文 | 写入 |
| --- | --- | --- | --- |
| 本篇、BEST | `config/terrain-name-inventory.json` | `corpus/zh/menu/mapmodel-terrain-names.json` | `tools/srwz/terrain_names.py` |
| SP | `config/products/special-disc/terrain-name-inventory.json` | `corpus/zh/special-disc/terrain-names.json` | `tools/special_disc/writeback/terrain_names.py` |
