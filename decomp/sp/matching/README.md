# RE1-A · SP 战斗与鉴赏的 matching decomp

日版 SP 原盘 `SLPS_259.20` 的[首批 30 个函数](layout.tsv)均已从 C 编译、链接到原地址并逐字节匹配。[逐函数结果](baseline.tsv)共 2,176 字节，包含分支、地址立即数、调用目标和延迟槽。和 `3b9bb249` 相比，函数地址、长度和原版哈希均未改变。源码没有内联汇编或原指令数组，构建后不修补机器码。

| 核验范围 | 结果 |
| --- | --- |
| 逐函数 | 30 / 30，2,176 / 2,176 字节 |
| 联合链接 | 18 个目标文件组成 11 个连续区间，含 84 字节对齐填充，共 2,260 / 2,260 字节 |
| 另加独立的循环样本 | `0x2F3EB0` 另 120 字节完全匹配，用于检查优化参数，不计入首批分母 |
| [ARMSX2 回卷差分](../../../docs/battle-wide-re1/README.md#re1-a-回卷复核) | SP v4 普通鉴赏 8 次回放，24,481 次回卷调用与 C 主机模型一致 |

本轮覆盖包括战斗外层驱动、序列计时和回卷、资源索引、图层推进、鉴赏确认和武器查表。战斗帧分派 `0x30E7B0`、菜单帧 `0x431C80` 和合法性检查 `0x410260` 仍见 [RE1 主机模型](../re1/)。没有验证整个 ELF 的重建、原始源文件划分或结构字段命名。

## 编译器判断

固定使用 **Metrowerks CodeWarrior PS2 3.0 build 22，2002-09-26，`-nostdinc -sdatathreshold 0 -O3,p -c`**。所有文件共用同一组参数，无需手写调度或尾调用 pragma。编译器的 `-opt display` 对 `-O3` 报告按体积优化，对 `-O3,p` 报告按速度优化。

[14 个构建、34 组参数的实测](toolchains.tsv)使用同一份最终源码，按文件编译和链接。每个构建至少测试 `-O3,p`，重点候选另测四组。8 组全部通过联合链接。

| 构建 | 目标文件 .comment 版本 | -O2,p | -O3 | -O3,s | -O3,p | -O4,p |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 3.0.3 020716 | 2.4.1.01 | 0 | 22 | 22 | 22 | 22 |
| 3.0 b22 020926 | 2.4.1.01 | 0 | 23 | 23 | 30 | 30 |
| 3.0 b38、b50、b52 | 3.0.0 | 0 | 23 | 23 | 30 | 30 |

- 原盘 `.comment` 在文件偏移 `0x3CB72D` 可读出 `MW MIPS C Compiler (2.4.1.01)`。在测试集合中，只有 b22 的代码和版本标记两项都吻合。[版本列表](https://daniel-mccarthy.github.io/MW/)可交叉核对 b22 的 CRC32 `D226B25D`。[Decompedia 的 MWCC 说明](https://decomp.wiki/en/compilers/MWCC)指出该标记可能来自链接器，多个版本会复用。b22 是首选候选，无法据此排除不同版本的编译器和链接器混用。
- b22、b38、b50、b52 的 `-O3,p` 与 `-O4,p` 都生成完全一致的目标函数。独立验证用的[资源目录初始化](controls/catalog.c)有双层循环。两档都把内层展开为四次字节写入，匹配原版 120 字节。b22 的 `-O3` 生成 136 字节。现有样本支持速度优化，无法唯一判断等级。
- 本次另对 7 个引用外部符号的编译单元测试小数据阈值。b22 的 `0`、`1`、`2`、`3` 得到相同目标文件。阈值 `4` 和 `8` 会改变 battle、confirm、menu、viewer，战斗驱动从 84 字节缩至 64，出现 5 个 `R_MIPS_GPREL16`。该结论依赖现有全局变量的声明方式，不能外推到原厂整个项目。

## 七个差异的来源

旧基线用 3.0.3 和 `-O3` 得到 23 个匹配。单独换成 b22 和 `-O3,p` 后，3 个函数直接匹配，4 个仍有差异，另有一个已经匹配的绑定函数退化。下表长度单位为字节。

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

## 复现

在实验工作树根目录运行。需要 Python 3、Docker 和 PATH 上的 GNU Binutils 交叉工具 `mipsel-linux-gnu-{ld,nm,objcopy,objdump}`，本机版本为 2.46.1。容器需要 sh 和 qemu-i386，本机使用已有的 sdg-mwcc-qemu 与 QEMU 7.2.22，可用 `--image` 指定安装了 qemu-user 的 Linux 镜像。编译容器断网，只挂载工具和临时构建目录。

工具目录默认为 `work/re1/match`，可用 `--tools` 更改。需自行准备以下文件。b22 在 [decomp.me 的 ps2_compilers.tar.xz 合集](https://github.com/decompme/compilers/releases/download/compilers/ps2_compilers.tar.xz)中，选择日期为 020926 的子目录。工具、游戏数据和二进制产物均不入库。

| 文件 | SHA-256 |
| --- | --- |
| mwcps2-3.0b22-020926/mwccps2.exe | 21aa5998116e1491665b9ad09b562081e20a1d92f719c2dd87b99967fb691397 |
| mwcps2-3.0b22-020926/LMGR326B.dll | cf78f32244ad6b5a716589403663030de9cb604f4027d0a3da92de2a91506d83 |
| [wibo-i686](https://github.com/decompals/wibo/releases/tag/1.2.0)（需执行权限） | 2575d3b0a2f408b2c2b0850db56f1af5d005a138394a6774eba77b6708ecc304 |
| 原盘内 SLPS_259.20 | 9c345c4a19e7abd791b00af707fe1f44086da6b1b21b8a4344a5872b307c5101 |

```sh
M=decomp/sp/matching
python3 -m unittest discover -s "$M"
python3 "$M/match.py" --strict --iso "../srwz-zh/build/iso/sources/Super Robot Taisen Z - Special Disc [J].iso"
# 已有原盘 ELF 时，可以单独复核，也可以加入清单外的循环样本。
python3 "$M/match.py" --strict --elf work/re1/sp.elf --out work/re1/re1a-elf
python3 "$M/match.py" --strict --elf work/re1/sp.elf --with-catalog --out work/re1/re1a-catalog
# 对照组，预期 23 / 30 且退出码为 1。
python3 "$M/match.py" --strict --elf work/re1/sp.elf --compiler mwcps2-3.0b22-020926 --opt 3 --out work/re1/re1a-size
```

按 toolchains.tsv 的 build 和 opt 列更换编译器与参数，`--opt` 只填去掉 `-O` 的部分。每次从空目录编译，默认检查已登记地址、长度、原始哈希和原有 MATCH。输出在 `work/re1/matching-result`，可用 `--out` 指定不同目录。report.tsv 的 first_difference 记录首个差异的 EE 地址和原值、生成值。保留每个编译单元的 ELF 供反汇编。

## 验收边界

原盘 ELF 已去符号。脚本核对 ELF 哈希，取第 4 节，文件偏移 `0x980`，EE 起点 `0x100000`，长 `0x3CAD80`。函数范围根据反汇编和调用关系手工划界。先单独链接各编译单元，跨文件引用使用原地址，外部引用见 [symbols.ld](symbols.ld)。生成代码按链接后的符号地址和大小截取，差一个字节即整函数不计入。

`--strict` 要求全部函数通过，并生成 joined.elf。每个连续区间只指定首地址，区间内由链接器按目标文件自然对齐，跨文件调用直接解析到重编函数。检查所有符号的地址、长度，再逐段比较。区间之间尚未还原的代码不纳入统计。原盘 ISO 和单独 ELF 的干净构建生成了相同的 report.tsv 和 joined.elf。以临时内存副本翻转 `2FFC70` 的调用目标、`2FFC74` 的延迟槽、`2F3C8C` 的对齐填充和 `2F3D74` 的常量时，四项均在准确地址被检出。
