# RE1-B · 编译器和链接器的可辨识范围

[字节匹配总览](README.md) · [完整参数矩阵](matrix.tsv) · [编译器与依赖哈希](toolchains.tsv) · [两套链接器对照](mwlink.tsv) · [标记来源实测](tags.tsv)

**复现首选 CodeWarrior PS2 3.0 build 50（030527）或 build 52（030722），速度优化 `-O4,p`。** 现有函数在这两版上生成相同字节。项目默认选 b50，保留原来的非零基 `switch`。这是一个能复现的配置，不能唯一认定原厂的编译器版本或完整命令行。

~~~text
C      -nostdinc -sdatathreshold 2 -O4,p -c
C++    -nostdinc -sdatathreshold 2 -O4,p -Cpp_exceptions off -inline level=5 -c
~~~

C 文件按 `.c` 编译，13 个 C++ 文件按 `.cpp` 编译。只有 [`clear_position.c`](clear_position.c) 局部使用 `#pragma opt_propagation off`。实验中 `local` 表示该默认设置，`default` 取消局部设置，`off` 在全部文件关闭传播优化。`#pragma pack(2)` 用于机体和机师键的半字对齐。

## RE1-U

[日版 Z 正篇战斗动画](../../z/matching/README.md) 的独立实验扩大到每版 486 个函数。b50 和 b52 均以 `-nostdinc -sdatathreshold 2 -O4,p` 和源码中的局部编译设置生成 215 个目标文件。214 个目标文件整文件相同，仅 [z_target_meters.c](../../z/matching/z_target_meters.c) 对应的对象相差一个字节。差异位于非加载的 `.strtab`，对应 32 字节局部跳转表的名字。b50 为 `@499`，b52 为 `@491`。两个版本配套的 GNU 与 MW 联合产物按链接器分组，分别也只差这个字符。[检查程序](mainline_record.py) 同时验证符号类型、表长、地址、节标志和除此一字节之外的整个文件。表在初版为 0x43FD00，在 The Best 为 0x4404F0。

这能区分本次构建的两个编译产物。原盘未保留上述局部符号，三张日版的版本标记仍相同，两个编译器也都逐字节复现了相应的加载范围。原厂版本和整套编译参数尚无法唯一确定。以下实验保留最初的 183 函数样本口径。

## 183 个函数能区分哪些优化

[RE1-A 的 30 个函数](controls/re1a.tsv) 在 b22、b38、b50、b52 上均不能区分 `-O3,p` 与 `-O4,p`。本轮固定源码、声明和目标地址，先对 14 个构建各测这两档。再对最接近的两版分别改变优化、小数据、内联、异常和常量传播设置。另两组单独检验源码写法。连续两轮 82 组的明细文件各自一致。每轮有 14 组通过全部函数、数据和联合链接，12 组使用原写法，2 组改写了四个 `switch`。

| 构建 | `-O3,p` | `-O4,p` | `-O4,p` 加等价零基写法 |
| --- | ---: | ---: | ---: |
| b22 020926 | 175 | 180 | 183 |
| b38 030307 | 175 | 180 | 183 |
| b50 030527 | 178 | 183 | 未另测 |
| b52 030722 | 178 | 183 | 未另测 |
| 其余 10 个构建 | 至多 84 | 至多 84 | 未另测 |

b50 和 b52 在 28 组同参数实验中均得到相同的逐项明细。比较对象为从各自构建成功的符号中导出的 4,699 条函数或数据记录，含地址、大小、首个差异与编译结果 SHA-256。`matrix.tsv` 的 `compared` 和 `details_sha256` 对应每组的明细条数和文件散列。另列编译、链接、符号错误影响的函数数。记录的是按项比较成功的部分，无法链接的项没有参与字节比较。

### 速度优化

在 b50 和 b52 下，单独将 `-O4,p` 换成 `-O3,p` 会损失五个函数，仍有 178 个函数、29,072 字节和 9 张表匹配。只按函数长度筛选会漏掉其中两处。

