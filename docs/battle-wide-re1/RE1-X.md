# RE1-X　从原盘战斗函数判断 16:9 的显示风险

[交互分析](../../decomp/sp/index.html#editions-wide) · [反编译完成度](../../decomp/sp/index.html#completion) · [三版修改位置](wide-sites.csv) · [轨道分组](wide-nodes.csv) · [切换清单](wide-switches.csv) · [ARMSX2 汇总](wide-routes.csv) · [切换前后坐标](wide-transitions.csv)

## 当前判断

[RE1-W](../../decomp/battle/choices/README.md) 界定的战斗准备、武器选择和播放代码在初版及 The Best 各有 507 个函数，在 SP 有 525 个。均已按各自日版原盘逐字节匹配。这些代码足以分析普通战斗的宽屏投影、分层、剔除、入场和切镜。进度分母不含全游戏、素材、脚本和实际画面验收。不能由本体完成度推断全部武器能在 16:9 正常显示。

[共享依赖](../../decomp/sp/index.html#completion-shared)指本体直接引用、在其他系统也有直接调用者的函数。静态扫描有初版 80 个、The Best 80 个、SP 81 个。按用途分组的绘制与变换为每版 24 个，含文字与上传。核对镜头四角时可优先看 [project_vector](../../decomp/sp/index.html#editions-service-project_vector)，复算旋转时可看 [sincos_xy](../../decomp/sp/index.html#editions-service-sincos_xy)。遇到哪一层输出不一致，就从该接口取输入和返回值，按需要继续反编译。声音和内存分配的总体匹配率不会直接回答画幅问题。

### 从症状回查

| 现象 | 已可追到的代码 | 还要确认的条件 |
| --- | --- | --- |
| 背景漏边、漏底、旋转缺角 | [measure_view](../../decomp/sp/matching/battle/view_bounds.c) 选镜头四角，[emit_mesh](../../decomp/sp/matching/battle/emit_mesh.c) 处理周期、剔除和分块 | 旋转后的四角、首尾采样和纹理是否有内容。仅放开剔除不会补长一行 |
| 机体提前入画、影子错位 | [tick_part](../../decomp/sp/matching/battle/part_nodes.c) 按节点顺序执行，[tick_child](../../decomp/sp/matching/battle/tick_child.c) 选择矩阵，[combine_matrix](../../decomp/sp/matching/battle/combine_matrix.c) 合成 | 局部位移、父链和场景变换、前后帧速度、子树实际绘制范围与遮挡 |
| 白闪、渐变、全屏特写和分屏 | [submit_bins](../../decomp/sp/matching/battle/submit.c) 分派，[emit_sprite](../../decomp/sp/matching/battle/emit_sprite.c) 给出四角、UV 与 GS 命令 | 原片裁切、混合与深度、内侧分隔和最终裁剪。人物缺失部分无法通过放宽视口还原 |
| 淡出、回图残留 | [battle_tick](../../decomp/sp/matching/battle/world.c) 与 [tick_fade](../../decomp/sp/matching/battle/fade.c) 管理战斗层，[退出追踪](RE1-U.md)定位时序 | 还需核对本体外 [HUD 提交](../../tools/widescreen/hud.S) 和 [显示输出](../../tools/widescreen/viewport.S) 的本场标记及最终合成 |

[三版核验程序](check_wide_sites.py) 按调用方、脚本类型、分支目标和延迟槽核对。v4 的 3 处、v16 的 4 处和 v21 的 3 处原盘战斗位置集中在 battle_tick、emit_mesh、tick_part、tick_child、emit_sprite。另有 2 处外层输出列在表末。v16 的 3 处、v21 的 1 处扩展区修改另计，目标是 v4 的新增代码。正篇只核对了对应位置，没有移植 v21。正篇 tick_child 长 3,972 字节，SP 长 3,932 字节。正篇机体与影子的父变换调用偏移为 +0x3A0、+0xAE0，SP 为 +0x398、+0xAB8。偏移分别相差 8、40 字节，不能用同一个地址差推算。

## 关键帧静态核验

使用 [RE1-S 的六种日版 SP 资源](RE1-S.md)。[扫描程序](check_wide_nodes.py) 复核每段原盘内容摘要，遍历所有动画块，排除镜头和根节点。用两档 Clang 构建的 C 读取器与独立解析器逐字节比对每次读取后的时间、游标和 52 字节图元。读取器保留没有更新的字段。单个关键帧掩码不能直接说明当前变换。

[child_pose](../../decomp/sp/matching/battle/ak.h) 读取输出图元 +30 的位 6，即动画节点 +430 的 0x40。置位时使用场景方向变换，否则使用父节点变换。[v16 的 project15](../battle-wide-sp-v16/sp.S) 只拦截机体、影子的父节点路径。它还会检查轨道头、索引、局部位置、父变换方向和阈值。v21 沿用这段代码。场景基准也会随镜头变化，不能仅据这一位判定屏幕固定图层。

| TWP 脚本里的轨道 | 机体 | 影子 | 解释 |
| --- | ---: | ---: | --- |
| 直接挂根，仅用父节点 | 11,417 | 11,931 | 可进入旧补偿的后续判定 |
| 直接挂根，仅用场景 | 86 | 50 | 全程绕过这处父变换补偿 |
| 直接挂根，基准切换 | 55 | 31 | 25 个 TWP 含 86 条切换轨道，全部被分组表直接引用 |
| 嵌套 | 3,663 | 2,144 | 父编号非零，补偿可能经上层传递 |
| 脚本指定参数 | 107 | 49 | 0x81 含位置数据，0x83 自带影子尺寸 |

合计 29,533 条，分布在 981 个 TWP，29,331 条被分组表直接引用。同一脚本可有多类轨道。按指定参数、父编号、有效槽位、基准选择依次分类。没有遇到无效槽位。另在 TRICMN 识别 216 条，不合并进 TWP 统计。这些数量均按脚本记录计，具体场景还可能不执行、重复执行或被遮挡。[v21 样本表](../battle-wide-sp-v21/weapons.csv) 的 82 / 1,242 仅指该阶段累计抽样过的可映射非空 TWP。后续普通鉴赏验证的载入及返回另计。

## ARMSX2 实测

从已有 SP v4 测试盘的四个简易鉴赏即时档分别运行 v4 和 v16 + v21。两组都开启宽屏。只在后者按既有方法将补丁装入本次运行的 EE 内存。使用 headless 软件渲染与隔离记忆卡。此处核对投影和分支，不取截图、不修改 ISO。前一轮试跑时 0249 到 +2,400 已不能和目标 TWP 全段相符，最终取两轮均可核对的固定窗口。

| 脚本 | 终点 | v21 首次节点相对 v4 | 配对更新 | 场景基准 | 直接改变 X | 场景原点位于侧区的次数 / 帧数 | 切换 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [0157 BIG·O](../../decomp/sp/index.html#editions-wide-157) | +1,950 | −2 | 3,849 | 118 | 38 | 22 / 22 | 4 |
| [0227 ν高达](../../decomp/sp/index.html#editions-wide-227) | +1,500 | +2 | 2,729 | 321 | 128 | 8 / 8 | 3 |
| [0245 尼尔瓦修](../../decomp/sp/index.html#editions-wide-245) | +2,450 | 0 | 5,208 | 2,415 | 515 | 46 / 42 | 1 |
| [0249 尼尔瓦修 spec2](../../decomp/sp/index.html#editions-wide-249) | +2,250 | 0 | 5,006 | 2,363 | 465 | 46 / 42 | 1 |
| 合计 | | | 16,792 | 5,217 | 1,146 | 122 / 114 | 9 |

1. [采集](capture_wide_routes.py) 在每次装入即时档时核对原版链接范围 171,844 字节。v4 RAM 与自身盘面一致，相比原盘在此范围内差 6 个指令字。v21 补丁核对写入前后字节和运行结束时的回读。从 Start 按键操作结束起计，+300 起每 150 帧及窗口终点对比完整 TWP 与原盘解码结果。tracedump 要求零丢失。
2. [复算](check_wide_routes.py) 检查每次调用、返回、对象地址、关键帧游标、当前 52 字节图元和位 6。两条分支在同一返回位置合流。v21 的父分支还在原矩阵合成后、补偿前单独取值。先用首个目标更新的时间差对齐，只比较共同时间窗。两组各有 16,798 次记录，各舍去尾部无对应的 6 次。配对要求每次的时间、调用地址、对象、脚本偏移、调用前 512 字节和未补偿的返回值全部相符。
3. 1,146 次直接修正都在机体父分支，当前节点只有 +176 的 X 改变，方向向外，单次不超过约 106.67。这里不包含之后对已经登记的影子、其子节点的写入或最终像素。场景分支不走此修正。用合成 X 减 2,048 得到相对中心的位置，严格满足 320 < |X| < 1,280 / 3 才计入新增侧区。4 次恰在原边界的记录排除。122 次对应 114 帧，仅为继续检查最终图元的候选。
4. 0245 的库 2、序列 5、节点 8 在脚本时间 180 从场景切回父基准。局部 X 从 24 变为 296，合成 X 从 48 变为 83.3784。局部跳动 272，实际合成只变约 35.38。单用局部坐标判断提前入场会产生误判。选中的四个脚本实际观察到四条切换轨道、九次切换，未覆盖其余轨道。
5. 使用相同即时档、按相同顺序重新冷启动 runner，两轮各八段运行，坐标摘要和两张结果表一致。未验证其他演出、所有分支、正篇移植画面、PCSX2 手测或真机。

## 复现

使用[本体重编](../../decomp/battle/choices/README.md#复现构建)产物，日版 SP 原盘、v4 测试盘、旧的四个即时档及独立记忆卡副本。脚本使用原生 Python、仓库资源解码器、Clang 和 GNU mipsel 工具。最后两条检查命令使用已有追踪和记录即可。重新生成 CSV 时给相应检查程序加 --write，并重新审阅内容及校验值。实际运行速度可能影响读盘等待。

~~~sh
D=docs/battle-wide-re1
R=work/re1
python3 "$D/check_wide_sites.py" "$R" "$R/re1w-b50" "$R/re1w-b52"
python3 "$D/check_wide_nodes.py"
for out in wide-x3 wide-x4
do
  python3 "$D/capture_wide_routes.py" "$R/$out" "$R/re1w-b50/sp/joined.elf" --only 249 157 227 245
  python3 "$D/check_wide_routes.py" "$R/$out" "$R/re1w-b50/sp/joined.elf"
done
python3 -m unittest discover -s "$D"
python3 decomp/sp/progress.py --check
~~~
