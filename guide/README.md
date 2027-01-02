# 流程与隐藏要素攻略

`srwz-z-flow-guide.html` 是面向玩家的离线单文件攻略，内嵌样式、脚本与全部正文，
不依赖网络资源；直接用浏览器打开即可。审阅站入口为
[单页攻略](https://srwz.dreamquest.club/guide/)，支持下载同一份 HTML 离线阅读。

攻略分三版，各自一个文件：`srwz-z-flow-guide.html`（简体）、`srwz-z-flow-guide-tw.html`（台湾繁体）、
`srwz-z-flow-guide-hk.html`（香港繁体），页头可以互相切换。三版是各自维护的静态文本，不做简繁转换：

- 人物、机体、关卡标题、胜败条件和游戏界面用语取各版自己的语料和术语表（`corpus/zh*`、`corpus/glossary*`；
  香港缺的文件按 `config/zh-hant/hk-uses-taiwan.json` 用台湾的）。
- 攻略正文在 `data/`（简体）、`data/zh-hant/`、`data/zh-hant-hk/`，三份结构必须一致，只有正文不同，`{{术语}}`
  占位和数字保持不变。页面框架用语在 `data/ui-strings.json`，以简体原文为键。
- `data/regional-sources.json` 记录繁体正文对应的简体文件哈希。简体正文改了，构建会报错，提示去改两份繁体；
  手工改完后运行 `python3 guide/build.py --accept-regional` 记录新哈希。

`data/` 保存隐藏要素、流程补充和资料表源数据。`build.py` 在构建时从当前关卡标题、
游戏 UI 语料、术语表和原盘 STAGE 脚本解析结果生成页面。人物、机体、武器和技能名
使用稳定术语 ID；稀有小队长能力用原界面偏移绑定当前译文。不要直接修改生成的 HTML。

流程卡按战斗资源分列前后半场。SR 切换时机在 `data/sr-triggers.json`，以各版共用的条件 ID 绑定三版手写说明。
SR 说明的三版人物、机体占位符按 ID 比对。同名驾驶员按游戏显示名编号区分，例如《交响诗篇》的蕾用 `display-name/pilot/0685/display`，雷·扎·巴雷尔用 `people/rey-za-burrel-short`。
54 场战斗有 59 次 SR 文本变化。第 36 话「恸哭的星空」还会在 SR 文本不变时切换胜利条件。
「无」表示当前阶段没有新的目标，不能据此判断是否得点。

复核时在 `stage-guide-manifest.json` 按资源号找到 `archive_index` 和 `sr_phases`。
原版 SLPS 在 `0x35A2F0` 用 `0x558815` 的阶段号索引 `0x5952C8` 指向的七字节记录，
前三字节为胜利条件槽，末字节为 SR 槽。构建时用 `srwz.stage_events` 遍历事件脚本，
记录 `0x58` 写阶段号的位置（`set_part_offsets` 是解压后资源内偏移），并检查各 SR 槽的说明覆盖。
触发文字来自对事件处理函数、标志位和脚本分支的静态判读，构建检查不验证文字语义或实机时序。
例如 `story/001` 的两个击坠事件分别置位 12、13，各自检查另一标志后才执行 `0x5480`；
`story/117` 击坠诗翅先进入阶段 5 时仍指向 SR 槽 0，击坠盖纳 B 进入阶段 3 或 4 才切到槽 1。
敌方阶段和区域事件另参照[白银之牙](https://gunlion2008.blog60.fc2.com/blog-entry-79.html)、
[Into the Nature](https://gunlion2008.blog60.fc2.com/blog-entry-64.html) 和
[遗产继承者](https://gamers-high.com/srwz/c_45.html)。
第 52 话 Gain Over 的三条 SR 文本按难度分列（[日文攻略的难度说明](https://gunlion2008.blog60.fc2.com/blog-entry-129.html)）。

在 `srwz-zh` 根目录运行：

```sh
python3 guide/build.py
python3 guide/build.py --check
python3 guide/test_build.py
```

生成器需要本地原盘提取资源 `work/disc/`，并输出 `stage-guide-manifest.json`，用于
记录输入哈希、107 个可玩标题的资源映射、36 项隐藏要素、术语来源和三版页面的哈希。Manifest 留在
开发侧；玩家只需 HTML。攻略生成与验证独立于游戏补丁和 ISO 构建。

审阅站的 `npm run guide:build` 重新生成三版攻略并复制到 `public/guide/`，`/guide/?lang=zh-hant` 打开对应版本，正式网站构建
会自动执行这一步。攻略 HTML 纳入 CDN 缓存差异清单，后续更新随网站部署一起发布。
章节和路线的技术映射保留在 `../docs/STAGE_ROUTE_MAP.md`。

### ZEUTH 路线计分核对

本篇原盘的 ZEUTH 计数器是 `0x9021`，结局计数器是 `0x9027`。
`test_zeuth_counter_writes_on_original_disc` 扫描解压后每个 STAGE 的 16 字节指令，核对加减分位置。
`max_gain` 表示一局按正常战斗流程可兼得的分值。共通步骤只存一份，显示时并入两位主角的时间线。
以下编号为归档索引，偏移相对解压后的块首。

- 太平洋第 16 话在块 29 的 `0x9610` 加 1。加利亚没有对应写入。
- 节子第 29、30 话分别在块 54、55。两话都以独立的关内标志 5、6 分派两次击坠事件，目标为 `0x19a` 和 `0x1a2`。块 54 还要求标志 `0x1b` 和 `0x1c` 分别成立。每个事件计 1 分后各自返回。
- 节子第 36 话块 66 的两次加分位于同一条件的不同分支。第 38 话块 69 在同一场剧情切换时检查两机状态，按通常先后击坠只计一个结果。
- 兰德第 29 话块 80 的 `0x9550` 是 ELSE。第 36 话块 95 的交战对话 `0x20` 在 `0x4450` 设置全局标志 `0x1a4`，在 `0xb260` 检查，与 `0xac10` 开始的击坠分支分开结算。
- 第 43 话前半块 105 的 `0x52f0` 判断回合数是否不超过 3。第 47 话块 110、111 先判定自选标志 `0x289`，再判定自动分路标志 `0x288`。
