# RE1-N · 从战斗资料到演出回合表

[交互对照](../../decomp/sp/index.html#turns) · [逐份摘要](turns.csv) · [重编源码](../../decomp/sp/matching/battle/build_timeline.c) · [数据布局](../../decomp/sp/matching/battle/ak.h)

## 入口与分支

0x30D8F0 在开场 0x30E190 之前生成整张表。战斗上下文指针存于 0x75A970，上下文中的两队分别从 +80 和 +1708 开始。每队八人，每人 200 字节。各成员的最大 HP、当前 HP、最大 EN、当前 EN 在 +180、+184、+188、+190。行动槽从上下文 +3344 开始，每条 304 字节，+4256 为行动数，+4260 给出开场阵营。

一条行动有四个 16 字节来源、三个 32 字节目标，分屏另有两个来源和两个目标。行动 +284 决定是否先加入分屏项。分屏和普通项使用同一组临时 HP、EN，+289、+290 控制同一条行动里仅扣一次的额外消耗。行动结束时保留 HP、EN 供下一条使用。六项容量是根据对象布局恢复的上限，原函数依赖调用方给出有效组合。

- +4272 为零时，读取目标资料 +26 的反应编号。重算时，剩余 HP 为零返回 0，否则伤害大于 50 且剩余 HP 低于 25% 返回 1，达到 25% 且低于 75% 返回 2，其余返回 3。使用单精度比值。
- 当普通项只保留分屏后的一个目标，0x30DF30 的延迟槽给 a3 赋 1。特定的分屏结果使它在 0x30DF60 被清零，0x30DF64 调用取索引 0。另一条路径在 0x30DF84 调用，沿用索引 1。此处索引指向行动的普通目标资料，输出都落在槽 0。

## ARMSX2 普通鉴赏

沿用 [RE1-C](RE1-C.md) 的按 Start 前即时档。日版 SP 原盘一份，旧 v4 测试镜像八份。headless 软件渲染，只读跟踪，不替换代码。原盘 EE 内存与 RE1-N 联合链接的 139,785 字节全同。v4 的八处字差异见 [历史对照](world-variant.csv)。

| 即时档 | 输入行动 | 类型序列 | 保留目标索引 | 相对生成前变化的字节 |
| --- | ---: | --- | --- | ---: |
| 原盘、201、349 | 各 3 | 0 / 1 / 2 / 2 / 2 / 3 | 1 | 各 361 |
| 471、479、601、650、721 | 各 2 | 0 / 2 / 2 / 3 | 无此分支 | 各 226 |
| 878 | 2 | 0 / 2 / 2 / 3 | 无此分支 | 216 |

九份都在 Start 后第 76 帧写完表，第 102 帧进入 0x30E7B0。累计 21 条行动，38 次来源结算、39 次目标结算、39 次反应重算。跟踪只保留到首次进入主循环。这里未核对画面，也没有覆盖索引 0 的实机路径。

## 主机复算

[采集](capture_turns.py) 在 0x30D964 取完整指针，结合 0x30D978 取得的队伍地址拼出 4,296 字节输入。先校验两次读取的地址与重合部分。另取生成之前及之后 0x75DC00 的整表，各 2,816 字节。

[复算程序](../../decomp/sp/matching/tests/turn_replay.c) 直接编入本批 C 源码，隔离无关的界面和资源初始化。只喂入上下文地址、上下文内容和生成前的表。主机指针显式换算成 EE 地址，保留未写位置的原值。[核对脚本](check_turns.py) 将生成后的表留作独立预期值。Clang 的 `-O0`、`-O2` 各自逐字节检查了 25,344 字节，均一致，其中 2,429 字节有变化。两次核对使用同一组输入，按九份统计。

[独立用例](../../decomp/sp/matching/tests/turn_cases.c) 另测了 54 组阈值和 33 组编排，含保留目标 0 的路径。[EE 布局](../../decomp/sp/matching/tests/battle_layout.c) 由 32 位 MIPS 目标编译检查。

## 复核

在本批提交用 [联合构建流程](../../decomp/sp/matching/battle/README.md#从干净构建更新网页) 生成 ELF。采集需要本地镜像、对应的九份即时档、独立存储卡和 ARMSX2。输出目录须为新目录。后续提交核对原始记录时沿用本批 ELF，并指定 `--through RE1-N`。

~~~sh
D=docs/battle-wide-re1
ELF=work/re1/re1n-elf/joined.elf
OUT=work/re1/re1n-turns
/opt/homebrew/bin/python3 "$D/capture_turns.py" "$OUT" "$ELF"
/opt/homebrew/bin/python3 "$D/check_turns.py" "$OUT" "$ELF" --through RE1-N --out "$OUT/rechecked.csv"
cmp "$OUT/rechecked.csv" "$D/turns.csv"
python3 -m unittest discover -s decomp/sp/matching -p test_turns.py
~~~
