# RE1-B · SP 普通鉴赏与战斗的 matching decomp

[战斗动画进度](../index.html) · [初版、The Best 和 SP 对照](../../z/matching/README.md) · [SP 动画独立构建](animation/README.md) · [战斗引擎增量与联合链接](battle/README.md)。本页保留 RE1-B 的 183 个函数基线。

日版 SP 原盘 `SLPS_259.20` 的 [183 个函数](layout.tsv)全部从 C/C++ 重编并联合链接到原地址。最后一个差异 [`0x411790 clear_position`](clear_position.c) 已消除。[编译器实验](COMPILER.md) 和 [ARMSX2 普通鉴赏记录](../../../docs/battle-wide-re1/RE1-B.md) 分别说明重编条件和实际运行路径。

| 核验对象 | 结果 |
| --- | ---: |
| [逐函数结果](baseline.tsv) | 183 / 183，35,796 字节 |
| 连续代码区间内的 16 字节自然对齐 | 50 个区间，另 864 字节 |
| [数据和跳转表](data-baseline.tsv) | 9 / 9，425 字节，含表间填充 |
| GNU ld 与 [MWLDPS2](mwlink.tsv) 分别联合链接 | 103 个目标文件，共 37,085 / 37,085 字节 |
| [静态调用图](menu_graph.py) | 16 个菜单入口，277 个直接调用点，110 个不同目标 |
| [反例](negative.tsv) | 11 处单字节改动均精确定位 |

本轮在 [RE1-A 的 30 个函数](controls/re1a.tsv) 上新增 153 个。旧函数的地址、长度和原盘及重编 SHA-256 保持不变。源码没有内联汇编、原版指令数组或链接后的机器码修补。通过编译选项、类型、控制流和常量表复现。`clear_position.c` 有一项局部编译设置，见下文。

## 从菜单到战斗

| 入口 | 还原的职责 |
| --- | --- |
| [`0x431BC0`](enter.c) | 写入模式、提示号和转场状态，初始化控件，依次把设置和选项页压栈。 |
| [`0x431C80`](frame.c) | 菜单主函数长 1,032 字节。复制输入的有效 382 字节，按转场、焦点或遮挡调整输入，绘制背景和面板，间接分派，提交光标并重置样式。 |
| [`0x4A0970`](dispatch.c) | 16 个四字节函数指针。`0x432048` 执行 `jalr v0`，返回点为 `0x432050`。表尾 `0x4A09B0` 的输入指针指向 `0x763870`。 |
| [`0x42EB20`](settings.c) | 方向、队伍、快捷选择、位置清除、撤销重做与确认。另见 [焦点逻辑](focus.c)、[选择面板](panels.c) 和 [C++ 对象前缀](widgets.h)。 |
| [`0x42F990`](confirm.c) → [`0x410260`](validate.c) | 4,720 字节的校验函数覆盖攻防、组合、TRI、援护和战斗请求打包的调用顺序。校验失败保留四字节诊断，成功才申请启动。 |
| [`0x432090`](transition.c) → [`0x440720`](launch.c) | 转场阶段 5 等待淡出和音频后启动，保存场景、转到 52，指定返回场景 54。 |
| [`0x432290`](lifecycle.c) | 退出鉴赏时释放资源并恢复音频。战斗结束后回到设置页走另一条路径。 |

`0x42E970–0x432324`（右端不含）是 48 个连续函数，`0x411790–0x412EE4` 是 22 个连续函数。菜单帧直接调用 14 个目标，共 15 处。16 个处理函数另有 262 处，指向 96 个不同目标。[调用点实测表](../../../docs/battle-wide-re1/menu-calls.csv) 另列原盘和 v4 的实际命中数。范围止于这两层直接调用，未递归覆盖所有外部函数和虚表。

## 最后一处差异 0x411790

[清除位置](clear_position.c) 按阵营选取 76 字节的 `SideCopy`，按 `8 + 12 × (u8)pos` 清空机体、机师和副驾驶的六个半字。只有位置 1 和 2 需要调用 [`attack_flags`](weapon_flags.c) 判断队长武器是否为 TRI。若位 `0x04` 有效，再用位置 **0** 的机体和主驾驶调用 `0x432DC0` 重新选择默认武器，写回阵营内偏移 68。所有路径都调用 `0x40F810` 重建队伍。

