# SP 战斗与鉴赏的 matching decomp

以日版 SP 原盘 `SLPS_259.20` 为目标。用 PS2 编译器从 C 生成目标文件，链接到原虚拟地址，再直接比较机器码。只有函数入口、长度和每个字节都相同才计为 MATCH。C 文件中没有内联汇编或原指令数组，构建后不改写机器码。

[首批逐函数结果](baseline.tsv) 中 23 / 30 个函数完全一致，共 1276 / 2176 字节。分母只包含 [layout.tsv](layout.tsv) 选定的函数。一个函数只要差一个字节，整段都不计入通过字节数。

- 战斗驱动 `0x2E9EE0`、序列绑定与重置、图像和精灵初始化、鉴赏队员与武器槽读取、菜单重置和请求标志等已匹配。
- 序列推进、回卷、资源移除、图层计时、鉴赏确认、背景显示判定和武器表查找仍有差异。报告的 first_difference 为首个不同字节的 EE 地址和原值、生成值。长度不同且公共前缀完全一致时记录前缀终点。
- 战斗帧分派 `0x30E7B0`、鉴赏菜单帧 `0x431C80` 和合法性检查 `0x410260` 未纳入。另见 [RE1 主机语义模型与回放证据](../../../docs/battle-wide-re1/README.md)。符号名、字段意义、原始编译器版本和源文件划分仍属推断。

## 复现

在实验工作树根目录运行。需要 Python 3、Docker 和 PATH 上的 GNU Binutils 交叉工具 `mipsel-linux-gnu-{ld,nm,objcopy,objdump}`，本机为 2.46.1。容器只需 sh 和 qemu-i386，本机使用已有的 sdg-mwcc-qemu 和 QEMU 7.2.22，可用 --image 指定安装了 qemu-user 的 Linux 镜像。编译容器断网，只挂载工具和临时构建目录。

工具目录默认为 work/re1/match，可用 --tools 更改。需自行准备以下文件，工具、原盘和目标文件均不进仓库。

| 文件 | SHA-256 |
|---|---|
| mwcps2-3.0.3-020716/mwccps2.exe | c894c769efbce7938f7c334ee408e6e3c1fae2da033e02cbdecfe9f88210f236 |
| mwcps2-3.0.3-020716/LMGR326B.dll | cf78f32244ad6b5a716589403663030de9cb604f4027d0a3da92de2a91506d83 |
| wibo-i686（1.2.0，需执行权限） | 2575d3b0a2f408b2c2b0850db56f1af5d005a138394a6774eba77b6708ecc304 |
| 原盘内 SLPS_259.20 | 9c345c4a19e7abd791b00af707fe1f44086da6b1b21b8a4344a5872b307c5101 |

```sh
M=decomp/sp/matching
python3 -m unittest discover -s "$M"
python3 "$M/match.py" --iso "../srwz-zh/build/iso/sources/Super Robot Taisen Z - Special Disc [J].iso"
# 若已提取原盘 ELF，可改用以下命令。严格模式在首批基线上应返回 1。
python3 "$M/match.py" --elf work/re1/sp.elf --strict
```

每次从空目录编译。默认模式检查已登记范围及原始哈希，并在原有 MATCH 退化时失败。--strict 还要求所有函数通过。输出在 work/re1/matching-result，可用 --out 更改。审阅 report.tsv 后再手动更新 baseline.tsv。

## 比对细节

- 原 ELF 已去符号。文件哈希通过后取第 4 节，文件偏移 0x980，EE 起点 0x100000，长 0x3CAD80。根据反汇编和调用关系手工划界，计入返回或尾跳的延迟槽，排除函数间对齐。新增函数需复核边界。
- Metrowerks CodeWarrior PS2 3.0.3 020716 使用 `-nostdinc -sdatathreshold 0 -O3 -c`，调度和尾调用设置见 [sp.h](sp.h)。每个编译单元独立链接，第一函数按表定位，其余函数由链接器布局。跨单元引用使用原地址，其他外部引用见 [symbols.ld](symbols.ld)。这样可隔离超长候选。匹配调用者只证明其调用指令正确，被调函数单独验收。
- 用链接后符号大小截取生成代码。跳转、分支、全局地址和延迟槽全部参与比较。当前只验证选定函数的代码，不覆盖节间填充、数据、完整链接布局或整盘重建。

以序列推进为例，可并排检查原盘和候选反汇编。

```sh
mipsel-linux-gnu-objdump -d -m mips:5900 --start-address=0x2f3c90 --stop-address=0x2f3d60 work/re1/sp.elf
mipsel-linux-gnu-objdump -d -m mips:5900 work/re1/matching-result/advance.elf
```
