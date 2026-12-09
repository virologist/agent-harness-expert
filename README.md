# Agent Harness 全流程研发专家团

> **版本**：v1.8.5（pytest 156/156 / evals 16/16 / validate 0 errors）
> **v1.8.5 变更**：唯一草稿源纪律（§3.1 唯一起点 + 9 成员下沉式条款 + 落点纪律）——每个项目/文件只有唯一权威源，默认「改它」而非「新建一个」；两例外（重大修改前的临时对照须收尾删除 / 管家节点明确指令）且例外须显式声明（默默新建即违规）。落点纪律：动手前先查明唯一权威源，不得在镜像/安装副本/运行时副本/cache 上直接改（2026-12-09 实测事故：改在非权威副本上，10 个角色文件全部命中但权威源 git status 干净、宿主加载的 cache 仍是旧内容 ⇒ 改动完全无效）。测试数不变（156/156），纯治理条款增量。
> **v1.8.4 变更**：SUG-1/SUG-2 求值位族谱扩围——`_union_expression_hits` 从「赋值族谱」扩到「求值期炸点全覆盖」（两道闸：可求值上下文白名单位置闸 + `_is_typeish` 类型性闸），堵住默认参数位/装饰器实参位/AugAssign/return/调用实参位/容器元素/下标切片/比较/f-string（含 format_spec）等导入期漏报位；await/lambda 体/yield 延迟求值位如实声明不覆盖。文案双道分流互为禁令。测试 134→156（+22）。P3 独立复验四态通过（阻断0/缺陷0/建议3）
> **v1.8.2 变更**：修复 state_io 旧 schema 崩溃与并发写数据丢失；修 7 项可靠性缺陷（表头缺失 fail-closed、JSON 损坏告警、--force 断点保护、非原子写、LibreOffice 静默吞异常）；wiki 根防污染护栏接入团队模板；确定性路径选路替代 find|head；版本号与 9 成员/114 测试内容对齐；补修 promote() 写回保真度（表前空行不丢、末尾换行按原样保留）+ 4 条回归测试
> **EVAL 口径**：最新结果 = `evals/results/1.8.5.json`（16/16 PASS、total_questions=43）；有效历史结果（1.6.x / 1.7.x / 1.8.0~1.8.4，含原 1.8.1/1.8.2）统一归档于 `evals/results/archive/`，**勿作为当前口径引用**；旧版误用 `v` 前缀落盘的 `v1.8.0.json` / `v1.8.1.json`（total_questions=0 废弃口径）已于 2026-12-04 清理，CI 现在禁止任何新增 `results/vX.Y.Z.json`
> **v1.8.1 变更（历史）**：恢复包根 `settings.json`（官方校验 1 error → 0 error）+ wiki lint 空目录明确报错。`settings.json` 属**发布源资产**：随 CANON 一起打包以过官方校验，但运行时从不读取（见下方「发布源纪律」）——历史口径与「缺失不视为错误」并不矛盾
> **版本可追溯性（tag ↔ 内容）**：tag `v1.8.1`（commit `16ad92a`）对应**旧内容**——5 成员（lead + 4）/ 89 测试；tag `v1.8.2`（commit `f64c5b8`）对应 **10 成员（lead + 9）/ 110 测试**；当前工作区（`master` @ `a464f3a`）为 **10 成员（lead + 9）/ 114 测试**（同属 v1.8.2 发布线的补修：promote() 写回保真度 + 4 条回归测试，未另开 tag）。**不要按 v1.8.1 还原成员结构**（会退回 5 人团队）
> **三源部署**：my-experts HEAD + GitHub push + OneDrive 镜像——**v1.8.2 发布线三源均已同步并通过 114/114**（my-experts CANON @ `a464f3a` / experts INSTALL 运行时副本 / OneDrive MIRROR）；GitHub Release `v1.8.2` 已发布（tar.gz + zip 资产）
> **v1.1 报告 29 项短板 100% 处置**——含跳过 2 项的转化落地
> **跨包元教训**：9 条 ML-1 ~ ML-9 见 `evals/META_LESSONS.md`

把用户的一个想法、或某个领域的最新研究，编排成**可落地的 agent**。基于通用框架 **H=(E,T,C,S,L,V)+P**（Harness = 六层功能 + 架构范式 P；层定义详解见包内 `skills/agent-harness-architect/references/h-framework.md`），由主理人编排九名专职成员协作完成，并沉淀进自进化知识底座。

## 类型

Team 型（多角色协作团队）

## 三道门禁

