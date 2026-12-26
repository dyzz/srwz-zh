# RE1-U　普通战斗的结束与回图

[交互时间轴](../../decomp/sp/index.html#editions-run) · [原盘字节级构建](../../decomp/z/matching/README.md) · [逐次更新记录](mainline.csv) · [采集](capture_mainline.py) · [复算](check_mainline.py)

日版初版与 The Best 各从自己的 CONTINUE 进入同一场普通战斗，关卡资源为 `stg_012.bin`，STAGE 字段为 (15,15)。从记忆卡启动，按键结束两次玩家阶段，打开演出并确认反击。模式 0，有进攻、反击两项行动。使用 ARMSX2 headless 的软件渲染和单独的记忆卡副本。没有修改 EE 内存、替换执行代码或用截图判断结束。

## 观察到的时序

帧号相对于确认反击，取 EE 在该次更新读到按键的帧号。初版和 The Best 均在第 53 帧打开动画，第 54 帧进入准备，分别从第 82、81 帧开始播放更新。每条路径都从同一版的同一个准备档重放，另从冷启动独立制档再采一遍。两轮的完整更新序列、时间与计数相同，容器和追踪摘要各自保留。按一轮计，共 16 条路径、13,012 次战斗更新、26,024 次场景分派。每条路径均在战斗层报告结束后 33 帧重新进入地图分支。

| 操作 | 第一次按键 | 初版结束 → 地图 | The Best 结束 → 地图 | 最后一次战斗层遮罩 |
| --- | ---: | ---: | ---: | --- |
| [完整播放](../../decomp/sp/index.html#editions-run-normal) | — | 1783 → 1816 | 1784 → 1817 | 128 |
| [按住 ○ 240 帧](../../decomp/sp/index.html#editions-run-circle) | 606 | 1571 → 1604 | 1572 → 1605 | 128 |
| [读入时按 ×](../../decomp/sp/index.html#editions-run-early) | 91 | 92 → 125 | 92 → 125 | 128，保留初始遮罩 |
| [淡入时按 ×](../../decomp/sp/index.html#editions-run-opening) | 138 | 139 → 172 | 139 → 172 | 未提交 |
| [等待图层时按 ×](../../decomp/sp/index.html#editions-run-waiting) | 559 | 567 → 600 | 568 → 601 | 128 |
| [交接时按 ×](../../decomp/sp/index.html#editions-run-adjacent) | 605 | 606 → 639 | 606 → 639 | 未提交 |
| [交接时晚一帧按 ×](../../decomp/sp/index.html#editions-run-cross) | 606 | 607 → 640 | 607 → 640 | 未提交 |
| [收尾时按 ×](../../decomp/sp/index.html#editions-run-closing) | 1760 | 1783 → 1816 | 1784 → 1817 | 128，未接受跳过 |

[驱动](../../decomp/z/matching/z_drive.c) 第一次调用准备世界，之后每次调用得到一个结果，直至报告结束并完成清理。应用分派观察到 `8 → 52 → 53 → 54 → 67 → 8`。在 0x142BF0 检查返回状态，0x142DB8 观察恢复的状态值 8，随后在分派器和 0x141B00 两处确认地图。区分了进入地图分支和画面已经恢复。这里只将外层状态机作为测量点。

[更新函数](../../decomp/sp/matching/battle/world.c) 的顺序解释了相邻帧的差异。

1. [按键读取](../../decomp/z/matching/z_playback.c) 决定退出请求与交替计时锁。播放期间持续按 ○ 会解除此锁。
2. [遮罩](../../decomp/sp/matching/battle/fade.c) 先计算当前透明度，正值按 128 倍量化并排入绘制队列，随后才根据锁推进计时。
3. 更新末尾检查退出标志。初次请求退出且还没全黑时，初版和 The Best 设置时长 1，SP 同一位置设置 15。后续是否可退取决于等待标志。第 559 帧按键后两版额外等待 7 和 8 次，观察到全黑提交。
4. 第 605 帧按键，两版最后一次更新分别停在 0/1 和 1/1。第 606 帧按键，两版互换。四次均没有提交新遮罩。**计时走满不能证明同帧已提交全黑。** 也不能据此推断外层最终合成画面有缺陷。

## 证据及复现

每条路径开始前和回图后分别在 EE 中对照联合构建的 158,204 字节。对两个版本分别从原盘解析世界、场景跳转表，核对 50 和 34 个编号对应的函数。逐次校验游标连续性、开场模式、播放控制、两层分派、遮罩、退出结果、清理次序和外层恢复。在主机用 [C 适配层](../../decomp/sp/matching/tests/mainline_replay.c) 以 `-O0` 和 `-O2` 复算播放模式、按键、计时与遮罩提交。其他次序和状态不变量由 Python 检查。两版各 28 个[变更追踪副本的反例](test_mainline_traces.py)都在预期位置被拒绝。此处是 ARMSX2 的单场反击路径证据，未覆盖所有武器、最终像素或手动实机运行。

`timeline` 每项为 [连续更新次数，世界指令，世界游标，第 1 层指令，第 2 层指令，等待，退出，已用计时，时长，提交透明度]。透明度 −1 表示该次更新未提交。每次更新的计时锁单独按顺序保存为字符串 `locks`。帧号等于 `first` 加从零开始的更新序号。汇总字段 `commands` 与 `scene_ops` 统计不同指令号。时间轴不保存原始游戏图像、内存或即时档。

先按[构建说明](../../decomp/z/matching/README.md#复现构建)取得 b50 产物。需要本地 ARMSX2、原盘、可继续到该场反击的记忆卡和原生 Python。路径默认值见采集脚本，必要时指定 `--card` 和 `--iso-dir`。从实验工作树根目录运行，采集使用新的目录。

~~~sh
D=docs/battle-wide-re1
R=work/re1
python3 "$D/capture_mainline.py" "$R/z-cold" "$R/z-b50"
python3 "$D/capture_mainline.py" "$R/z-reload" "$R/z-b50" --seed "$R/z-cold"
python3 "$D/capture_mainline.py" "$R/z-repeat" "$R/z-b50"
python3 "$D/check_mainline.py" "$R/z-reload" "$R/z-b50" "$R/z-reload/report.csv" \
  --seed "$R/z-cold" --repeat "$R/z-repeat"
python3 "$D/test_mainline_traces.py" "$R/z-reload"
~~~

`--repeat` 要求两轮的时序逐项一致。不同机器的读盘完成时刻可能有差异。若不一致，可分别输出单次结果，按进入播放的第一帧对齐检查。网站只载入保留两轮摘要并通过检查的记录。