原版在 `0x41180C` 的分支延迟槽 `0x411810` 先把常量零按无符号字节扩展到 v1，再用移位和加法乘以 12。`0x411824` 起按未对齐字读取队长和主驾驶，`0x411834` 调用默认武器选择。`0x413820` 附近另有相同的零扩展和索引计算，这个参照点没有计入 183 个函数。

| 同一份源码与 b50 `-O4,p` | 结果 |
| --- | --- |
| 默认传播优化 | 编译器折叠队长地址。188 字节，首个差异是 `0x4117F0` 的分支位移 `13 → 0F`，182 / 183。 |
| 只在 `clear_position.c` 关闭 `opt_propagation` | 保留 `s8 leader = 0` 到 `(u8)leader` 的计算，204 字节、51 条指令完全匹配，183 / 183。 |
| 所有文件都关闭传播优化 | 仅 157 / 183。相邻的 `set_unit`、`set_pilot` 等均受影响。 |

局部 pragma 是一种可复现的编译方法，无法据此还原原厂是否用了同一 pragma、怎样划分文件或如何写内联函数。运行时另核对了四个调用点、14 次实际清除和 7 次清除后完整开战，包括 TRI 重选和非 TRI 保持原槽。

## 复现字节比对

在实验工作树根目录运行。需要 Python 3、Docker、支持 `qemu-i386` 的 Linux 镜像和 PATH 上的 `mipsel-linux-gnu-{ld,nm,objcopy,objdump}`。本机使用已有的 `sdg-mwcc-qemu`、QEMU 7.2.22 和 GNU Binutils 2.46.1。`--tools` 默认 `work/re1/match`，`--image` 可切换本地镜像。工具和输入的哈希见 [编译器实验](COMPILER.md)。构建容器断网，只读挂载工具，编译和链接在临时目录中完成。

~~~sh
M=decomp/sp/matching
ISO="../srwz-zh/build/iso/sources/Super Robot Taisen Z - Special Disc [J].iso"
ELF=work/re1/sp.elf
R=work/re1/re1b-final-iso
python3 -m unittest discover -s "$M"
python3 "$M/match.py" --strict --iso "$ISO" --out "$R"
python3 "$M/match.py" --strict --elf "$ELF" --out work/re1/re1b-final-elf
for file in joined.elf report.tsv tables.tsv menu-calls.tsv; do
  cmp "$R/$file" "work/re1/re1b-final-elf/$file"
done
cmp "$R/report.tsv" "$M/baseline.tsv"
cmp "$R/tables.tsv" "$M/data-baseline.tsv"
python3 "$M/audit.py" --elf "$ELF" "$R/joined.elf"
python3 "$M/mwlink.py" --elf "$ELF" --out work/re1/mwlink-b --all
~~~

`--iso` 和 `--elf` 是两种输入方式，单独复核只需一种。两次干净构建的四个文件均逐字节一致。`joined.elf` 的 SHA-256 为 `8f3cd6ea79aa64349e7b29f16a6a5ddb61fa855a7f566736c71a5fc15106b56a`。MW 链接器有自己的文件头和布局，另比较相同 EE 地址的有效区间，两个文件的整文件哈希不用于互比。

~~~sh
# 故意去掉局部设置。只应报 clear_position 不匹配并返回 1。
python3 "$M/match.py" --strict --elf "$ELF" --propagation default --out work/re1/re1b-plain-final
# 独立对照组。额外链接资源目录循环、焦点切换与左右回调。
python3 "$M/match.py" --strict --elf "$ELF" --with-catalog --with-focus --out work/re1/re1b-controls
~~~

独立对照组为 [资源目录](controls/catalog.c) 和 [三个焦点函数](controls/focus.tsv)，共增加 384 字节。扩展构建共 187 / 187，36,180 字节函数，37,060 字节含对齐，另加 425 字节表。四项均不改变正式分母。

## 两套链接器怎样验收

