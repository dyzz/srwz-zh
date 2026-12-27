# 名场面集

SP 特别剧场的“名场面集”横幅、22 行列表和播放程序。场景、内存布局和与本篇的差异见 [名场面集](../../../docs/SP_EVENT_GALLERY.md)，字幕见 [事件字幕](../../../docs/EVENT_SUBTITLES.md)，脚本指令见 [关卡脚本](../../../docs/STAGE_SCRIPTS.md)。

日常构建入口是 `python3 tools/build_editions.py --editions sp`。

| 文件 | 作用 |
| --- | --- |
| `apply.py` | 输入 `SLPS_259.20`、`AIDDATA.BIN`、`VEFF2DX.BIN`，输出加入名场面集的三个成员和回执 |
| `runtime.S`、`runtime.py` | 播放程序，场景表和脚本生成 |
| `fidelity.py` | 把配置里的 `fidelity` 时间线编成 SP 脚本 |
| `menu.py`、`banner.py`、`aid.py` | 列表、横幅、AIDDATA 写入 |
| `voices.py` | 补回特效 256 的语音 |
| `author_talk.py`、`author_voices.py`、`author_banner.py` | 重新生成对白、语音、横幅快照。构建不调用 |
| `transcribe.py`、`render_review.py` | 提取演出语音，生成听校页面 |
| `build.py` | 从已合成的 SP 镜像生成隔离的实验盘，不写生产路径 |

横幅只使用 `assets/manifest.json` 锁定的索引贴图和调色板，见 [素材说明](assets/README.md)。