| 函数 | 原版长度 | `-O3,p` 长度 | 首个不同字节的 EE 地址 |
| --- | ---: | ---: | --- |
| [validate](validate.c) | 4,720 | 4,720 | `0x4108A4` |
| [set_unit](change_unit.c) | 636 | 680 | `0x411860` |
| [set_pilot](change_pilot.c) | 284 | 284 | `0x411B2A` |
| [set_partner](partner.c) | 636 | 652 | `0x411D55` |
| [toggle_member](toggle_member.c) | 448 | 468 | `0x411F90` |

`-O2,p` 匹配 0 个，`-O3`、`-O3,s`、`-O4`、`-O4,s` 均为 101 个。`-O3,p -opt intrinsics` 仍为 178，`-O4,p -opt nointrinsics` 仍为 183。这个对照支持四级速度优化，单独打开内建函数优化无法解释以上五处。等效选项组合、原文件边界和其他未试参数仍可能得到相同结果。

### 其余参数

| 每次只改变一项 | b50 和 b52 的观测 |
| --- | --- |
| `-sdatathreshold` | 0 匹配 155，1 匹配 170，2、3 全部通过。4 至 6 有 116 个函数受链接错误影响，7 和 8 有 123 个。 |
| `-inline level=n`，仅 C++ | 默认、2、3 均匹配 170，1 匹配 169，4 匹配 182，5 至 8 全部通过。 |
| `-Cpp_exceptions on` | 171 个函数匹配。 |
| 传播优化 | 只关 `clear_position` 时 183，取消局部设置时 182，全局关闭时 157。 |

`_gp = 0x4D2870` 同时见于原盘 `.reginfo`、ARMSX2 的菜单帧寄存器和重编链接布局。用当前声明把阈值调到 4 后，编译器尝试通过 GP 访问 `viewer_input`。其地址 `0x4A09B0` 超出带符号 16 位偏移能表示的范围，GNU ld 报 `R_MIPS_GPREL16` 溢出。这里不能把错误项都解释成函数内容不同。小数据阈值的结论依赖 `extern` 声明和原盘布局。

内联深度 4 的 [`unit_open.cpp`](unit_open.cpp) 会生成独立的 20 字节 `__ct__6ObjectFv`，`open_units` 长 512 字节。深度 5 时消去额外构造函数，`open_units` 恢复 492 字节。测试表明当前的 [C++ 继承结构](widgets.h) 在 5 至 8 层都可行。无法据此断言原厂设定恰好为 5。

## 为什么版本仍不能定死

### 四个非零基 switch

b22 和 b38 在 `-O4,p` 下仅 [tick_options](options_panel.cpp)、[settings_handler](settings.c) 和 [actions_handler](actions.c) 不同。四条指令地址为 `0x417F08`、`0x42ED64`、`0x42F798` 和 `0x430AAC`。原盘在范围检查前用 `addiu` 将索引加 1 或减 12，老版本对直接写出的非零起始 case 生成 `addi`。

[audit.py](audit.py) 在原盘主加载段里保守查找非零偏移、`sltiu` 范围检查、分支、取表地址、索引缩放及 `lw/jr`，另检查每个目标的范围和对齐。[33 处样本](switches.tsv) 全是 `addiu`，包含上面的四处。这个模式支持 b50、b52 对直接写法的解释，扫描未覆盖所有可能的跳表形式。

[零基对照](controls/switch-base.patch) 在临时源码副本中把选择值转成无符号数，再加 1 或减 12，并同步移动 case 值。越界值走原分支。b22 和 b38 此时也能重编 183 个函数和 9 张表。这个实验没有改动指令、目标文件或原盘。它说明即使全部函数都匹配，等价源码仍会造成版本歧义。

### 链接器与版本标记

原盘文件偏移 `0x3CB72D` 处的 `.comment` 长 43 字节，包含 `MW MIPS C Compiler (2.4.1.01)` 和 `PlayStation2`。首批实验把 b22 列为优先候选，依据之一是它的目标文件标记与原盘相同。现在可以直接核实这个标记的来源。

