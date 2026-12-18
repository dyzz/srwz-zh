# SP 战斗宽屏 v21

[三列对比与连续帧](../../work/analysis/sp-gallery-bg-20261217/fx/p0/motion/cover/audit/v13/v15/engine17/v18/v19/v20/v21/index.html) · [脚本覆盖](weapons.csv) · [即时档](windows.csv) · [入场轨迹](transitions.csv)

网页、原始图和即时档保留在本机 work 目录。仅用于 SP v4 测试镜像的 RAM 实验。原画幅列来自同档关闭宽屏。未修改发行 ISO 或 PNACH。

## 范围

1,263 个 TWP 扣除空块 20、无映射 1、v20 已抽样 65，余 1,177 个。按对象尺寸、旋转和局部坐标突变筛查，短缝 843、斜角 315、入场 792，去重 1,042。risk.csv 含全库静态位置，按 weapons.csv 状态筛选。静态命中不代表屏幕上一定有缺陷。

选取 24 个脚本，17 个在 ARMSX2 简易鉴赏中与原始 TWP 字节完全匹配。累计抽样 82 个，仍有 1,160 个未实测。**TWP0201、0349、0471、0479、0650、0721、0878 受简易模式限制，后续用普通模式复测**，核对实际脚本后再计入覆盖。

## 改动和风险

- sp.S 的 layer21 按渐变朝向、遮罩覆盖、旋转顶点和射线方向延展外端，联动天空、下层亮边和黑场。没有按武器号或帧号分支。
- rig21 按特写对象形状处理人物边界。TWP0236 特写放大裁切，TWP0172 衣袖外展，需关注构图。保留 v20 机体与影子坐标。6 段两帧边缘轨迹对应晃动、遮挡或连续进出场，未证实孤立待机闪现。
- TWP0235 +1080 的特写与对话区叠放、TWP0172 +1440 的建筑和光束交叠仍需复核。TWP0171 +1434 的钻头随相机连续入画，宽屏更早可见。

## ARMSX2 实测

67 段各 24 帧，按 TWP 和帧号去重后 1,592 帧。软件渲染原图 640×448，直边、窄线、斜线阈值分别为 90、24、47，v20 → v21 分别为 427 → 22、75 → 24、232 → 15。三项均无新增越线帧。指标可重叠，也会检出正常线条。另有 Metal 4× 三列对照 54 组，网页等高还原画幅。

Finalseq.csv 中任意 RGB 通道变化超过 8 的有 732 帧，中央 x=80…559 有 660 帧，底部 y≥370 有 64 帧，集中在 0236 和 0172。controls.csv 的 345 个旧档有 20 个变化，17 个涉及中央，底部 0 个，未新增长直边命中。变化量无法直接判定误伤。未覆盖全部播放分支和普通关卡。

## 复现

从 srwz-zh 目录运行，依赖本地 SP v4 测试镜像、记忆卡、v16 基线、ARMSX2 和已有即时档。输出目录需为新路径。

```sh
D=docs/battle-wide-sp-v21
F=work/analysis/sp-gallery-bg-20261217/fx
Q=$F/p0/motion/cover/audit/v13/v15/engine17/v18/v19/v20/v21
python3 "$D/replay.py"
python3 "$D/replay.py" --state "$Q/states/664-1920.p2s" --advance 5 --frames 24 --out work/analysis/v21-example
python3 "$D/metrics.py" work/analysis/v21-example/frame-*.png
(cd "$F" && python3 ../../../../docs/battle-wide-sp-v21/scan.py /tmp/srwz-v21-scan)
```

本例推进 5 帧对应 +1912。单独截取 +1920 高清图时改用 --advance 13 --frames 1 --metal 及另一输出路径。swhash.csv 与 hqhash.csv 存放原始截图哈希。
