# RE1-W　普通战斗的阵形和武器选择

[三版构建](../../decomp/battle/choices/README.md) · [实战记录](choices.csv) · [同一攻击的三种阵形](../../decomp/sp/index.html#editions-setup-wide) · [TRI 攻击](../../decomp/sp/index.html#editions-setup-triple)

## ARMSX2 追踪和 C 复算

在[上一批 12 组](RE1-V.md)以外，用日版 SP 第 18 关做四组我方主动攻击。每组均从两次独立启动制备的即时档复现。使用原版盘和隔离卡，未在模拟器中替换代码或修改战斗数据。两轮都检查三版对应的整段构建结果，记录从战斗准备入口到首次战斗更新的路径。帧号从确认开始计算。未检验屏幕像素。

| 攻击 | 打开 / 战斗世界 / 首次更新 | 普通攻击方数 | 分屏攻击方数 | 受击记录的槽号与伤害 |
| --- | --- | ---: | ---: | --- |
| 三角阵形 | 53 / 79 / 80 | 1 | 0 | 0 → 2,040 |
| 集中阵形 | 53 / 79 / 80 | 1 | 2 | 0 → 1,795，0 → 610，0 → 417 |
| 广域阵形 | 53 / 79 / 80 | 1 | 2 | 2 → 1,632，0 → 1,109，1 → 607 |
| TRI 武器 | 50 / 76 / 77 | 3 | 0 | 0 → 1,610，1 → 805，2 → 805 |

前三组机体、驾驶员、主攻武器相同。集中阵形下，两名僚机攻击同一目标，广域阵形展开到三台机体。最后一组的三个武器字段依次为 2、1、2。三个攻击者进入同一组普通行动。这些伤害来自原机已结算的输入，用来检查播放数据的重建，未重算战斗伤害公式。

每轮 16 组共 648 次留作外部输入的调用。追踪进入全部 18 个准备函数和新增的 choose_form。四组反击共调用 choose_form 八次，每次检查第一个槽便命中。对每个经过的 weapon_available 和 TRI 的 secondary_form 核实槽位、返回、可用标志及停止条件。仅这些调用结果作为复算输入，不据此把共享函数标为已反编译。前一批 12 组的上下文、308 字节准备输出、时序、先后侧与原有记录一致。

[主机复算](../../decomp/sp/matching/setup_replay.py) 使用 wasm32 运行实际 C，-O0 / -O2 及两种堆初值分别核对全部输入。link_slot 和 list_variants 在本轮没有实战入口命中。独立的[合成测试](../../decomp/sp/matching/tests/setup_replay.cjs) 按版检查每个有效组的 65,536 个 16 位编号、扩展高位和无效组号，检查 21 个槽任选两个的 5,250 种优先级组合、提前停止及三个成员索引的六参数转发。[反例脚本](test_choice_traces.py) 在已核验的两份追踪副本中分别改变槽号、可用性、选择结果、返回地址、探测次数及调用方，12 项均被拒绝。

## 复现

沿用 [RE1-V 的卡与两套原始种子](RE1-V.md#复现)，先按[构建说明](../../decomp/battle/choices/README.md#复现构建)生成重编结果。使用 arm64 Python、ARMSX2、Clang、wasm-ld 和 Node。下面用本地记录的文件夹名。重新采集需要新目录。检查已有结果时只运行最后两条命令。仅当两批种子相符、复算无误且需要更新摘要时才给 check_map_setup.py 增加 --write。

~~~sh
D=docs/battle-wide-re1
R=work/re1
python3 "$D/seed_choices.py" "$R/re1w-forms"
python3 "$D/seed_choices.py" "$R/re1w-forms2"
python3 "$D/capture_setup.py" "$R/re1w-set" "$R/re1w-b50" --choices --player "$R/re1w-forms"
python3 "$D/capture_setup.py" "$R/re1w-set2" "$R/re1w-b50" --choices --player "$R/re1w-forms2" --mainline "$R/re1u-live" --sp "$R/re1v-seeds"
python3 "$D/check_map_setup.py" "$R/re1w-set" "$R/re1w-set2" "$R/re1w-b50" --choices --player "$R/re1w-forms" --player2 "$R/re1w-forms2"
python3 "$D/test_choice_traces.py" "$R/re1w-set"
~~~