- **pytest**：156/156 通过（v1.8.3 收尾修正轮 +15：A-1/A-2/A-3 回归测试；S-1 walrus 纳入 +5；SUG-1/SUG-2 求值位族谱扩围纳入 +22）
- **evals benchmark**：16/16 PASS（7 fixtures + 6 generated + 3 real samples）
- **validate_expert**：0 errors（v1.5.2 baseline 3 errors）

> **validate_expert 本地复现边界（D-07）**：`python3 scripts/validate_expert.py` 是**本地复现载体（local reproduction）**，**非 WorkBuddy 平台官方 `validate_expert`**；它仅做可静态判定的确定性结构校验（必需文件 / plugin.json schema / 团队结构 / README 口径行 / 版本一致性），错误信息以 `[local]` 前缀标识。两者口径对齐但**不等价**，平台官方结果**以平台为准**。本载体在 v1.8.3 应为 0 errors，与上面口径行一致。
>
> **门禁固化（D-06）**：`make gate` 跑 4 道门禁；`make py39-smoke` 跑 F-03 Python 3.9 实测（uv 3.9.23，失败不可信、绝不回退系统 3.9.6）；`make sync-check` 跑三源同步后校验（P4 runbook 最后一步，可设 `AHE_MIRROR`/`AHE_EXPERT` 覆盖路径）。CI 见 `.github/workflows/ci.yml`（矩阵含 3.9、fail-fast=false）。

## 门禁使用

```bash
# 跑全部 pytest
python3 -m pytest tests/ -q

# 跑 evals benchmark（门禁）
# 注意：--version 用**不带 v 前缀**的版本号（如 1.8.5），落盘即 results/1.8.5.json
# 若误用 v 前缀，会生成 results/vX.Y.Z.json（废弃口径，CI 会报红）；历史结果在 results/archive/
python3 evals/run_benchmark.py --version 1.8.5

# 重生成 6 个 generated 样本（关键词与门禁同源）
python3 evals/generate_samples.py

# validate_expert 本地复现载体（0 errors）
python3 scripts/validate_expert.py

# F-03：uv 3.9.23 实测（全量测试计数 + 16/16，主口径判据；计数由脚本动态解析）
python3 scripts/run_py39_smoke.py

# 三源同步一致性（P4 runbook 最后一步）/ 四道门禁一键
make sync-check
make gate
```

## 跨包元教训（9 条）

详见 `evals/META_LESSONS.md`——9 条 ML 跨包可复用教训，评审任何 Team 型专家包时引用。

## 关键 commit 索引

| 范围 | commit | 摘要 |
|---|---|---|
| 规范 | `6052a9e` | profession 对齐（agent 名由 `.codebuddy-plugin/plugin.json` 的 `agentName`/`agents[]` 解析，不依赖 `settings.json`） |
| 门禁 | `98887be` / `de246e2` | 退出码反转 + 43 问覆盖 + 加固 |
| 门禁 | `e00d920` | MUST_ANSWER 限域到 §4.1-§4.6 |
| 协作 | `79def5c` | 撞限协议下沉四成员 |
| 协作 | `8a6e81c` | 回传信封 schema 化 |
| 状态 | `c562da3` | 断点状态机显式化 |
| 工具 | `2a58eed` | Mode 2 告警落 `<项目>/.harness-kb/mode2-log.md` |
| 真实样本 | `aca043f` | viral-evo-lab P4_monitoring_design.md（127 行真实设计） |
| 路线图 | `361e738` / `aca043f` | v1.6.0 + v1.7.1 |
| 多模板 | `eb50394` | v1.7.2：check_design_doc 加 --template 参数（harness / problem-solution） |
| 自进化 | `b015671` / `26a936a` | v1.8：promoted 规则晋升机制（复现数 ≥2 自动晋升 + demote 防护） |
| 可靠性 | `v1.8.2`（本批） | 修 state_io 旧 schema 崩溃与并发写丢失 + 7 项可靠性缺陷；wiki 护栏接线 + 确定性路径选路；`parse_raw` 输出改原子写；9 成员入编并打 tag v1.8.2（110 测试）；后续补修 promote() 写回保真度 → 114 测试 |

## 团队成员

主理人（team-lead，编排指挥）+ 九名专职成员：研究员（P0 检索整理，只读不写 wiki）、架构师（P1 六层设计）、编码工程师（P2 落地代码）、可靠性工程师（P2.5 常驻，运行期稳定性）、测试工程师（P3 独立对抗验证）、一致性审计员（P3.5/发布前静态对账）、验收评审员（P3 终审/P4 语义与价值裁决准备）、发布运维工程师（P4 发布链与多副本同步）、知识策展人（各阶段收尾 wiki 语义审计，只读不写 wiki）。完整名单与头像见 `.codebuddy-plugin/plugin.json` 的 `agents`。

