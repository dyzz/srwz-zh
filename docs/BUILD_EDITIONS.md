# 构建与发布

`python3 tools/build_editions.py` 一次构建 Original（本篇）、The Best、SP 三版三合一盘。每张盘含简体、台湾繁体、香港繁体，标题画面可选。三版都内置方块键跳过战斗动画。三合一盘本身的结构见 [三合一光盘](MULTILANG_DISC.md)，画面验收见 [运行测试](RUNTIME_TESTING.md)。

## 准备

- macOS（构建依赖 `fcntl`、符号链接和 APFS 克隆）、Python 3、Git、CMake、Rust／Cargo、ImageMagick 7、Node.js、xdelta3。
- 语言工具要用装有 NumPy 和 Pillow 的 Python。顺序是 `SRWZ_LANGUAGE_PYTHON`、仓库的 `.venv/bin/python3`、当前解释器。
- 制作 CHD 时另需 chdman。
- 三份日文原盘放进 `build/iso/sources/`，`rom` 是指向它的相对链接。大小、SHA-256 和可执行文件身份锁在 `config/editions/<edition>/edition.json`。本篇原盘 `original.iso` 为 3,758,358,528 字节，SHA-256 `ddbedefc0061213c50928fb213a7fb277c0345f01dab7386adc0383638a78cd2`。
- SP 还需要 `config/editions/sp/inputs.json` 锁定的本地文件：基线差分、字体码表与组件、system 前像、本篇问答原始成员、图片字体、场景图和剧情绑定。它们不进 Git，只凭日文原盘不能重建。缺失或哈希变化时构建停止。

不要在旧汉化盘上重复打补丁。原盘、完整 ISO、CHD、存档和私有构建文件不进 Git，也不进发布包。

## 日常构建

```bash
python3 tools/build_editions.py --plan
python3 tools/build_editions.py
python3 tools/build_editions.py --editions original,best
python3 tools/build_editions.py --editions sp
python3 tools/build_editions.py --force-rebuild
python3 tools/build_editions.py --single-language
```

| 产物 | 路径 |
| --- | --- |
| 三合一盘 | `build/iso/test/multilang-{original,best,sp}.iso` 及同名 `.receipt.json` |
| 简体单语：本篇 | `build/iso/zh-release-original/current-original.iso` |
| 简体单语：The Best | `build/iso/zh-release-best/current-best.iso` |
| 简体单语：SP | `build/iso/special-disc/sp-current.iso`、`sp-current.json` |

- The Best 用同一批次的本篇作前端，单独构建时本篇是中间步骤。只构建 SP 时，本篇只编译供 SP 继承的成员。
- `--out-dir` 指定三合一盘的输出目录，须在 `build/iso/test` 下。`--candidate` 生成隔离的测试盘，不动生产输出。`--language zh-hant-tw|zh-hant-hk` 构建单个繁体版本。
- 开始时先跑 `tools/text_gates.py`（约 0.5 秒），把 SP 输入锁、三语关键词、共用系统台词和 SP 教程／问答排版的问题一次列全。
- 三语日志在 `build/multilang/logs/`。各版计时在批次 JSON 的 `timing` 和工作区的 `timing.json`。
- 独立复核一个批次：`python3 tools/verify_editions.py --manifest <批次 JSON>`。

### 缺字

语料出现新字而账本没有映射时，构建在画字前停止并列出字符。确认后追加，再重新构建：

```bash
python3 tools/update_zh_release_font_snapshot.py --apply
```

账本 `config/encoding/zh-release-font-assignments.json` 只追加，已有映射不重排。不能靠改写台词绕过缺字。

## 发布

```bash
python3 tools/build_editions.py --release-version <x.y.z>
python3 tools/freeze_release.py --multilang-dir build/iso/test --version <x.y.z>
python3 tools/build_release.py --config config/release/v<x.y.z>.json
python3 tools/build_release_chd.py --config config/release/v<x.y.z>.json
```

