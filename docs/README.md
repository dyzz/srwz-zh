# 文档索引

只放最终结论：格式、引擎行为、规则和带理由的决定。过程、复测日志和交接写在提交说明或本机 `work/` 里。同一主题改原来那一篇，不另开带日期的新篇。

项目介绍、下载与源码构建见 [../README.md](../README.md)。

## 构建与工程

| 文档 | 内容 |
| --- | --- |
| [BUILD_EDITIONS.md](BUILD_EDITIONS.md) | 构建与发布：三版三语构建、缺字、发布步骤、复用与强制重建、目录 |
| [RUNTIME_TESTING.md](RUNTIME_TESTING.md) | 运行测试：无界面 ARMSX2 runner 的用法和证据范围 |
| [WRITEBACK_CONTRACT.md](WRITEBACK_CONTRACT.md) | 写回规则：前像、边界、指针、归档 |
| [SRWZ_COMPRESSION.md](SRWZ_COMPRESSION.md) | 压缩格式与预算 |
| [MULTILANG_DISC.md](MULTILANG_DISC.md) | 三合一光盘：布局、开机语言程序、标题设置面板、设置文件 |
| [VOLUME_SETTINGS.md](VOLUME_SETTINGS.md) | 语音、音效、BGM 音量设置：界面、接管的调用、存档位 |
| [TODO.md](TODO.md) | 待办 |

## 文字

| 文档 | 内容 |
| --- | --- |
| [TEXT_RENDERING.md](TEXT_RENDERING.md) | 文字绘制：字库、码位、文字引擎、三版地址、比例字距 |
| [TEXT_LAYOUT.md](TEXT_LAYOUT.md) | 各画面的行宽、行数、断行、缩进、标点规则和检查工具 |
| [VISIBLE_TEXT_ENCODING_RULES.md](VISIBLE_TEXT_ENCODING_RULES.md) | 英文、数字、标点、空格与控制码的编码规则 |
| [TEXT_CAPACITY_EXPANSION.md](TEXT_CAPACITY_EXPANSION.md) | 剧情和战斗文本超长时在原数据块内重排的规则 |
| [TRANSLATION_DECISIONS.md](TRANSLATION_DECISIONS.md) | 仍有效的译名与统一规则，改名时要同步的位置 |
| [STAGE_NAME_TABLES.md](STAGE_NAME_TABLES.md) | 关卡小队名表、集市广告、SP 小队名的格式与工具 |

## 贴图

| 文档 | 内容 |
| --- | --- |
| [TEXTURE_LOCALIZATION.md](TEXTURE_LOCALIZATION.md) | 贴图汉化：各文件现状、写回规则、格式，以及保留英文的标题 |
| [STAGE_TITLES.md](STAGE_TITLES.md) | 关卡标题：文本与贴图、排版和容量、用词规则 |
| [MAPMODEL_WORLD_MAP_TITLES.md](MAPMODEL_WORLD_MAP_TITLES.md) | 世界地图地名贴图与战场地形名 |
| [VT1_PORTRAITS.md](VT1_PORTRAITS.md) | 头像：加载链、映射表、追加规则 |
| [BATTLE_SPRITE_SEAMS.md](BATTLE_SPRITE_SEAMS.md) | 战斗精灵接缝：判定规则、已修项、候选表 |
| [HD_TEXTURE_PACK.md](HD_TEXTURE_PACK.md) | 高清材质包：PCSX2 新旧命名、矩形与指纹规则。用法见 [tools/hd_textures](../tools/hd_textures/README.md) |

## 关卡与战斗

| 文档 | 内容 |
| --- | --- |
| [STAGE_ROUTE_MAP.md](STAGE_ROUTE_MAP.md) | 章节顺序与路线图 |
| [STAGE_SCRIPTS.md](STAGE_SCRIPTS.md) | 关卡脚本：指令表、变量、出场组、地图对白、舞台物件 |
| [BATTLE_WIDE_ENGINE.md](BATTLE_WIDE_ENGINE.md) | 普通战斗引擎：脚本格式、绘制、地址 |
| [battle-wide-sp-v23/README.md](battle-wide-sp-v23/README.md) | 16:9 战斗动画：做法、写进镜像、验证与已知缺口 |
| [battle-wide-re1/README.md](battle-wide-re1/README.md) | 16:9 生成器、检查程序和数据表 |
| [BATTLE_SQUARE_SKIP.md](BATTLE_SQUARE_SKIP.md) | □ 跳过战斗动画 |
| [UI_INPUT.md](UI_INPUT.md) | 按键、说明层与内置金手指 |
| [LIBRARY_UNLOCK_TEST_CHEATS_20261106.md](LIBRARY_UNLOCK_TEST_CHEATS_20261106.md) | 图鉴与梗概全开金手指（测试用） |
| [MUSIC_REPLACEMENT.md](MUSIC_REPLACEMENT.md) | 音乐替换播放器、原版音乐格式 |

## Special Disc

| 文档 | 内容 |
| --- | --- |
| [SP_EVENT_GALLERY.md](SP_EVENT_GALLERY.md) | 名场面集：列表、操作、构建与作者工具、与本篇的差异 |
| [EVENT_SUBTITLES.md](EVENT_SUBTITLES.md) | 事件字幕：三版有声演出的文字字幕 |
| [special-disc/DATA_LINK_REWARD_MECHANISM_20260920.md](special-disc/DATA_LINK_REWARD_MECHANISM_20260920.md) | 数据链接奖励：默认发放两条路线、补丁位置、奖励表 |

## The Best 与缺陷

| 文档 | 内容 |
| --- | --- |
| [BEST_VERSION_GUIDE.md](BEST_VERSION_GUIDE.md) | 初版与 The Best 的差异（给玩家） |
| [BEST_DIFFERENCES.md](BEST_DIFFERENCES.md) | 初版与 The Best 的技术差异、存档兼容、BEST 版怎样构建 |
| [BUG_FIXES.md](BUG_FIXES.md) | 已修复的缺陷：现象、原因、修复位置 |

## 许可

| 文档 | 内容 |
| --- | --- |
| [LICENSE_SCOPE.md](LICENSE_SCOPE.md) | 许可范围 |
| [THIRD_PARTY_FONTS.md](THIRD_PARTY_FONTS.md) | 第三方字体 |

## 发布记录

发布工具会核对这些文件的哈希，或发布说明链接到它们，不能改名或修改。

- 发布说明：[v0.5.2.1](RELEASE_NOTES_V0.5.2.1.md) · [v0.5.2](RELEASE_NOTES_V0.5.2.md) · [v0.5.1](RELEASE_NOTES_V0.5.1.md) · [v0.5.0](RELEASE_NOTES_V0.5.0.md) · [v0.4.2](RELEASE_NOTES_V0.4.2.md) · [v0.4.1](RELEASE_NOTES_V0.4.1.md) · [v0.4.0](RELEASE_NOTES_V0.4.0.md) · [v0.3.0](RELEASE_NOTES_V0.3.0.md)
- 构建记录：[v0.5.1](RELEASE_BUILD_V0.5.1.md) · [v0.5.0](RELEASE_BUILD_V0.5.0.md) · [v0.4.2](RELEASE_BUILD_V0.4.2.md)
- v0.4.x 修复证据：[剧情流程黑屏](BEST_SCENARIO_CHART_FIX_20260909.md) · [第 47 话黑屏](BEST_STAGE47_BLACKSCREEN_CAUSE_20260917.md) · [Q&A 标点](QA_PUNCTUATION_FIX_20260909.md)