## 功能

**入口分流（三型）**：主理人先判型再开工——
- **轻量型**（无架构决策的单模块任务）：快速通道，只派编码 + 测试两名成员，跳过研究/设计与 wiki 编译，确认门只停一次；
- **想法型**：直接进 P1；
- **研究型**：从 P0 开始走全流程。

全流程四阶段，每阶段收尾由主理人增量编译进知识底座：

- **P0 研究**（可选）：`agentic-ai-research` 检索顶会顶刊的 Agentic AI 最新成果，产出研究简报。
- **P1 设计**：`agent-harness-architect` 澄清需求 → H+P 六层设计 → 可直接编码的设计文档。
- **P2 编码**：`coding-prompt` 按设计落地代码，主动监测假完成/范围蔓延。
- **P3 测试**：`coding-prompt` 独立验证 + 交付检查，产出测试报告（含**必跑命令清单**与 **SDK 确定性校验清单**，交付物使用 CodeBuddy Agent SDK 时逐条必检）。
- **P4 交付引导**：主理人判定交付形态，给出发布路径（`sites` / `cloud-service` / 运行说明），经同意后代为执行——打通「能跑」到「能上线」的最后一公里。
- **知识底座**：`wiki-creator` 作为唯一底座，零向量、零 chunk、单页为知识单元、两级索引，随项目自进化（轻量型任务跳过编译）。每次增量编译后由知识策展人做语义级质量审计（矛盾/陈旧/不对题引用；轻量型跳过）。

核心特征：**三件事分工宪法**（语义给 LLM、计算给确定性脚本、判断审核给管家节点/人）；**确认门分级**（全流程默认停两次：设计确认 + 交付终审；轻量型停一次；可按用户要求逐阶段确认或一路到底）；**包内知识只读、增量写项目内**（架构知识进 `.wiki-creator/`、编码经验进 `.harness-kb/`，包升级不丢沉淀）；wiki 脚本显式 `--root` 禁用自动探测，杜绝跨专家共用全局根。

> 团队本身就是 H 框架的「活体示范」：主理人编排 = E 层，成员各绑技能 = T 层，成员隔离 = C 层，知识底座 = S 层，管家节点确认门 = L 层，测试独立验证 = V 层。

## 使用示例

- 帮我把一个想法做成可落地的 agent
- 帮我设计一个 Agent Harness 架构
- 调研 Agentic AI 最新进展并整理研究简报

## 头像

团队与成员头像位于 `avatars/` 目录。如需替换为自定义头像，要求：PNG/JPG、512×512 px、单张 ≤ 500KB。

## 安装

在 WorkBuddy 中通过**专家中心导入本 zip** 安装；或手动将解包后的 `agent-harness-expert/` 目录放到专家插件目录（如 `~/.workbuddy/plugins/marketplaces/my-experts/plugins/`）后，按平台流程注册使其可见。

## 打包分享

> **发布源纪律（D1）**：**发布源 = CANON**（`~/.workbuddy/plugins/marketplaces/my-experts/plugins/agent-harness-expert`，git 权威源），**禁止从 EXPERT_DIR**（`~/.workbuddy/plugins/marketplaces/experts/plugins/agent-harness-expert`，宿主运行时副本）打包。宿主会按私有规则过滤 `settings.json` 等文件、并随时间覆盖运行时副本；从 EXPERT_DIR 打包会丢失发布资产、导致官方校验回到 1 error。所有源码/文档改动先落 CANON，验证通过后逐文件同步到 EXPERT_DIR（`settings.json` / `.downloaded_at` 不同步）。
>
> **`settings.json` 缺失不视为错误（F-05 明文）**：该文件属**发布源资产**——随 CANON 一起打包以过官方校验，但**程序运行不依赖该文件**（agent 名由 `.codebuddy-plugin/plugin.json` 的 `agentName` / `agents[]` + 各成员 frontmatter 解析，运行时不读 `settings.json`）。宿主按私有规则过滤该文件、运行期缺失由宿主管理，属**合法态**。**不要反复手工补写 EXPERT_DIR**——宿主同步会覆盖它，手工补写既无效又制造双副本漂移。

将 **CANON** 的 `agent-harness-expert/` 目录整体压缩为 zip（排除 `.DS_Store`、`__MACOSX/`）：

```bash
zip -r agent-harness-expert.zip agent-harness-expert -x "*.DS_Store" -x "__MACOSX*"
```

## 推送到远端

