# 运行测试

用无界面的 ARMSX2 runner 自己验证画面和行为。LRPS2 只用来重现旧结果，或处理 runner 做不到的情况。

## Runner

runner 在本仓库旁的 `armsx2-runner`（分支 `srwz/test-runner`），程序是 `build/macos-runner/pcsx2-srwzrunner/pcsx2-srwzrunner`。缺少时运行其中的 `pcsx2-srwzrunner/build-macos.sh`。

脚本方式（`tools/` 在 Python 路径上）：

```python
from srwz.armsx2_runtime import Armsx2Session

with Armsx2Session(iso, card, outdir) as vm:
    vm.run(1800)
    vm.press("start")
    vm.shot("title")
```

交互方式：

```bash
python3 tools/armsx2_drive.py ISO CARD OUTDIR SOCK --renderer sw
python3 tools/armsx2_drive.py --help
```

| 命令 | 用途 |
| --- | --- |
| `run`、`press`、`hold`、`release` | 推进帧、按键 |
| `shot`、`vram PATH` | 截图、导出显存 |
| `mem`、`dump ADDR LEN PATH`、`poke` | 读写内存 |
| `watch`、`unwatch` | 监视内存 |
| `state`、`load NAME` | 即时存档 |
| `trace ADDR [REG:LEN\|@ADDR:LEN] [stack]`、`tracedump PATH` | EE 执行到地址时记录寄存器和内存 |
| `storewatch ADDR LEN [dma]` | 查谁写了这段内存 |
| `audio start`、`audio stop PATH`、`voices [all]` | 录音、查看 SPU2 声部 |
| `video start NAME`、`video stop`、`video status` | 录像 |
| `perf N` | 测速 |

- 默认软件渲染，结果逐像素稳定，适合回归。看最终效果或录演示用 `--renderer metal --upscale 4`。
- 即时存档是 ARMSX2 的 `.p2s`，LRPS2 的 `.sav` 不能用，两边的画面哈希也不能互比。
- 记忆卡每次复制到会话目录，源卡不会被写。
- 录像需要 PATH 中有 FFmpeg，画面出现后才能开始。录像时不能用 `load` 和音频命令，显示尺寸或刷新率变化会中止。退出前明确执行 `video stop`，才能看到编码错误。
- 连续推进约 11,500 帧而不截图，之后的截图可能全黑。长流程中途要截图。
- 查游戏实际画出的文字和坐标：用 `srwz.armsx2_text_probe.trace_commands(edition)` 设好 trace，`tracedump` 后运行 `python3 tools/armsx2_text_rows.py DUMP`。

ISO 直接按路径引用，不复制。

## 从指定关卡开始

```bash
python3 tools/armsx2_stage.py sp --list
python3 tools/armsx2_stage.py sp 18 21 --battle
python3 tools/armsx2_stage.py original 7 111
python3 tools/armsx2_stage.py best 40 --advance 600
```

编号是 `DATA/STAGE.BIN` 的序号，不是画面上的话数。默认用 `build/iso/test/multilang-<版本>-release.iso` 和对应测试卡，可用 `--iso`、`--card` 指定。

- 本篇和 The Best 的读档菜单要停在第 1 话通关后的中场档。SP 的卡要能进入故事和挑战菜单。
- 输出在 `work/analysis/stage-launch/` 的新目录，每关有 `stage-NNN.json`、截图和 `.p2s`。`--out` 要指定尚不存在的目录。
- `--battle` 只支持 SP 018、021 和本篇 040，回放进入战场的按键。其他关用 `--advance N` 按住 R1 和圆圈推进 N 帧。两者另存 `-later` 截图和存档，是否到达要看图。
- 本篇改写中场的下一关编号，SP 临时改首关表，确认后还原。解锁、路线、队伍、难度和剧情标记可能与正常流程不同，后半段和分支关卡尤其如此。载入成功只说明关卡资源进了内存。

## 结论的范围

| 层 | 能证明 | 不能证明 |
| --- | --- | --- |
| 组件与 ISO 回读 | 写入内容、指针、布局正确 | 游戏能走到那里 |
| 运行记录 | 这张 ISO 在这个存档上到达目标 | 其他路线和画面 |
| 截图核对 | 所示画面正确 | 没看到的画面 |

结果只属于所测 ISO 的哈希，不能沿用到后来的盘。记录 ISO、存档、路线、渲染器和截图。

## LRPS2

需要 Rosetta 下的 x86_64 Python 3.12 和 `libretro.py==0.8.3`。arm64 核心在 macOS 上启动时崩溃，程序因此拒绝运行。核心在 `work/runtime/lrps2/core-x86_64/pcsx2_libretro.dylib`，哈希锁在场景配置里。BIOS 放 `work/runtime/lrps2/system/pcsx2/bios/`。

```bash
python3 tools/run_lrps2_validation.py --list-sequences
arch -x86_64 <python3.12> tools/run_lrps2_validation.py --sequence library
arch -x86_64 <python3.12> tools/run_lrps2_validation.py --sequence title \
  --append-input-sequence config/runtime/examples/lrps2-custom-open-load.json
```

- 路线表是 `config/runtime/lrps2-common-sequences.json`，单独场景用 `--scenario`，两者不能同时使用。
- 换 ISO 时同时传 `--iso` 和 `--expected-iso-sha256`。固定记忆卡用 `--memory-card` 和 `--expected-memory-card-sha256`。
- 追加的按键 JSON 里，`after_frames` 从上一步结束算起，至少要有一次按键和一次截图。
- 只能输出到 `work/runtime/lrps2/`。
- 按键名写 PS2 名称，由程序转换：圆圈 = A，叉 = B，三角 = X，方块 = Y。
