# 战斗动画：生成器、检查和数据表

引擎说明见 [BATTLE_WIDE_ENGINE](../BATTLE_WIDE_ENGINE.md)，16:9 的规则、打包和复现命令见 [16:9 战斗动画](../battle-wide-sp-v23/README.md)。这里只放程序和它们的数据，目录名沿用旧名，因为数据包记录了生成器的路径。

| 文件 | 用途 |
| --- | --- |
| `make_packs.py`、`bake_wide_*.py`、`wide_*.py`、`add_background_sky.py` | 生成 16:9 数据并打包 |
| `wide_cases.py`、`shots.txt`、`wide-strips.csv`、`*-pushes*.csv`、`cutin-sides.csv`、`wide-unseen.csv`、`wide-mainline.csv` | 按图点名的规则和生成器的输入。改了就要重新打包 |
| `scan_wide_*.py`、`push_wide_*.py`、`find_wide_unseen.py`、`match_mainline.py`、`write_wide_shots.py` | 算出上面的表 |
| `check_wide_discs.py`、`check_wide_picture.py`、`check_split_turns.py`、`check_wide_strips.py`、`check_wide_parked.py`、`probe_wide_check.py`、`find_wide_gaps.py`、`render_wide_*.py`、`test_wide_*.py` | 检查生成结果 |
| `script_assets.py`、`tbg.py`、`twptrace.py` | 读原盘的动画脚本和背景 |
| `capture_*.py`、`check_*.py`、`seed_*.py`、`test_*_traces.py` 和其余 csv | 反编译的运行对照，结果显示在[进度页](../../decomp/sp/index.html) |

```sh
cd docs/battle-wide-re1
python3 -B -m unittest test_receipts test_wide_rules test_wide_tracks test_wide_strips test_wide_nodes
```

## 从成品盘复查

以下命令在 `srwz-zh` 根目录执行。`DISCS` 放三个 `multilang-版本-release.iso` 和对应的 `.receipt.json`，`BASE` 放制作它们用的 `multilang-版本.iso`，`PACKS` 放对应的 `sp.pack`、`original.pack`、`best.pack`。目录和并发数可自行指定。

```sh
W=docs/battle-wide-re1
P=.venv/bin/python
OUT=work/widesim/recheck
mkdir -p "$OUT"
unset SRWZ_BAKED
"$P" "$W/check_wide_discs.py" "$DISCS" --base-dir "$BASE" --packages "$PACKS" \
    --all --workers 2 --reports "$OUT" --seen "$OUT/checked.json"
```

- 先从光盘读回程序、调用点、分段表、压缩数据和不同语言的共用资源。盘和包不一致时会指出第一个不符的成员，避免用本地新代码替旧盘作证。
- `--all` 在三版都选取全部 TWP、TCI。输出中的 `looked at` 是实际重算的数量。相同输入可以沿用缓存。最终判定会重读复核表，未复核的问题和已知故障都会使检查失败。
- `-picture.csv` 含正常画面在内的所有命中。`-strips.csv` 保留每一处可见短边、允许值、镜头、时钟和重复次数。仅当补图名称、所属成员、方向、子序列和父镜头的时钟、重复次序与差值都符合 `reviewed-strips.csv` 时才放行。连续区间每次将两个时钟各加一，父时钟重复则另记。单独运行 `check_wide_strips.py --strict` 可让已核对过的短边也报错。`-art.csv` 比较每个使用位置的原图和调色板。原图在接缝处不透明而补图用了半透明色时，`thin` 列记下行数并报错：颜色看着一样，叠在背景上会整片发暗（TCI 110 右肩、TWP 486 长发）。接缝两侧都不透明时，`step` 列记下两边纯色对不上的行数，`slit` 列记下夹着透明缝的行数，斜着穿过接缝的轮廓不计。逐帧看过、画面上看不出的写在脚本的 `SEEN` 表里并附理由，其余报错。`--pictures` 为每处报错存一张接缝最长时的画面，文件名含版本、成员、序列、时钟和坐标。画稿中没有写回游戏的重叠区单列，`check_wide_art.py --strict` 也检查这部分。

### 一拍露边和版本对照

设置 `REF` 为同一版本的对照盘。以下以 SP 为例。查本篇和 BEST 时把 `SRWZ_EDITION` 和两个路径一起换掉。省略 `--only` 可扫描所有成员。

