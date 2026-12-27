# RE1-U　日版 Z 战斗动画对照

[三版交互进度](../../sp/index.html#editions) · [地址](layout.tsv) · [逐函数 SHA-256](baseline.tsv) · [差异字](changes.tsv) · [构建摘要](build.json) · [SP 的独立构建](../../sp/matching/animation/README.md)

## 目前匹配了哪一部分

从普通战斗使用的 `open_animation`、`battle_drive` 向两端和下游追踪，包含动画资源入口、脚本、机体与图层更新、场景与影子、特效、绘制、面板、反馈、清理和返回状态。计数以日版原盘函数边界为准。鉴赏菜单、地图主程序、脚本文件、模型与纹理都不占这里的进度。链接结果用于校验，仍引用外部环境，无法独立运行。

| 日版 | 连续代码区间，右端不含 | 连续函数 | 区间外 | 函数体 B | 对齐 B | 21 组表 B | 联合核对 B |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 初版 SLPS_258.87 | 0x2E2DC0 – 0x308CF0 | 481 | 5 | 153,944 | 2,896 | 1,364 | 158,204 |
| The Best SLPS_732.70 | 0x2E3190 – 0x3090C0 | 481 | 5 | 153,944 | 2,896 | 1,364 | 158,204 |
| SP SLPS_259.20 | 0x2E89C0 – 0x30F1F0 | 499 | 5 | 156,104 | 3,048 | 1,316 | 160,468 |

初版、The Best 各 486 个函数中，481 个只用 C，5 个含 EE / VU0 辅助代码。SP 对应 499 和 5。两项统计依据不同，连续区间也包含平台辅助代码。其余 5 个分布于另外 4 段，分别为 `get_tile`、`cache_unit_icon`、`begin_portraits`、`portrait_status` 和 `notify_hit`。SP 沿用 [RE1-S 核心](../../sp/matching/battle/README.md) 的 496 个函数再加 8 个，其中 3 个与核心相邻。三版大量复用相同实现，不能加总成独立函数数目。这里的全匹配限于已划定的代码、填充和数据，不能推出所有武器已测。

[扫描逻辑](../../sp/matching/mainline_build.py) 在初版和 The Best 分别从 0x100000 扫到 0x3F55B0 和 0x3F5D30 之前，取直接 J / JAL。两版各有 7 个外部调用位置，进入 5 个不同函数。组合这些入口可静态到达全部 486 个函数。未发现构建内的 JALR。间接跳转另用 8 张跳转表和 [重定位核验](../../sp/matching/mwlink.py) 处理。区间外五个函数的直接引用仅来自上述连续区间，未排除其他间接引用。外部调用点供界定范围，未计入本批重编函数。

## 相同与差异的判据

- 初版和 The Best 共用同一批 215 个目标文件。200 个 C 单元与 SP 共用源码路径，另有 15 个 `z_*.c`。编译时两版均定义 `SRWZ_MAINLINE=1`。共用源码的地址注释沿用 SP，应查表取得相应版本地址。两个链接使用各自的[导入](imports.tsv)和[数据布局](tables.tsv)，不假定统一平移。每版先独立核对对象，再用 GNU ld 与 MWLDPS2 分别联合链接。
- 两版相差 2,349 个代码字。1,399 处为 R_MIPS_26，950 处为 R_MIPS_LO16，另有 145 个 R_MIPS_32 表项变化。每处均能按输入对象的 REL 种类、符号、原始值与配对加数计算得出。每版核对 997 对 HI16 / LO16、7 处 GPREL16 及 [1,517 条直接转移](calls.tsv)，其中 1,305 条在构建内，212 条到 57 个外部地址。另在内存副本中逐项破坏 486 个函数、354 段对齐与 21 组数据，每版 861 个单字节反例均准确定位。
- 与 SP 按还原符号对应。131 个函数字节相同，195 个只因重定位不同，另外 160 个存在长度、指令或引用关系差异。先校验各版实际加载字节，再由 [mainline_record.py](../../sp/matching/mainline_record.py) 对照重定位，未对原始指令做掩码匹配。`first_sp_difference` 是首个无法仅用重定位解释的字偏移，也可能是较短一侧结尾。结构偏移、诊断行号、编译器调度都可能造成差异。SP 另有 18 个单列函数，包含从大函数拆出的逻辑。
- [脚本入队](queues.tsv) 在 14 个函数内分别恢复指令地址、队列指针的最终位移和两个常量参数，计入延迟槽。表内地址为相对调用方入口的偏移。三版按调用方和静态位置排序后，世界 88 处、场景 91 处的队列种类、指令号、参数长度一致。运行时哪些分支执行仍受条件影响。

## 对实际战斗有何影响

| 环节 | 初版和 The Best | SP |
| --- | --- | --- |
| [驱动](z_drive.c) | 2,012 字节，准备、播放和收尾在同一函数 | [84 字节入口](../../sp/matching/battle.c) 通过三个阶段回调分派 |
| [模式](z_mode.c)与[资源](z_open.c) | 模式表 7 项，模式 6 走另一条路径。OP0 / OP1 / OP2 分别加载索引和数据 | 模式表 5 项，另行绑定演出资源 |
| [按键](z_playback.c)与[跳过](../../sp/matching/battle/world.c) | 播放状态 8 字节。跳过时若尚未全黑，请求时长 1 | 播放状态 10 字节。同一位置请求时长 15 |
| [绘制深度](../../sp/matching/battle/draw_packet.c) | 有符号 16 位，直接索引 | 无符号 32 位，大于等于 1,024 时取 1,023 |
| [受击](../../sp/matching/battle/turn_values.c)与[台词](z_standard_cues.c) | 先按剩余 HP 比例 25%、75% 分档，在排台词时检查伤害是否大于 50 | 在受击分类中提前检查伤害 |
| [头像](../../sp/matching/animation/portrait_loader.c) | 忙时传回底层的非零状态 | 对应分支返回 1 |

[布局断言](../../sp/matching/tests/battle_layout.c) 分别检查 32 位目标结构。例如两套上下文依次为 4,256 和 4,296 字节。将 SP 的偏移量直接用于初版会读错字段。编译器 b50 和 b52 的加载结果相同，唯一的符号差异见[编译器实验](../../sp/matching/COMPILER.md#re1-u)。

## 复现构建

在实验工作树根目录使用已有的[编译工具](../../sp/matching/COMPILER.md)、原盘和 SP 的 b50 [独立构建](../../sp/matching/animation/README.md#复现)。下列命令要求新的输出目录。记录命令会重写本目录中的核验摘要。两个正篇输入也可用 `--elf-dir` 指向含 original.elf 和 best.elf 的目录。原盘与工具不入库。

~~~sh
M=decomp/sp/matching
R=work/re1
ISO=../srwz-zh/build/iso/sources
for cc in b50 b52
do
  python3 "$M/mainline_build.py" --iso-dir "$ISO" --compiler "$cc" --out "$R/z-$cc"
done
python3 "$M/mainline_record.py" --iso-dir "$ISO" --elf "$R/sp.elf" \
  --sp-build "$R/re1t-full-b50" --build "$R/z-b50" --repeat "$R/z-b52"
python3 -m unittest discover -s "$M"
python3 decomp/sp/progress.py --check
~~~

ARMSX2 实际关卡的采集、两种主机优化级别的 C 复算及证据边界见[普通战斗记录](../../../docs/BATTLE_WIDE_ENGINE.md#从开战到结束)。
