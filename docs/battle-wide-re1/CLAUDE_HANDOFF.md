# 战斗动画反编译交接给 Claude

**目标是用字节匹配的反编译代码完善普通战斗 16:9 无边框显示。用户要求静态分析优先，停止全量逐帧检查。不要恢复扫描、移除暂停标记或启动模拟器跑批。** 扫描已停在 TWP0498 写完后，锁空闲。请先读 [RE1-Y 本轮证据与结论](RE1-Y.md)。本机使用 `/Users/nate/Super-Robot-Wars-Z/srwz-zh-battle-wide`。共享规则在实验仓库上一级 `../CLAUDE.md`。

**分支是 `experiment/battle-wide`。保持独立，不合入 `main`，不进入下个发行版。** 主工程与实验分支在不同 worktree。上次完成 RE1-X 的提交是 `78b2eecf`，离线分析工具和结果在它之后。仅检出旧远端分支可能缺少本地工作。

## 第一次接手

先读工作区上一级的 [CLAUDE.md](../../../CLAUDE.md)，再在实验仓库根目录进行只读检查。找不到私有数据时，下面的仓库检查和进度页仍能用，状态程序会列出缺少的本机材料。

~~~sh
git branch --show-current
git status -sb
git log -4 --oneline
/opt/homebrew/bin/python3 -B decomp/battle/offline/status.py
/opt/homebrew/bin/python3 -B decomp/sp/progress.py --check
/opt/homebrew/bin/python3 -B -m unittest discover -s decomp/sp/matching -p test_completion.py
~~~