1. 先写好 `docs/RELEASE_NOTES_V<x.y.z>.md`，它的哈希会进入发布证据。发布后不能再改。
2. 发布构建依次做三语合盘、16:9 画面与战斗（[说明](battle-wide-sp-v23/README.md)）、内置音乐播放器，得到 `multilang-<edition>-release.iso`。战斗包与新盘或制作代码不符时先自动重做。中间的 `-wide.iso` 用完即删，只留回执。SP 三种语言另做独立回读，全部通过才生成成品。
3. 冻结器检查三种语言的批次、标题版本号、每步的输入输出身份，并在成品盘上重放港台补丁，读取三套可执行文件的跳过钩子。通过后写出 `build/iso/v<版本>/`、`manifests/releases/v<版本>/` 和 `config/release/v<版本>.json`（schema 7）。任一目标已存在则停止。
4. 每版一份 xdelta（`-e -9 -S djw -A -a`），写入 `build/release/v<版本>/`。每份都从对应日文原盘实际还原，核对大小和整盘哈希。发布目录只含补丁、说明、清单和校验值。
5. CHD 写入 `build/chd/v<版本>/`，以日文原盘为父盘，zlib，hunk 16,384 字节。`--no-verify` 只跳过解压比对，发布证明和跳过钩子仍会检查。

旧的 schema 1–6 配置仍可重新打包。SP 的旧版本需要首次冻结时留在本地的可执行文件和钢狮子动画槽数据。v0.4.2 是四份补丁，步骤见 [v0.4.2 记录](RELEASE_BUILD_V0.4.2.md)。

发布配置和 `manifests/releases/` 记着说明文档的路径和哈希，被引用的文档不能改名或修改。

## 数据来源

| 内容 | 位置 |
| --- | --- |
| 日文基准与三种译文 | `corpus/ja`、`corpus/zh`、`corpus/zh-hant`、`corpus/zh-hant-hk` |
| 术语 | `corpus/glossary*` |
| 地址、容量、字体、图集、写入规则 | `config/` |
| 本篇组件与 ISO | `config/full-story-components.json`、`config/iso/zh-release-current-build.json` |
| 当前盘路径 | `config/iso/current-isos.json`，身份读各版回执 |

`manifests/` 是构建结果，不能手改后反推构建。`work/` 和 `build/` 不能保存唯一的译文或配置。构建算出的哈希不写回输入配置，以免下一轮输入因上一轮产物而变化。

活动代码都在本仓库。`vendor/upstream-python/` 只留两份静态 JSON，构建不执行上游的 EXE／DLL。

## 构建过程

### 本篇

1. 核对原盘，取出成员，准备 Rust 编解码器、`mkps2iso` v1.1.1 和字体。
2. 生成 25 个成员，分三组，每个文件只属于一组：
   - `SLPS_258.87`、`DATA/VT1.BIN`；
   - `COMPDATA`、`NISVDATA`、`STAGE`、`MTV_PROS/PROP`、`HSFC/HB` 和三个 ZKAN 资料库；
   - `SRVC`、`OP0/1/2`、`MAPMODEL`、`KVMDATA/KVPDATA`、`VEFF2DX`。
3. 同一压缩流只解压一次，在同一工作区写完字体、文本和图片后只压缩一次。重复压缩会报错。
4. 按固定 LBA 封盘并回读全部内容。成员不能超过原扇区，后面的成员不能移动。
5. 加入事件字幕（[说明](EVENT_SUBTITLES.md)）。超出原位置的成员由 `tools/special_disc/iso_relocation.py` 追加到盘尾，同步 ISO9660 目录、两份卷描述符、`VMAP.DAT` 和 UDF。

回执中的 `base_output` 是第 4 步的盘，`output` 是最终盘，`event_subtitles` 把两者绑定。全内容回读对应 `base_output`。

