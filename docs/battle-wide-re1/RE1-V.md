# RE1-V　普通战斗的动画准备与首次更新

[逐场查看](../../decomp/sp/index.html#editions-setup) · [战斗准备源码及字节证明](../../decomp/battle/setup/README.md) · [12 组输入输出摘要](map-setup.csv) · [SP 起档](seed_setup.py) · [原机采集](capture_setup.py) · [C 复算](check_map_setup.py)

## 实测范围

在未修改的日版原盘上使用 headless ARMSX2 软件渲染。初版与 The Best 沿用 [RE1-U](RE1-U.md) 两套从记忆卡继续的反击档。SP 从第四个战役自然进入关卡索引 18，关卡资源 `stg_013.bin`，用手柄结束玩家阶段、调整被攻击小队的应对指令，并在每次确认前存档。没有改关卡索引、直接写 EE RAM、替换可执行文件或注入补丁。

| 记录 | 准备完成 | 打开动画 | 建立战斗世界 | 第一次播放更新 | 准备函数 | 外部调用 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [初版](../../decomp/sp/index.html#editions-setup-original) | 9 | 53 | 81 | 82 | 16 | 19 |
| [The Best](../../decomp/sp/index.html#editions-setup-best) | 9 | 53 | 81 | 81 | 16 | 19 |
| [SP 战舰反击](../../decomp/sp/index.html#editions-setup-counter) | 9 | 51 | 77 | 78 | 17 | 37 |
| [SP 三对三](../../decomp/sp/index.html#editions-setup-split) | 9 | 53 | 79 | 80 | 17 | 49 |
| [SP 默认应战](../../decomp/sp/index.html#editions-setup-evasion) | 9 | 53 | 79 | 80 | 17 | 48 |
| [SP 防御](../../decomp/sp/index.html#editions-setup-defend) | 9 | 53 | 79 | 80 | 17 | 47 |
| [SP 回避](../../decomp/sp/index.html#editions-setup-evade) | 9 | 53 | 79 | 80 | 17 | 47 |
| [SP 五名驾驶员](../../decomp/sp/index.html#editions-setup-glomar) | 9 | 52 | 78 | 79 | 17 | 37 |
| [SP 三人机体](../../decomp/sp/index.html#editions-setup-baldios) | 9 | 51 | 78 | 79 | 17 | 51 |
| [SP 再度交战](../../decomp/sp/index.html#editions-setup-rocket) | 9 | 53 | 79 | 80 | 17 | 51 |
| [SP 关闭援护](../../decomp/sp/index.html#editions-setup-cover) | 9 | 53 | 79 | 80 | 17 | 33 |
| [SP 开启援护](../../decomp/sp/index.html#editions-setup-guard) | 9 | 53 | 79 | 80 | 18 | 40 |

以确认应战为第 0 帧，四个时点分别取准备函数返回、`open_animation`、`start_battle`、`battle_tick` 的首次探针。表中只计一轮，12 组来自三版、两种关卡资源，部分使用同一交战的不同操作。版本内两轮从不同冷启动生成的即时档重放，原始事件流的 SHA-256 逐组相同。每个原始文件独立核对摘要，压缩文件可能仅因 gzip 时间头不同。初版与 The Best 还与 RE1-U 的两套种子、打开帧及播放首帧对照。

### 两组可直接对照的行为

- [应战选择](../../decomp/sp/index.html#editions-setup-defend) 的机体与背景一致。第一条行动中，机体 558 的普通受击伤害在默认、防御、回避时依次为 2,350、1,410、0。两条分屏记录仍单独保留。此处验证的是将结算结果装入动画，不推断伤害公式。
- [援护防御](../../decomp/sp/index.html#editions-setup-guard) 关闭时，机体 558 的 HP 为 1,250，第一条普通攻击的 0x4 记录写入伤害 3,254。开启后 0x40104 触发 `no_target`，首槽保留 558，伤害为 0。下一槽的 581 承受 1,827，随后还有一次行动。关闭时动画只需登记 558，开启时会登记两机，因此 558 的本地槽号从 0 变成 1。两次同侧坐标 (4,16) 指向地块 3 的上层背景 94。这里的槽号与地图编队序号应分开看。

## 如何核对

1. 读档前后使用隔离记忆卡副本。每次加载后校验关卡字段与资源名。在发现输入、正式采集之前和进入播放后，用 EE 中代码与表对照联合链接范围。正篇各 167,628 字节，SP 169,972 字节。
2. 先执行一次短追踪以发现小队、结算、机体、驾驶员等结构的地址。这一步读取的整块 EE RAM 只在内存中用于找范围。重新读档，在 `begin_battle_setup` 入口记录真正的输入块。校验每处探针、寄存器、返回地址、次序以及输出与下一步输入的连续性。
3. 将匹配的 [C 源码](../../decomp/sp/matching/tests/setup_replay.c) 分别编译为 wasm32 `-O0` 与 `-O2`，按 EE 的 32 位地址放置输入。每次使用新实例，未采集的 EE 地址分别填 0 和 0xA5。按实测顺序逐次核对外部调用和非栈地址参数，提供实测返回值与局部输出。两轮共执行 96 次复算，另有驾驶员表静态子集测试。
4. 比较初始化和准备完成时的整份上下文，正篇 4,256 字节、SP 4,296 字节。另比对 308 字节指针、成员和行动工作记录。直接比较准备完成与打开动画时的整份上下文。另按地图地块和层重算背景，逐项检查行动头、目标槽位和伤害。
5. [反例脚本](test_map_setup_traces.py) 改动三组真实追踪的内存副本。每版 6 个追踪反例和 9 个 C 复算反例，包括缺失返回、错误时序、交换调用顺序、变动 HP、错位的外部参数和修改最后一个输出字节。45 个均触发预期错误。

观察到 18 个函数的全部入口。尚有未执行分支，如指定演出 ID、合体和部分费用处理。本批只观察到先手侧为 1。外部服务内部状态、后续场景像素、全武器覆盖以及 PCSX2 手测均不在这个结论内。

## 复现

需要三版原盘、[本批 b50 构建](../../decomp/battle/setup/README.md#复现构建)、[RE1-U](RE1-U.md#证据及复现) 两套 `ready.p2s`、ARMSX2、原生 Python、Clang、wasm-ld 和 Node。先按本地情况指定卡和镜像路径。下列命令使用新目录，`--write` 仅在两套记录和 C 复算都通过后写入新摘要。重查同一批本地原始记录时省略 `--write`。网页还会比对正篇两批的种子集合，若重新起档，需一起更新 RE1-U 的摘要。

~~~sh
D=docs/battle-wide-re1
R=work/re1
python3 "$D/seed_setup.py" "$R/v-pad-a"
python3 "$D/seed_setup.py" "$R/v-pad-b"
python3 "$D/capture_setup.py" "$R/v-a" "$R/re1v-full-b50" --mainline "$R/z-cold" --sp "$R/v-pad-a"
python3 "$D/capture_setup.py" "$R/v-b" "$R/re1v-full-b50" --mainline "$R/z-repeat" --sp "$R/v-pad-b"
python3 "$D/check_map_setup.py" "$R/v-a" "$R/v-b" "$R/re1v-full-b50" \
  --mainline "$R/z-cold" --mainline2 "$R/z-repeat" --sp "$R/v-pad-a" --sp2 "$R/v-pad-b" --write
python3 "$D/test_map_setup_traces.py" "$R/v-a"
python3 decomp/sp/progress.py
~~~

`teams` 按显示侧记录背景路径与机体。`turns` 每项的 `sources` 和 `split` 保存 [成员、模式、消耗、武器字段]，`hits` 和 `separate` 保存 [成员、伤害、标志、类别、费用、是否占位]。槽号从 0 开始。`counts` 只计准备区内的调用，未出现的函数按零次读取。仅提交摘要和复现工具，不提交原始追踪、内存、卡或即时档。