- [三版函数与地址进度](../../decomp/sp/index.html#completion)能直接打开。点击数量可以查匹配、等价和未完成的函数。另看 [16:9 修改点](../../decomp/sp/index.html#editions-wide)。
- [本机实测对照页](../../work/widesim/site/index.html)可看 4:3、旧宽屏、离线、实测和误差分布。在完整工作区打开此页。只有 Git 数据时请先看[数值报告与复现方法](../battle-wide-offline/README.md)。
- `status.py` 不启动模拟器。它读取分支、计算锁、完成标记和最近导出的结果。**锁被占用时，先阅读和分析，勿同时再开扫描或写同一目录。** 日志可能停留在早先的等待行，锁和已完成的文件数更可靠。保留其他人的改动。

## 已经证明了多少

按一版内的 EE 入口去重。表中三个状态互斥。函数体不含对齐和表。按字节计算的口径见[完成度说明](../../decomp/battle/progress/README.md)。

| 日版范围 | 函数 | 字节匹配 | 等价 | 未完成 | 函数体字节 | 已匹配字节 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 初版本体 | 507 | 507 | 0 | 0 | 162,076 | 162,076 |
| The Best 本体 | 507 | 507 | 0 | 0 | 162,076 | 162,076 |
| SP 本体 | 525 | 525 | 0 | 0 | 164,316 | 164,316 |
| 初版共享 | 80 | 0 | 0 | 80 | 24,772 | 0 |
| The Best 共享 | 80 | 0 | 0 | 80 | 24,772 | 0 |
| SP 共享 | 81 | 3 | 0 | 78 | 25,120 | 624 |

本体为播放（初版和 The Best 各 486，SP 504）加准备及选择各 21。共享依赖是本体直接调用、同时也有本体以外调用方的一层目标，详见[入口长度与原盘摘要](../../decomp/battle/progress/shared.tsv)、[直接调用点](../../decomp/battle/choices/services.tsv)。这里未递归扩展到全游戏。较早的 RE1-B 菜单和启动路径 183 个函数同本体有重合，不能相加。SP 共享三个已匹配项是 `mark_text_dirty`、`play_demo_sound` 和 `bank_pending`。模拟服务、猜到用途和通过有限测试都不能记作等价或字节匹配。

| 要查什么 | 先读什么 |
| --- | --- |
| 可复现的原编译器选项、相同代码为何无法唯一指认版本 | [COMPILER.md](../../decomp/sp/matching/COMPILER.md)、[编译器摘要](../../decomp/sp/matching/toolchains.tsv) |
| SP 鉴赏、武器校验、开始和返回 | [RE1 菜单](README.md)、[字节匹配](../../decomp/sp/matching/README.md)、[0x431C80 状态分派](../../decomp/sp/matching/frame.c) |
| 战斗循环和地图交接 | [正篇播放](RE1-U.md)、[开战准备](RE1-V.md)、[准备源码](../../decomp/battle/setup/README.md)、[阵形和武器](RE1-W.md) |
| 三版联合链接和函数边界 | [RE1-W 源码、证据与重建步骤](../../decomp/battle/choices/README.md)、[SP 动画](../../decomp/sp/matching/animation)、[正篇](../../decomp/z/matching/README.md) |
| 宽屏投影、局部坐标与父矩阵切换 | [RE1-X](RE1-X.md)、[三版地址](wide-sites.csv)、[坐标切换记录](wide-transitions.csv) |
| 全库静态扫描：哪些图层在 16:9 露出切口，哪些镜头越过背景 | [RE1-Z](RE1-Z.md)、[按动画汇总](wide-scan-summary.csv)、[背景汇总](wide-backgrounds.csv) |
| 16:9 的游戏内代码和离线生成器 | [decomp/sp/wide](../../decomp/sp/wide/README.md)、[背景主机测试](../../decomp/sp/matching/test_mesh_wide.py) |
| v21 实验修补、旧截图和呈现问题 | [v21 说明](../battle-wide-sp-v21/README.md)、[补丁源码](../battle-wide-sp-v21/sp.S)、[同档回放](../battle-wide-sp-v21/replay.py) |
| 离线渲染与问题筛查 | [入口](../../decomp/battle/offline/run.py)、[构建](../../decomp/battle/offline/build.py)、[主机适配](../../decomp/battle/offline/sim.cpp)、[本地操作](../battle-wide-offline/README.md) |

### 如何复核反编译

先检查仓库中的账本和已有构建。使用 `work/re1/{original,best,sp}.elf`、`re1w-b50`、`re1w-b52` 及 `wide-x4` 本地材料，下面的命令不写表，也不启动 runner。

~~~sh
D=docs/battle-wide-re1
M=decomp/sp/matching
R=work/re1
# 使用本轮新建的两套输出。旧目录分别是 work/re1/re1w-b50 和 re1w-b52。
P=/opt/homebrew/bin/python3
"$P" -B "$D/check_wide_independent.py" "$R" "$R/re1y/b50" "$R/re1y/b52" --isos ../srwz-zh/build/iso/sources
"$P" -B "$D/check_wide_static.py" --cache work/widesim/v4media --states work/widesim
../srwz-zh/.venv/bin/python -B "$D/check_wide_pixels.py" work/widesim
/opt/homebrew/bin/python3 -B "$M/service_inventory.py" --elf-dir "$R" --check
/opt/homebrew/bin/python3 -B "$D/check_wide_sites.py" "$R" "$R/re1y/b50" "$R/re1y/b52"
/opt/homebrew/bin/python3 -B "$D/check_wide_routes.py" "$R/wide-x4" "$R/re1y/b50/sp/joined.elf"
~~~

如确需改匹配源码，用[RE1-W 的联合构建方法](../../decomp/battle/choices/README.md#复现构建)给 b50 和 b52 各用一个新的空输出目录，分别核对 GNU ld 和 MWLDPS2 的加载字节、表、重定位及反例。已验证的配置是 CodeWarrior PS2 3.0 build 50 或 build 52，常用 C 参数是 `-nostdinc -sdatathreshold 2 -O4,p -c`。局部 pragma、C++ 选项和指令顺序以代码及工具链记录为准。两套都能重现，不能认定原厂唯一版本。不要只为让统计好看而改 baseline、哈希或等价表。

## 读一帧的路线

1. 从 SP 武器映射 SIWP 找到 `TWP` 编号，结合机体、槽位、驾驶员和阵形确认实际输入。简易模式被拒有时要换普通模式。201、349、471、479、650、721、878 已作过[普通鉴赏实测](results.csv)。不要强行绕过原鉴赏校验。
2. `0x2E9670 phase_prepare` 处理 `0x5A2C30` 起的 4,296 字节战斗输入，`0x30E190` 作为准备后核对点。离线只选择目标攻击回合统计。记录 `0x2FF5B0` 的有序脚本偏移和时钟，必要时用相邻三次更新消除重复。绝对帧号和脚本时钟不同。
3. [tick_child](../../decomp/sp/matching/battle/tick_child.c) 经 [child_pose](../../decomp/sp/matching/battle/ak.h) 先做局部变换，再按图元标志选择父节点或场景定向矩阵。别只用脚本 X。合成 X 以 2048 为中心，横向新增区是 `320 < |X - 2048| < 1280/3`。位置仅用于提名候选。
4. 再看 [emit_mesh](../../decomp/sp/matching/battle/emit_mesh.c)、[emit_sprite](../../decomp/sp/matching/battle/emit_sprite.c) 和已提交的图元。机体问题应同时查影子、子节点、深度、白闪和上一场残留。比较移除目标子树前后的重绘结果，核对 4:3 是否也能看到一小部分。确认宽屏多露出后，再区分入场、离场、停留和运镜。
5. 原盘字节核验、离线模拟、ARMSX2 软件渲染、Metal、PCSX2 手测各自单列。现有离线器只针对 SP v4 鉴赏输入和实验修补，不能外推正篇移植、真实关卡或全剧情验收。按工作区规则用无头 ARMSX2，使用独立记忆卡副本，不复制 ISO。待验收的展示视频另用 Metal 4× 及以上。

## Claude 接手后优先做什么

16:9 绘制已用匹配源码写成 C 并在 SP 上跑过，说明和实测见 [v23](../battle-wide-sp-v23/README.md)，规则见 [decomp/sp/wide](../../decomp/sp/wide/README.md)，静态依据见 [RE1-Z](RE1-Z.md)。4:3 仍走原函数，逐像素不变。Codex 定稿（本机 `work/codex-handoff/final/decisions.csv`）里的取景、七处图层处理和背景 80 的天空都已写好。补丁 5,440 字节（2026-12-25 重构后），可用 61,980。

接下来由用户决定要不要进镜像。需要定代码位置、开关来源，并移植正篇两版：先按 [wide-sites.csv](wide-sites.csv) 的方法核对地址。

不要按武器编号写补丁。

仅当一个具体接口挡住判断时再继续反编译共享函数。v22、v23 都是 SP 的 RAM 实验，没有进入任何镜像或补丁包。保留本地数据和实验分支，不推送、不合并、不触碰发行目录。若只有源码，可先用进度检查、[结果表](wide-geometry.csv)和[旧图测量](wide-pixels.csv)。独立校验需要私有 ELF 和构建产物，脚本读取需要日版 SP，旧存档读取使用支持 Zstandard 的 Python 3.15。不要为缺少本机材料而自动启动采集。
