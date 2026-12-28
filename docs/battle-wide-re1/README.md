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