```sh
export SRWZ_EDITION=sp SRWZ_DISC="$DISCS/multilang-sp-release.iso"
"$P" "$W/check_wide_reference.py" "$REF" --csv "$OUT/diff.csv" --only TWP:535 TWP:943
"$P" "$W/check_wide_pulses.py" --csv "$OUT/pulses.csv" --workers 2 --only TWP:535 TWP:943
"$P" "$W/review_wide_pulses.py" "$REF" "$OUT/pulses.csv" --csv "$OUT/review.csv" --images "$OUT/examples"
```

1. `check_wide_picture.py` 跟踪原来停在画外的图层，比较进入前后的速度，再隐去该层重画以确认露出的部分。一拍的 `leap` 需要在 `reviewed-edges.csv` 中精确匹配，不会由附近的火花代为放行。`check_wide_fragments.py` 另对已经修过的时间窗逐拍检查，包括 TWP 535、797、801、805、943。
2. `check_wide_reference.py` 在两个独立播放器里比较同一时刻的画面。脚本相同也会检查共用资源和纯色层的绘制宽度。发现差异时返回 1，便于与已验收盘做回归。与旧发行版比较时，修复本身也会产生差异。CSV 按连续区间列出变化，坐标和左右边、中央的像素数取自差异最大的一拍。
3. `check_wide_pulses.py` 逐拍看左右边缘，包括 TRI 三个位置和同一时钟的多次绘制。它找前后两拍恢复原状的局部闪烁，和入场检查互补。`review_wide_pulses.py` 依照实际播放顺序重放命中的三拍。局部完全相同记为 `same`，三拍颜色增量相同记为 `background`，其余记为 `changed`。可保存不同画面的前后三连图。这些结果供复核，光束、火花和冲击波也可能只出现一拍。

4. `check_wide_shake.py` 查地形随镜头晃动而滑动。16:9 看到地形边线之外时，会拉长紧挨边线的几行，拉多长随镜头变，镜头一抖这几行就跟着伸缩。游戏里的做法是晃动期间保持拉伸量，停稳 16 拍后再慢慢收回（每拍最多 2 个地图单位，差得多时提前开始），切镜头时重新开始（`emit_mesh_wide.c` 的 `hold`），这里查的是剩下的部分；`--raw` 按没有保持来算，可作对照。脚本取全部武器和 TRI 镜头的每个时钟，算出它们越过每条地形边线多少，再从来回晃动的镜头里各取幅度最大的一拍，在地图坐标上重画前后两拍来比。4:3 当时不露黑边的记为 `new` 并报错，本来就露黑边的记为 `disc`，只列出。
5. `check_wide_mixed.py` 回放三种不同武器的混编 TRI。每个 TRI 武器在三个位置各出场一次，每次搭档不同，成品盘和原盘同一时刻对比：4:3 以内要一致，4:3 边线上不能多出竖切口。三台各自单独也有的差别不算。它取样而不穷举全部搭配。

离线脚本画面用固定底色隔离图层。外部机体、地形、对白遮挡和隔行输出要结合相应专项检查和 ARMSX2 实播判断。补图还要对照同人物的其他镜头、原图边界、明暗和轮廓，不能凭命中数自动扩图。

### 遮罩透底、重复弯折、底色块和袖口

在上面同一套环境变量下运行。整盘判定已包括 `check_wide_regressions.py`。下面前三项用于寻找新问题，候选表本身不决定是否补图。

```sh
"$P" "$W/check_wide_extensions.py" --fills --held --csv "$OUT/extensions.csv"
"$P" "$W/check_wide_corners.py" --joins --csv "$OUT/corners.csv"
"$P" "$W/check_wide_masks.py" --csv "$OUT/masks.csv" --images "$OUT/masks"
"$P" "$W/check_wide_masks.py" --archive TWP --csv "$OUT/weapon-masks.csv"
"$P" "$W/check_wide_regressions.py" --workers 1 --csv "$OUT/regressions.csv"
```