> **为什么走 SSH**：本仓库含 `.github/workflows/ci.yml`，而 GitHub 对「含 workflow 文件的提交」有额外权限要求——**在当前 token 下**，用 HTTPS 推送会被拒绝。当前 `gh auth status` 的 token scopes 是 `'gist', 'read:org', 'repo'`——**不含 `workflow`**，这就是被拒的原因；补上该 scope 后 HTTPS 同样可用（见下方备选路径）。日常推送因此一律走**同一仓库的 SSH URL 显式推送**：不改 `origin`、推 master **不需要 `--force`**、不动任何现有配置。

被拒时的报错**关键片段**（折行与措辞随 git / GitHub 版本略有差异，核心是末尾那半句）：

```text
! [remote rejected] master -> master (refusing to allow an OAuth App to
create or update workflow `.github/workflows/ci.yml` without 'workflow' scope)
```

**先自检 SSH 连通性**（避免第一次推就卡在密钥上）：

```bash
ssh -T git@github.com   # 期望：Hi <用户名>! You've successfully authenticated...
```

**打 tag——发版 tag 必须是 annotated**：

```bash
git tag -a v1.9.0 -m "v1.9.0: <一句话说明>"
```

> **为什么必须 `-a`**：annotated tag 携带**打 tag 者、时间与说明**，可被审计、也是 Release 的依据；且只有 annotated tag 才会在 `ls-remote` 里多出一行 `^{}` 解引用。`git tag <name>`（lightweight）不带这些元信息，只适合本地临时标记，**不得用于发版**。

**推 master 与 tag**（真实仓库 URL，可直接复制执行）：

```bash
# 推 master：无需 --force
git push git@github.com:virologist/agent-harness-expert.git master

# 推 tag：首次推送无需 --force
git push git@github.com:virologist/agent-harness-expert.git refs/tags/v1.9.0

# tag 被移动后重推：仅在此情形容忍 --force（红线见下）
git push --force git@github.com:virologist/agent-harness-expert.git refs/tags/v1.9.0
```

> **移 tag 的红线——三条必须同时满足才允许 `--force`**：
> ① 是**自己刚打**的版本 tag；
> ② 该 tag **尚未被任何人下载或引用**；
> ③ **一次只 force 一个 ref**，且必须写全名 `refs/tags/<具体名>`——**禁止**让 `--force` 作用到多个 ref、**禁止** `--mirror`（它会把本地全部 ref 镜像到远端，连远端多余的 ref 一并删除）。
>
> 原因：tag 一旦被外部引用（他人 clone / 归档 / Release 资产），强移会让对方后续拉到的内容与引用时**完全不同**，直接破坏可追溯性。

**推送后核验**——用 `git ls-remote` 对账远端分支与 tag（下例用当前远端的真实 tag `v1.8.3`，可立即复现；推自己的版本时换成对应版本号即可）：

```bash
git ls-remote git@github.com:virologist/agent-harness-expert.git \
  refs/heads/master refs/tags/v1.8.3 'refs/tags/v1.8.3^{}'
```

`^{}` 行**是否存在、是否与本体不同**，取决于 tag 类型——**没有一套说法能套所有 tag**：

| tag 类型 | 创建方式 | `refs/tags/X` | `refs/tags/X^{}` | `ls-remote` 输出 |
|---|---|---|---|---|
| **annotated** | `git tag -a` | tag object 的 SHA | 它指向的 **commit** | 两行，且**两者不同** |
| **lightweight** | `git tag` | 直接是 **commit** SHA | 与左侧**同一个 SHA** | 只一行，**不出现 `^{}`** |

本仓现状即是两种并存：`v1.8.1` / `v1.8.2` / `v1.8.3` 为 annotated（本体 ≠ `^{}`，如 `v1.8.3` 本体 `a70801a`、`^{}` 为 `2302dc1`）；`v1.6.0` / `v1.7.0` / `v1.7.2` 为 lightweight（两者相同，远端只回一行）。**因此不要凭「两个 SHA 不一样」就判定同步失败**——先确认 tag 类型。

核对「tag 到底指向哪个 commit」统一用 `git rev-parse vX.Y.Z^{}`，它对 annotated 与 lightweight **都成立**；若直接拿本体 SHA 与 HEAD 比，遇到 annotated tag 会误判成「与 HEAD 不一致」。

**备选：改回 HTTPS（可选路径）**——确有需要走 HTTPS 时，须先补授权，**需交互授权**、无法在脚本里静默完成：

```bash
gh auth refresh -h github.com -s workflow
```

> 此项为可选路径；**当前团队约定以 SSH 为准**，日常发布不必执行。

**顺序提示**：发布链完整顺序是「本地门禁全绿 → commit → 打/移 tag → push master + tag → 三源同步 → `make sync-check` 转绿 → GitHub Release」。三源同步的具体校验方式见上方「门禁使用」章节。
