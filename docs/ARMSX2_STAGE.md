# ARMSX2 按 STAGE 编号启动

从 srwz-zh 根目录运行。编号取自 DATA/STAGE.BIN，和画面话数、内部文件名分别计数。

```sh
python3 tools/armsx2_stage.py sp --list
python3 tools/armsx2_stage.py sp 18 21 --battle
python3 tools/armsx2_stage.py best 40 --battle
python3 tools/armsx2_stage.py original 7 111
python3 tools/armsx2_stage.py sp 56
```

默认使用 `build/iso/test/multilang-<版本>-release.iso`（`build_multilang.py --release-version` 的成品盘）和对应测试卡。可用 --iso 和 --card 指定路径。本篇要求读档菜单向上一次选中第 1 话通关后的中场档，SP 要求能按当前流程进入故事和挑战菜单。测试卡由 runner 复制，工具仅修改运行中的内存。默认使用软件渲染，--metal 使用 Metal 4×。

每次在 work/analysis/stage-launch 新建目录，也可以 --out 指定尚不存在的目录。每个编号从同一 selector.p2s 重来。程序比对两个关卡字段、解压数据头和内部文件名后保存 stage-NNN.json、截图和 .p2s。用相同 ISO 启动 armsx2_drive.py 后向它发送 load 加即时存档绝对路径即可继续。

--battle 只为 SP 018、021 和本篇 040 回放进战场的按键。其他关卡可用 --advance N 按住 R1 和圆圈推进 N 帧。两者都另存 -later.png 和 -later.p2s，画面进度需要看截图确认。开场存档保留。

本篇从中场改下一关编号。SP 临时改故事首关表或挑战首关表，确认后还原。023 至 029 借第一个故事入口，挑战借普通模式第一关入口。入口决定的解锁状态、路线、队伍、难度和剧情标记可能与正常流程不同。分支和后半段尤其要检查前置条件。载入成功只证明目标资源已进入内存。