- `extensions` 按投影后的角度和间距查找重复弯折，以及轮廓外大面积的纯色块。逐层隐去、重画，只有画面确实变化才记入表。加 `--fills` 可同时隐去同一父图层的所有底色片，加 `--held` 可查出越过遮挡物后重新出现的单列或单行延伸。大面积闪光、光束、速度线也会入表。
- `corners` 从贴图的透明拐角和不透明边界出发，按脚本翻转、缩放、旋转后检查实际断口。加 `--joins` 还检查补片接缝、窄条和渐变。对渐变会分别比对补片两侧和隐去补片后的亮度，避免把单根轮廓线当成渐变错位。
- `masks` 把同一姿态分别画在明暗底色上，找出边缘遮罩中能透过场景的小缺口。TCI 检查两侧全部姿态。TWP 先选出大面积图层伸入的边缘。两端有遮挡的发梢、头盔和飘带缝隙也会命中，需核对原图和前后拍。表内的 `pose` 从该文件开头计数，`clock` 是当前镜头的脚本时钟。
- `regressions` 将复现过的部位作为回归用例。用各版的成员号读盘，检查目标镜头和时钟确实执行。检测时区分父镜头时钟和子序列时钟。可用 `--only TWP:312 TCI:104` 单独查 SP 的手指网与遮罩。初版和 BEST 对应 `TWP:302 TCI:104`。缺失预期镜头同样报错。

修复前应在原故障帧复现，修复后对照完整时间线的 4∶3 输出，并检查 16∶9 改动范围。遮罩长度、颜色渐变、重叠顺序和轨迹问题优先修脚本。只有确认贴图本身缺少轮廓时，才用原图、同角色其他镜头和游戏内配色补足缺失区域。检查实际打包后的调色板和所有共用镜头。

### 宽屏接缝和原比例对照

以下命令在上面的 SP 环境运行。`REF` 指向对照盘，`PAIRS` 指向两次 ARMSX2 采集按脚本轨迹对齐后的场表。

```sh
"$P" "$W/check_wide_reference.py" "$REF" --standard --only TWP:659 TCI:162 --csv "$OUT/standard.csv"
"$P" "$W/check_wide_joints.py" --only TWP:659 TCI:162 --both --minimum 16 --csv "$OUT/joints.csv"
"$P" "$W/check_wide_joints.py" --only TWP:659 TCI:162 --both --roundoff --minimum 16 --csv "$OUT/roundoff.csv"
"$P" "$W/check_wide_samples.py" "$OUT/joints.csv" "$PAIRS" --image candidate --csv "$OUT/samples.csv"
"$P" "$W/check_wide_fields.py" "$PAIRS" --csv "$OUT/points.csv" --lines "$OUT/lines.csv" --strict
```

- `--standard` 对比两张盘的 4∶3 画面。排查只处理由 16∶9 扩展引入的问题。原比例已有的画面问题保持原样。
- `joints` 检查宽屏专用图层交界处的缺口，`--both` 同时检查重复绘制。加 `--reference "$REF"` 可筛出相对旧盘新出现或加重的候选。`--roundoff` 只报告临近坐标截断边界的额外候选，需和常规检查分开跑。对这份表也可用 `samples` 复核。
- 场表至少有 `archive,member,camera,clock,phase,reference,candidate` 七列。后两列为相对表格路径的未混场图片，尺寸为 640×224，或以重复行保存的 640×448。时钟重复时加 `pose` 区分。未采集和无法唯一匹配的样本应保留为未核对，使用 `--require-all` 可以让这两种情况返回失败。
- `fields` 独立对比前后两场的孤立亮暗点和细线。`--strict` 会因新增候选返回失败。速度线、火花和轮廓也可能触发，应查看原场和相邻拍，不能据此自动补图。

### 同批的宽屏演出和指令框

`SYMBOLS` 指向制作该盘时宽屏工作目录里的 `symbols.json`。以下检查直接读取盘内代码，执行部分需要 Unicorn。

```sh
"$P" tools/widescreen/check_events.py "$SRWZ_EDITION" "$SRWZ_DISC" "$SYMBOLS" \
    --replay --run-panel --art-csv "$OUT/gallery-$SRWZ_EDITION.csv"
```

- `check_events.py` 按简中、台繁、港繁分别应用盘上的语言补丁，读取字幕尺寸、时间、居中位置、奇偶场地址和演出表。`--run-panel` 执行 4∶3 和 16∶9 的精神指令框滑动、亮度和裁剪代码。`--replay` 还比对字幕程序、文字、逐场还原代码、BEST 的告白语音字幕和 SP 的剧情字幕，需安装 `mipsel-linux-gnu-` 工具链。
- `--art-csv` 自动开启 `--replay`。从各语言的 4∶3 数据重建宽屏演出，对照解压后的盘内数据。检查遮罩是否在新露出的区域停住或只闪一拍。对 19 张补图逐行核对存储方向、采样宽度、空行和原图改动。原图颜色只允许为腾出透明色而替换的调色板项发生 1 级以内的变化，透明度不得变。左右接缝的提示行需对照完整演出复核，斜面或发梢刚好在边界结束也会命中。
