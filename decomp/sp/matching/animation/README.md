# RE1-T　日版 SP 战斗动画独立重编

[交互进度](../../index.html#animation) · [范围清单](layout.tsv) · [逐函数核对](baseline.tsv) · [新增调用点](calls.tsv) · [构建摘要](build.json) · [ARMSX2 记录](../../../../docs/battle-wide-re1/helpers.csv)

## 如何界定范围

沿用 [RE1-S 的 496 个核心函数](../battle/README.md#战斗动画的统计口径)。扫描日版 `SLPS_259.20` 主代码 [0x100000, 0x44FD30) 的 J 和 JAL。核心区有 225 处跳到 60 个外部目标，其中 8 个目标的全部 32 条直接引用来自核心区。逐一核对这 8 个目标的边界、调用方、行为和重定位。间接调用和数据引用不在这一筛选条件内，无法证明只有战斗动画会使用它们。

[独立构建](../animation_build.py) 只编译 221 个 C 单元。以 `battle_drive` 为链接入口，不含 166 个历史鉴赏基线函数。跨单元引用使用真实定义，外部导入按未定义符号筛选，不允许绝对地址遮盖本次重编的代码或数据。独立链接每个单元，再用 GNU ld 与 MWLDPS2 联合链接。产物用于校验，需要外部环境才能运行。

| 范围 | 函数 | 函数体 | 含对齐 |
| --- | ---: | ---: | ---: |
| 0x2E8CF0 至 0x30F180 之前的核心 | 496 | 153,776 | 156,816 |
| 加入首尾三个函数，0x2E89C0 至 0x30F1F0 之前 | 499 | 154,696 | 157,744 |
| 另外四段代码 | 5 | 1,408 | 1,408 |
| 独立重编的全部代码 | 504 | 156,104 | 159,152 |

第二行已含第一行。程序额外核对 21 组表数据的 1,316 字节，合计 160,468 字节。表数据和填充不计入函数体。499 个连续函数覆盖的单个代码段 SHA-256 是 `4b3433f81270a882be7b78b713313187b4b9c40efe626866beef362ecf930794`。5 个核心函数继续保留 EE / VU0 辅助代码，其余 499 个函数只用 C。以上均为日版 SP 的结果。

两套编译器 b50、b52 配套各自的 MWLDPS2，分别与 GNU ld 比较。编译使用 `-nostdinc -sdatathreshold 2 -O4,p`。两个版本的 GNU 产物彼此相同，MW 产物也彼此相同。此样本无法唯一确定开发时使用的编译器小版本。[重定位核验](../mwlink.py) 从每个输入目标文件的 REL 记录独立重算 138 个 R_MIPS_32、1,544 个 R_MIPS_26、1,028 对 HI16 / LO16 和 18 个 GPREL16。1,337 个直接转移指向构建内的函数，207 个指向 58 个外部地址。MWLDPS2 也将脚本导入标在 MAIN 段，需同时检查类型、大小、地址和符号名。仅在内存副本中改动每个函数、每段填充和每组数据的最后一个字节，504 + 367 + 21 项都精确定位到改动地址。

## 调用关系与语义更正

- [对象池](materialize_pool.c) 的 32 字节头包含两个哨兵、标签数组和空闲数量。标签宽 12 字节。调用点 0x2ED0C0、0x2ED0F0 和 0x2F52F0 分别提供 64、512 和 8 字节的对象步长，容量都是 1,280。
- [资源入口](animation_files.c) 在 256 字节栈缓冲内加上 `host:` 前缀。10 次文件编号解析及 14 次索引读取分别在系统启动和每场战斗准备时调用。
- [世界阶段 34](../battle/setup_actors.c) 遍历双方各八个成员。[预载](cache_unit_icon.c) 与 [查询](unit_icon.c) 共用 0x456700 的映射、0x61BFC0 开始的 256 项缓存。每项 10 字节，+4 是图标槽号。原推断名 `silence_actors`、`reset_voice`、`ActorInfo.voice` 更正为 `cache_actor_icons`、`cache_unit_icon`、`ActorInfo.unit_id`。0x307F30 函数仍归 RE1-D。单元、地址、长度、机器码与早期基线一致。为校正原型，`get_tile` 返回 int，`begin_portraits` 的数量参数为 int。重新编译历史联合构建，全部 193,873 个加载字节保持不变。调试名称变化使 ELF 整文件摘要发生变化，历史运行记录保留采集时的摘要。
- [头像读入](portrait_loader.c) 的两个计数器为尚未发出的请求数与尚未完成的复制数。一个缓冲区解码时可以向另一个缓冲区发起下一次请求。目标步长 0x4200，含 512 字节调色板及 64×64×4 字节图像。
- [命中反馈](hit_feedback.c) 在 [根节点命令 7](../battle/tick_root.c) 中受 `HitInfo.kind` 与 0x68B5B8 两项条件约束。后者正是 `active_battle.sequence_mode`，来源为上下文 +4288。详细设置的方块键切换行动最高位。0x4142B0 把该位写入六字节行动记录的末字节，0x4453B0 将它转成中间标志位 3，0x448930 的处理路径写到命中记录 +24。此链条可在下述对照档中按指针核验。

## ARMSX2 独立证据

使用[采集脚本](../../../../docs/battle-wide-re1/capture_helpers.py)从日版原盘冷启动，再从普通鉴赏即时档完整运行日版 3 场及 v4 8 场。SW 无画面采样，无 EE 写入，使用单独的记忆卡副本。启动与各即时档都先核对内存中的 160,468 字节。日版等于重编结果。v4 等于自己的盘面，与日版相比有 6 个指令字不同，都在 8 个新增函数之外。原盘运行与重新链接的 ELF 字节核验分开，未在模拟器中替换运行代码。

[检查程序](../../../../docs/battle-wide-re1/check_helpers.py) 将读到的对象和服务状态交给两种 Clang 优化等级构建的 [主机适配器](../tests/helper_replay.c)。只复算上述函数负责的步骤。文件系统、异步解码器及底层读写由已观察的值或测试替身提供。

- 日版启动读入 10 个分段索引，10 个文件编号为 18 至 27。每局再读取 4 个数据索引。
- 33 个池的 42,240 个节点均核对前驱、后继与载荷指针。阶段 34 访问 176 个成员，109 个负编号，缓存命中 55 次，补入 12 次。11,760 次图标查询均命中，其中日版 16 号机体占 240 次宽图标。全部比较 24 字节图标参数。
- 48 批共 178 张头像，732 次状态轮询。8 次战斗前的菜单请求按返回地址 0x1D7144 单列。常规档第 8,489 帧返回，宽图标档为 9,319 帧。
- 反馈对照通过手柄输入，仅改变设置快照首字节 0x20 → 0xA0。五个命中记录中有一个开启反馈。第 2,310 帧进入 0x18F930，参数为 (30, 0, 0, 0, 0, 0)，返回后四个强度字节为 (0, 255, 0, 255)。第 8,605 帧回到设置。检查的是参数写入，没有测量手柄振动。
- [反例测试](../../../../docs/battle-wide-re1/test_helper_traces.py) 分别篡改 20 个追踪字段的内存副本，全部按预期被拒绝。以上没有覆盖所有武器或像素输出。

## 复现

沿用[工具链说明](../README.md)和本机已有的日版 ISO 或从中读取的 `SLPS_259.20`。从实验工作树根目录运行。记录命令会更新本目录的核验摘要，采集需要新的输出目录。

```sh
M=decomp/sp/matching
D=docs/battle-wide-re1
R=work/re1
JP="../srwz-zh/build/iso/sources/Super Robot Taisen Z - Special Disc [J].iso"
python3 "$M/animation_build.py" --iso "$JP" --compiler b50 --out "$R/re1t-full-b50"
python3 "$M/animation_build.py" --elf "$R/sp.elf" --compiler b52 --out "$R/re1t-full-b52"
python3 "$M/animation_record.py" --elf "$R/sp.elf" --build "$R/re1t-full-b50" --repeat "$R/re1t-full-b52"
python3 decomp/sp/progress.py --check
python3 -m unittest discover -s "$M"
OUT="$R/re1t-replay"
ELF="$R/re1t-full-b50/joined.elf"
set -- boot jp jp_wide jp_feedback 201 349 471 479 601 650 721 878
python3 "$D/capture_helpers.py" "$OUT" "$ELF" --only "$@"
python3 "$D/check_helpers.py" "$OUT" "$ELF" "$OUT/helpers.csv" --only "$@"
python3 "$D/test_helper_traces.py" "$OUT"
```

正常鉴赏基础档、v4 的 8 份即时档、ISO 和加载卡路径见[采集入口](../../../../docs/battle-wide-re1/capture_helpers.py)及[公共设置](../../../../docs/battle-wide-re1/capture_menu.py)。`jp_wide` 和 `jp_feedback` 从基础档按键生成。即时档容器摘要与生成时间有关，复测时应逐项检查事件和状态结果。