[tags.py](tags.py) 用 b38、b50、b52 编译最小入口 `int __start(void) {return 0;}`。这三版的目标文件均标为 `3.0.0`。各自附带的 `mwldps2.exe`（build 25、27、27）都输出了与原盘 **43 字节完全一致** 的标记。b50 与 b52 附带的链接器文件本身哈希相同。用最终 ELF 的标记无法单独选出 b22。

[完整联合链接](mwlink.py) 还把 b50 的同一批目标文件分别送入 build 25、27。加上 b52 配 build 27、零基 b38 配 build 25、零基 b22 配 build 25，共五组。b22 本地工具包没有自带链接器，最后一项为混合对照。五组输出的 MW 测试 ELF 逐字节相同，SHA-256 均为 `5de0edaea0edfe3384b78875b2d3eaabd4f4ba321036784b3c88c4294c08da86`。与游戏原盘只比较登记的代码和表、GP、MIPS 标志以及标记。该测试 ELF 以 `viewer_tick` 为入口，未恢复原版启动代码和其余加载段。

| 输入和输出 REL 记录 | 数量 | 验证内容 |
| --- | ---: | --- |
| `R_MIPS_26` | 668 | 411 项指向已重编函数，另 257 项指向外部地址。菜单 277 处全部按原调用者、目标符号和指令复核。 |
| `R_MIPS_32` | 99 | 含函数指针、输入指针、跳表偏移。 |
| `R_MIPS_HI16` 与 `R_MIPS_LO16` | 800 + 800 | 比较输入立即数、符号值和输出的高低半字。 |
| `R_MIPS_GPREL16` | 65 | 核对相对 GP 的有符号偏移和原盘字节。 |

本样本没有导致高半字进位变化的额外字段偏移。重算函数只实现实际遇到的五类编码。链接仍由两套真正的链接器分别执行，重算只读输入与输出。

## 重跑

工具放在 `work/re1/match` 下。按 [toolchains.tsv](toolchains.tsv) 的 `build` 建子目录，准备 `mwccps2.exe` 与 `LMGR326B.DLL`，运行原生链接实验的三个目录另放 `mwldps2.exe`。编译器与 DLL 哈希见该表末两列，链接器见 [tags.tsv](tags.tsv)。可用已有的 [PS2 编译器合集](https://github.com/decompme/compilers/releases/download/compilers/ps2_compilers.tar.xz) 和 [wibo-i686](https://github.com/decompals/wibo/releases/tag/1.2.0)。工具和游戏文件不随源码提交。

| 本地输入 | SHA-256 |
| --- | --- |
| 原盘 `SLPS_259.20` | `9c345c4a19e7abd791b00af707fe1f44086da6b1b21b8a4344a5872b307c5101` |
| `mwcps2-3.0b50-030527/mwccps2.exe` | `c96f7ff4617048b0d882a98858d029e71adb98abd4aea46ab891516f26cc88e0` |
| `mwcps2-3.0b52-030722/mwccps2.exe` | `4a9d1289d2b444e240d79dd7f579eb2c0179f15d191fe51c0ac7d387e6de646c` |
| `wibo-i686`，需执行权限 | `2575d3b0a2f408b2c2b0850db56f1af5d005a138394a6774eba77b6708ecc304` |

~~~sh
M=decomp/sp/matching
ELF=work/re1/sp.elf
python3 "$M/matrix.py" --elf "$ELF" --out work/re1/matrix-final --jobs 4
python3 "$M/tags.py" --elf "$ELF" --out work/re1/tags.tsv
python3 "$M/mwlink.py" --elf "$ELF" --all --out work/re1/mwlink-b
# 单独重现老版本的源码对照。需要 patch 命令。
python3 "$M/match.py" --strict --elf "$ELF" --compiler mwcps2-3.0b22-020926 \
  --zero-based --out work/re1/re1b-zero22
~~~

只需要一个构建时，矩阵可加 `--build 030527`。`--opt` 的值省去 `-O`，例如 `--opt 3,p`。检查数字差异时在不同目录跑每组配置，单独保留报告、对象对应的 ELF 和日志。