1. [`match.py`](match.py) 核对原盘 ELF 的 SHA-256，取第 4 节，文件偏移 `0x980`、EE 起点 `0x100000`、长度 `0x3CAD80`。函数边界来自反汇编、调用关系和编译结果。先逐编译单元独立链接，逐项比较符号地址、长度和全部字节，保留第一个差异的 EE 地址。
2. `--strict` 再将 102 个含代码的单元和只定义表的 `dispatch.o` 联合链接。只指定各连续区间、各表的首地址，函数间靠链接器对齐。用符号表核对全部函数的起点和大小，再核对所有分配节。`jal` 目标、延迟槽、跳表和对齐填充都参加比较。
3. [`mwlink.py`](mwlink.py) 把同一批目标文件分别交给 GNU ld 和 MWLDPS2。MW 的 `MAIN` 包含空隙，脚本检查空隙均为零，只计入登记的 59 个范围。它对照每份输入的 REL 记录和输出的 `.relMAIN`，从原始字、符号和 GP 重算 2,432 个重定位结果，并逐项检查 277 个菜单调用、16 个处理函数指针与输入指针。
4. [`audit.py`](audit.py) 在内存副本中分别翻转 11 个字节，覆盖普通指令、分支、两种延迟槽、间接调用、两类对齐和各类表。脚本还输出 [非零基跳表样本](switches.tsv) 及 [菜单引用](references.tsv)。

尚未还原的地址在 [`symbols.ld`](symbols.ld) 中明确列出，含 `rebuild_teams`、`default_slot`、`pack_member`、`pack_order`、`slot_selectable`、底层绘制、音频和虚表。战斗内部帧分派 `0x30E7B0` 在 RE1-C 完成[原盘字节匹配](battle/world.c)，另有 [RE1 主机模型](../re1/)。两个链接产物只用于核验，不可作为完整游戏引导。变量名、结构名和翻译单元边界均为推断。

## RE1-A 历史基线

`210a6a31` 的 [30 个函数](controls/re1a.tsv) 共 2,176 字节，18 个目标文件构成 11 个区间，含对齐共 2,260 字节。当时采用 b22 `-O3,p -sdatathreshold 0`，[旧编译器对照](toolchains.tsv) 只覆盖首批函数。扩展后的选择见 [RE1-B 编译器实验](COMPILER.md)。[8 组回卷记录](../../../docs/battle-wide-re1/README.md#re1-a-回卷复核) 仍使用这份冻结清单。

### 首批七个差异的来源

首批最初在 3.0.3 与 `-O3` 下有 23 个匹配。单独换成 b22 和 `-O3,p` 后，3 个函数直接匹配，4 个仍有差异，另有一个已经匹配的绑定函数退化。下表长度单位为字节。

| EE 地址及函数 | 旧基线 | 仅换工具链和参数 | 最终与原版 | 判定依据 |
| --- | ---: | ---: | ---: | --- |
| [2F3C90 序列推进](advance.c) | 192 | 208 | 208 | 参数修正分支布局后，`2F3CD4` 仍多一次 `andi`。重复数按 u8 取值，零按 1 处理，延迟槽恢复为 nop。此处读取组中第一项。 |
| [2F3D60 回卷](rewind.c) | 128 | 144 | 144 | 原逻辑在模式 1 返回 1。比较指令沿用 v0，命中后仅将时钟减一，直至返回都没有重写 v0。旧模型误写为返回 2，连带改变寄存器复用和分支调度。 |
| [2F40E0 资源移除](release.c) | 84 | 80 | 80 | 剩余两条 addu 的源寄存器次序相反。先取索引表的行指针，再按 bank 和 slot 寻址。查询函数也统一使用 Catalog。 |
| [2FFC20 图层推进](layer.c) | 112 | 100 | 116 | `+4357` 为无符号字节。末帧且为所属层时要检查等待条件，原版在 `2FFC70` 和 `2FFC80` 分别调用推进函数。合并为单一调用点会改变控制流。 |
| [42F990 鉴赏确认](confirm.c) | 156 | 160 | 160 | C 无改动。恢复失败提示音参数所在的分支延迟槽和成功分支入口 `42F9F0`。 |
| [431600 背景判定](visibility.c) | 48 | 56 | 56 | C 无改动。两个 case 共同跳到 `431620`，返回路径和填充恢复。 |
| [4326F0 武器查表](weapon.c) | 124 | 136 | 136 | C 无改动。恢复有符号参数扩展时的寄存器选择、索引计算顺序及分支目标。 |

[2F3DF0 序列绑定](sequence.c)从原先匹配的 100 字节变成 104 字节。与推进函数共享 [repeat_count](sp.h) 后恢复为 100 字节。绑定读取当前项，推进读取第一项。这个内联函数是可复现的 C 表达方式，原始源码是否如此组织未知。
