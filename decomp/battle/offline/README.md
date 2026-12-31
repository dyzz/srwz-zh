# SP 离线对照留档

当前成品盘的 SP、初版与 BEST 用[独立离线重放](BAKED.md)。下面保留旧版 SP 数据的记录。

**扫描已在 TWP0498 完整写入后停止。保留 `work/widesim/pause-offline`，不续跑。** 现在的做法见 [16:9 说明](../../../docs/battle-wide-sp-v23/README.md)。用 `python3 -B decomp/battle/offline/status.py` 只读查看锁和本地存量。旧日志的等待提示不代表进程仍在。

[本机网页](../../../work/widesim/site/index.html)使用已有实测截图。私有目录没有进 Git，换机器后请先看数值表。[输入计划](inputs/plan.csv)覆盖 1,242 个有武器映射且非空的 TWP，936 个简易、303 个普通、3 个合成输入。3,268 条槽位对应 1,328 组绘制输出。主输入的离线战斗逻辑都走到结束，540 组有上下边检测记录，398 组完成 4:3 机体对照步骤和汇总，86 组额外输出未扫。顺序包含优先样本，不能按最后编号推算数量。缺少结果不代表画面正常。

- [像素结果](inputs/pixels.csv)按原始 640×448 的前 357 行、左右各 80 列比较 RGB 最大通道差不超过 8 的比例。SP v21 旧即时档续播约 99.65%，从头运行并对齐脚本时钟及已知奇偶场约 92.84%。对白区另计。
- [边线信号](inputs/production-summary.csv)在不预知奇偶场时，旧样本对齐 1,843 张，命中 54/84，漏 30，多报 16。这里对照的是图像检测信号。[时间容差](inputs/tolerance.csv)放宽一帧后命中 63，误报增至 59。不能用像素相似率代替检出率。
- [已有标注](inputs/diagnosis.csv)、[新增 21 处判读](inputs/observations.csv)、[机体子树移除](inputs/actors.csv)、[坐标对比](inputs/positions.csv)与[语音等待试验](inputs/voice.csv)各有独立口径。移除子树来自离线重绘，原始截图来自 ARMSX2 SW。选样偏向已知疑点，不能推广到全武器。
- 这里的脚本是实验记录，`inputs/` 是它们要读的旧补丁和样本表。`build.py` 对匹配源码做插桩，`sim.cpp`、`support.c`、`raster.hpp` 有主机替代实现，部分文字、上传、音频等待、深度与场合成受限。不要把它们算进原盘字节匹配。进度和图像回读均不需运行 `run.py`。