The Best 的原生后端见 [BEST 版怎样构建](BEST_DIFFERENCES.md#best-版怎样构建)。它同样在最后加入事件字幕。

### SP

分 system、STAGE、SRVC、frame、image-labels 五组组件，再合成问答、地形、武器效果、机体名、标题和 [名场面集](SP_EVENT_GALLERY.md)。先写到日文原盘的基线上，再检查声明写入点以外的每个字节和全部成员。SP 专有条目不会被本篇问答覆盖。

SP 原盘路径统一读 `config/products/special-disc/disc-inventory.json` 的 `sp.path`。图片只写入冻结的索引数据，不在构建时重画。PNG 预览用 `python3 tools/special_disc/writeback/write_image_labels.py --previews`。

## 必须停止的情况

- 原盘、配置、来源哈希或写入前像不符。
- 未知 ID、缺字、无法编码的字符、控制码变化。
- 文本、图集、归档或压缩流超出容量。
- 指针、偏移表、成员顺序或 LBA 有未登记的变化。
- 未声明的字节有变化，或组件、ISO、补丁回读不一致。

写入规则见 [写回契约](WRITEBACK_CONTRACT.md)，压缩格式见 [SRWZ 压缩](SRWZ_COMPRESSION.md)。静态回读通过不等于画面通过。

## 复用与强制重建

输入相同且回执、ISO 都通过校验时直接复用当前盘（`verified_current_reuse`）。否则只重建受影响的部分。

- 输入快照只收构建真正读取的文件（`tools/srwz/release_inputs.py::is_build_input`）。改文档、写作辅助脚本和运行测试工具不会触发重建。
- 本篇从上一批次承接组件缓存。只有 `COMPONENT_BUILD_DEFINITION_ROOTS` 里的文件变化才拒绝承接。剧情按关卡重建，其他组件按各自读取的内容判断。
- 封盘用 `build_iso.py --incremental` 克隆上一张已验证的盘，只改变化的成员。条件不符时回到完整封盘。
- 文件哈希按设备、inode、大小和时间缓存在 `work/cache/file-identity.json`，同一文件只算一次。`SRWZ_REHASH=1` 停用这份缓存。
- 压缩结果按压缩器、参数和输入内容缓存在 `work/cache/compression`。更换压缩器会使整份缓存失效。
- SP 基线用 APFS 克隆原盘，再写入 64 KiB 粒度的差异文件 `work/build/special-disc/baselines/<name>.sparse.*`，整盘哈希须等于锁定值，不符时退回 xdelta。
- `--force-rebuild` 重做全部组件、原盘提取和回读，不信任批次前的文件身份。压缩缓存仍可命中，因为它按内容核对。

SP 按组件承接：

| 语料变化 | 重建 |
| --- | --- |
| SP 剧情、挑战台词、编队名，本篇剧情、说话人、条件语料 | STAGE |
| 战斗字幕 | SRVC |
| 本篇关卡名 | frame |
| SP system-text | system，其 STAGE 输出变化时加 STAGE |
| SP frame-text | system、STAGE、frame、image-labels |
| 其他语料 | 无 |

配置、基线、字体、共用编解码器或 SP 工具代码变化会重建全部五组。只被合成步骤读取的名场面集文件和字幕字体除外（`ASSEMBLY_ONLY`）。STAGE 整组重建，没有单关增量。每次都完整合成并独立回读。

SP 与本篇→The Best 并行，不共享可写文件。耗 CPU 的步骤由 `tools/srwz/parallel.py` 分到多个进程，结果与串行逐字节相同。

| 环境变量 | 作用 |
| --- | --- |
| `SRWZ_WORKERS` | 进程数，`1` 为串行 |
| `SRWZ_SP_OVERLAP=0` | SP 不与本篇重叠运行 |
| `SRWZ_NODE` | Node.js 路径 |
| `SRWZ_JS_LAYOUT_ONESHOT=1` | 每批排版单独启动 Node |
| `SRWZ_SP_STAGE_MEMO=0` | 不复用 SP 分步结果 |
| `SRWZ_SP_STAGE_VERIFY=1` | 重跑分步并与缓存比较 |

12 核机器上，三版三语发布构建有缓存时约 2.5 分钟，压缩缓存为空时约 5 分钟。

## 分步工具

只用于排错和资源维护：

```bash
python3 tools/verify_original_disc.py
python3 tools/bootstrap_mkps2iso.py
python3 tools/build_rust_compressor.py
python3 tools/fetch_zh_font.py
python3 tools/rebuild_zh_font.py --skip-fetch
python3 tools/build_iso.py --config config/iso/zh-release-current-build.json
python3 tools/verify_full_story_iso_content.py --force
python3 tools/build_text_update_iso.py --refresh-manifests
python3 tools/build_text_update_iso.py --refresh-manifests --release-proof
```

- 单独运行 `build_iso.py` 写到 `build/iso/zh-release-full-story/current-original.iso`，不影响统一入口的盘。
- `build_text_update_iso.py` 是只改文本时的本篇单盘入口。`--components-only` 不封盘，`--prepare-only` 只查前提，`--force-full` 重建图集，`--release-proof` 做完整回读和确定性复建。
- 有意改变生产输入后才用 `--refresh-*` 更新锁。

## 目录

```text
build/
  iso/sources/                    日文原盘，只读
  iso/test/                       三合一盘和测试盘
  iso/zh-release-*/、special-disc/  当前单语盘
  iso/v<版本>/                    冻结的发布盘，不改动
  iso/.tmp/baselines/             SP 基线临时盘，用完即删
  editions/<profile>/<run-key>/project/  每次构建的私有工作区
  multilang/logs/                 三语构建日志
  verification/                   验证用候选盘
  release/v<版本>/、chd/v<版本>/   发布包、CHD
work/
  build/shared/                   冻结的输入快照
  build/special-disc/             SP 组件与基线
  cache/                          文件身份、压缩和各步缓存
  disc/、font-source/、toolchain/  原盘成员、字体来源、工具链
  editions/<摘要>/                批次 JSON
  authoring/special-disc/         SP 图片底图和翻译中间稿
  saves/                          存档与记忆卡
  runtime/、analysis/、review/    运行记录、分析、审阅材料
```

- `work/authoring/special-disc/` 含用户底图，丢失后不能重新生成，不要当缓存清理。`work/saves/` 按来源分目录，不用同名文件覆盖。
- 测试和分析按路径引用已有 ISO，不复制到 `work/`。确实要留一份时用 `cp -c` 或 `srwz.release_inputs.copy_file`。
- 不要把项目副本放在 `work/build/` 下，会被当成输入扫描。
- 构建成功后，每版自动只留当前工作区和最近 2 个。手工清理用 `python3 tools/prune_edition_workspaces.py`，加 `--apply` 才删除。

SP 的源文件：

| 位置 | 内容 |
| --- | --- |
| `tools/special_disc/` | `writeback/` 写入，`event_gallery/` 名场面集，`images/` 图片制作，`export/`、`translation/`、`verification/` |
| `corpus/zh/special-disc/` | SP 译文 |
| `config/products/special-disc/` | 原盘成员、地址、名场面集、目录登记 `workspace.json` |
| `config/editorial/special-disc/` | 角色卡、术语、绑定补充 |
| `config/assets/special-disc/` | 冻结的图片输入 |

图片工具写到作者目录，构建只读 `config/assets/special-disc/`，并核对哈希。改图后要审图，再更新快照。`python3 tools/special_disc/check_workspace.py` 检查目录和图片锁。

## 全角词间空格

可见空格写 `0x8140`，不写 `0x20`。单个全角空格两侧都是启用比例字距的英文字母或数字时，按场景的 `space.advance` 推进：对白 5 像素、滚动文字 8、本篇梗概 4、人物图鉴 5、SP 梗概 4、词条列表 5。行首、行尾、中文之间和连续空格保持原宽，规则不跨换行和控制码。构建时的 JS 排版用同一规则。测试是 `tests/test_proportional_word_space.py` 和 `shared/text-layout/fullwidth-word-space.test.mjs`。
