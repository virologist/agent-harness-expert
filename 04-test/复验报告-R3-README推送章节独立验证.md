# 复验报告 R3：README「推送到远端」章节独立验证

- **验证者**：agent-harness-tester（独立于编码者，不采信 P2 自报）
- **被验对象**：`README.md` 工作区改动（P2 / task #1，coder 追加「## 推送到远端」，124-172 行）
- **验证时间**：本轮 P3
- **验证基线**：`HEAD = 2302dc1`（tag `v1.8.3`），工作区 ` M README.md`
- **结论**：**可交付**。阻断 0 / 缺陷 1（轻微，非阻断）/ 建议 4。

---

## 0. 四态裁决

| 项 | 裁决 |
|----|------|
| 主体（纯追加、零删除、新增章节 6 点覆盖） | **已修且验证充分**（逐项实测，证据见 §2/§3） |
| 次级表述（`^{}` 语义泛化、`--force-all`、报错原文形式、tag 创建命令缺失） | **缺陷-轻微 + 建议**，不阻断交付 |
| 回归守护 | **N/A**：纯文档改动，仓库无 README 章节内容级回归测试（`grep -rln '推送到远端\|ls-remote\|workflow scope' tests/ scripts/` 无命中）；门禁层（validate V1-V5 + 114 tests）已实跑无回归 |

---

## 1. 历史口径零改动（最高优先级：审计链完整性）

### 证据 1.1 diff 是单一 hunk 纯追加，零删除

```
$ git diff --stat README.md
 README.md | 50 ++++++++++++++++++++++++++++++++++++++++++++++++++
 1 file changed, 50 insertions(+)

$ git diff -U0 README.md | grep -E '^@@'
@@ -122,0 +123,50 @@ zip -r agent-harness-expert.zip agent-harness-expert -x "*.DS_Store" -x "__MACOS

$ git diff README.md | grep -cE '^-[^-]'
0
```

- `-122,0` ⇒ 在旧文件第 122 行后**插入**，0 行被移除。
- 删除行计数 `0`（排除 `--- a/README.md` 文件头）。
- 唯一 hunk 位于文件末尾（旧文件共 122 行）。

### 证据 1.2 改动前 122 行与 HEAD 逐字节一致

```
$ head -122 README.md > /tmp/w122.txt && git show HEAD:README.md | head -122 > /tmp/h122.txt
$ cmp /tmp/w122.txt /tmp/h122.txt
PREFIX-122-BYTE-IDENTICAL rc=0

$ git show HEAD:README.md | wc -l   → 122
$ wc -l README.md                   → 172
```

### 证据 1.3 第 3-9 行七条历史口径逐字节一致

```
$ diff <(sed -n '3,9p' README.md) <(git show HEAD:README.md | sed -n '3,9p')
BYTE-IDENTICAL-3-9 rc=0
```

第 3-9 行（版本 / v1.8.2 变更 / EVAL 口径 / v1.8.1 变更 / 版本可追溯性 / 三源部署 / v1.1 报告）**全部未动**。
附带验证：`.github/workflows/ci.yml` 第 119/135 行按「README 第 5 行」定位历史归档，第 5 行未被位移 ⇒ **CI 注释行号零漂移**。

> 该项判定：**通过**。编码者「纯追加零删除」的声称经独立实测成立，不是自报。

---

## 2. 内容事实准确性（不止看格式，核对真假）

### 2.1 报错因果链自洽性 — 通过（附 1 处呈现形式待证）

| 断言 | 实测 |
|------|------|
| 仓库含 `.github/workflows/ci.yml` | `ls .github/workflows/` → `ci.yml`（6838B）；`git ls-tree -r HEAD --name-only \| grep .github/` → `.github/workflows/ci.yml`（**已跟踪**，非工作区孤立文件） |
| `gh auth status` scopes = `'gist', 'read:org', 'repo'` | 实测原文 `Token scopes: 'gist', 'read:org', 'repo'` —— **与文档引用逐字一致** |
| 不含 `workflow` | 上述列表确无 `workflow` ⇒ 文档「缺 workflow scope」成立 |
| 走 HTTPS（而非 SSH）推送 | `gh auth status` → `Git operations protocol: https`；`git remote -v` → `origin https://github.com/...` ⇒ HTTPS 推送会用该 gho_ token ⇒ 被拒因果成立 |
| SSH 通道可用 | `git ls-remote git@github.com:virologist/agent-harness-expert.git HEAD` → `2302dc16...HEAD` **rc=0**；`ssh -T git@github.com` → `Hi virologist! You've successfully authenticated` |

因果链结论：**站得住**。「含 workflow 文件的提交 + token 无 workflow scope + 走 HTTPS」三者同时具备才被拒，文档三点均实测成立。

> **待证（不作为缺陷）**：文档把报错写成两行 `remote: refusing to allow ...` / `` `.github/workflows/ci.yml` without `workflow` scope ``，标注为「报错原文」。按只读纪律（禁止真 push）**无法复现**该行形态；GitHub 常见真实形态是把原因放在 `! [remote rejected] master -> master (refusing to allow an OAuth App to create or update workflow ... without 'workflow' scope)` 的括号里。建议降级措辞为「关键报错片段」（见 DEF-01 附注）。

### 2.2 SSH URL 真实性 — 通过

```
$ git ls-remote git@github.com:virologist/agent-harness-expert.git HEAD
2302dc16cd62fba96ce424231c874076d8a573b1	HEAD
rc=0
```

URL `git@github.com:virologist/agent-harness-expert.git` 可解析、可鉴权、指向同一仓库（HEAD 与本地 HEAD 同 SHA）。

### 2.3 命令语法合法性 — 全部通过（在 /tmp 裸库实测，零网络写）

```
$ git init --bare -q /tmp/ahg-mirror.git
$ git push /tmp/ahg-mirror.git master
 * [new branch]      master -> master                      rc=0
$ git push /tmp/ahg-mirror.git refs/tags/v1.8.3
 * [new tag]         v1.8.3 -> v1.8.3                      rc=0
$ git push --force /tmp/ahg-mirror.git refs/tags/v1.8.3
 Everything up-to-date                                    rc=0
$ git ls-remote /tmp/ahg-mirror.git refs/heads/master refs/tags/v1.8.3 'refs/tags/v1.8.3^{}'
2302dc16...	refs/heads/master
a70801af...	refs/tags/v1.8.3
2302dc16...	refs/tags/v1.8.3^{}                            rc=0
```

- `git push <url> master` / `git push <url> refs/tags/vX.Y.Z` / `git push --force <url> refs/tags/vX.Y.Z` / `git ls-remote <url> <refs...>` **四条均为合法 git 语法**，refspec 全名形式被接受，`^{}` 剥离后缀在 ls-remote 中可正常使用。
- 未对真实远端执行任何 push；force 仅在 /tmp 裸库对「已存在且 SHA 相同」的 tag 触发（`Everything up-to-date`，无副作用），未做真实强移。
- 「推 master 不需要 `--force`」成立：远端 `refs/heads/master` = `2302dc1` = 本地 HEAD，且后续追加提交为快进。

### 2.4 `^{}` 语义 — 主结论通过，通配表述有 1 处不精确（DEF-01）

真实数据（本地）：

```
$ git rev-parse v1.8.3          → a70801afe62f6592c239d5c1dd0be82e2ba05e26
$ git rev-parse v1.8.3^{}       → 2302dc16cd62fba96ce424231c874076d8a573b1
$ git rev-parse HEAD            → 2302dc16cd62fba96ce424231c874076d8a573b1
$ git cat-file -t v1.8.3        → tag        （annotated tag object）
$ git cat-file -t v1.8.3^{}     → commit
```

远端 `ls-remote` 三 refs 实测（文档原样命令，rc=0）：

```
2302dc16...	refs/heads/master
a70801afe...	refs/tags/v1.8.3
2302dc16...	refs/tags/v1.8.3^{}
```

⇒ 文档所述「`refs/tags/vX.Y.Z` = annotated tag object 的 SHA，`^{}` 才是 commit，两者不同属正常；比 HEAD 要拿 `^{}`」**与真实数据完全一致**，且「不能拿 tag object SHA 直接比，否则误判不同步」的提醒确实避开了 `a70801af ≠ 2302dc16` 这个真实陷阱。

**DEF-01（轻微，事实性不精确）**：文档用通配 `vX.Y.Z` 表述该规律，但本仓并非所有 tag 都是 annotated：

```
$ for t in $(git tag); do echo -n "$t -> "; git cat-file -t $t; done
v1.6.0 -> commit      v1.7.0 -> commit      v1.7.2 -> commit
v1.8.1 -> tag         v1.8.2 -> tag         v1.8.3 -> tag

$ git rev-parse v1.6.0       → b4b9266c12d17756247847038d7e841eabaaa7c1
$ git rev-parse v1.6.0^{}    → b4b9266c12d17756247847038d7e841eabaaa7c1   ← 完全相同
```

即 6 个 tag 中 3 个是 lightweight tag（`cat-file -t` = commit），其 `^{}` 与本体 SHA **相同**，「两者不同属正常」对这 3 个 tag 不成立。文档未声明「此规律以 annotated tag（`git tag -a`）为前提」。

### 2.5 三条红线是否会把读者引向危险操作 — 通过

文档第 148-153 行原文已明确：① 自己刚打的 tag；② 未被任何人下载/引用；③ **一次只 force 一个 ref**，必须写全名 `refs/tags/<具体名>`，**禁止** `--force` 整仓、**禁止** `--force-all`；并给出「被外部引用后强移破坏可追溯性」的原因。

- 危险方向（整仓 force / 批量 force）被**显式点名禁止**，且 force 示例只出现在「tag 被移动后重推」这一限定语境（`refs/tags/v1.8.3` 单个全名 ref）。
- 判定：**不会**把读者引向 `git push --force` 全量覆盖；警示强度足够。（`--force-all` 开关本身已不存在于 git 2.56.1，见 SUG-02。）

### 2.6 备选路径与交叉引用真实性 — 通过

- `gh auth refresh -h github.com -s workflow`：`gh auth refresh --help` 实测 `-h, --hostname string` / `-s, --scopes strings` ⇒ **参数合法**（`-h` 在此子命令是 hostname，非 help）。
- 「三源同步校验见上方『门禁使用』章节」：`README.md:28` 确为 `## 门禁使用`，其中含 `make sync-check`；`Makefile:40 sync-check:` 存在，`make -n sync-check` → `python3 scripts/check_sync.py` **rc=0** ⇒ 交叉引用可落地，非空指针。

---

## 3. 门禁未被破坏

```
$ python3 scripts/validate_expert.py --json /tmp/ve-check.json
[OK] V1.required_files: 必需文件齐全
[OK] V2.plugin_schema: plugin.json schema 合法
[OK] V3.team_structure: 团队结构自洽
[OK] V4.readme_gates: README 三道门禁口径行齐全
[OK] V5.version_consistency: 版本一致
validate_expert: 0 errors（本地复现载体，非平台官方）
rc=0

$ python3 tests/run_tests.py
结果: 通过 114 / 114，失败 0
全部通过。
rc=0
```

- **V4.readme_gates 仍 [OK]** —— 新增章节未破坏「三道门禁口径行齐全」检查。
- 使用 `--json /tmp/...` 落盘，**未改写** `evals/results/validate_expert.json`：
  `git status --porcelain evals/results/` → **0 行**（无污染）。
- 验证结束工作区：` M README.md`（+ 本报告文件本身未跟踪，属预期产出，见 §7）。

---

## 4. Markdown 结构

| 检查 | 实测 | 判定 |
|------|------|------|
| 代码围栏配对 | 全文 `^\`\`\`` 计数 = **12**（偶数）；新增章节内 8 处（130/133 text、137/146 bash、157/160 bash、166/168 bash），**4 块全部成对** | 通过 |
| 标题层级 | `grep -c '^### '` = **0**；`^## ` 共 12 个（14/18/28/53/57/74/78/98/104/108/112/**124**） | 通过（coder「未新增 `###`」的声称属实） |
| 章节顺序 | `## 打包分享`(112) → `## 推送到远端`(124) → 文件末尾(172)；标题前有空行（123 行为空） | 通过 |
| 换行/结尾 | `endswith_newline=True`；末行为「顺序提示」整段，未被截断 | 通过 |
| 位置声称 | coder 称「第 124-172 行」 | 与实测一致 |

---

## 5. 可读性判断（语义层：没参与本轮开发的读者能否照做）

**基本可完成**。全节覆盖：为什么不能走 HTTPS（含 scopes 证据）→ 可直接复制执行的 push 命令 → force 红线 → 推后核验 → 备选授权 → 发布链顺序。关键步骤「先 commit」出现在末段顺序提示（`本地门禁全绿 → commit → 打/移 tag → push master + tag → 三源同步 → make sync-check → GitHub Release`），并有「门禁使用」交叉引用 ⇒ 不构成「漏掉 commit」缺陷。

仍存在的可读性缺口（均列建议，不阻断）：

- **SUG-01**：全节**无创建 tag 的命令**（顺序提示只写「打/移 tag」），而 §2.4 的 `^{}` 段落隐含要求 tag 必须是 annotated。新读者很可能 `git tag v1.9.0`（lightweight）→ `^{}` 与本体同 SHA → 依据文档「两者不同属正常」反而会怀疑同步失败。建议补 `git tag -a vX.Y.Z -m "..."`。
- **SUG-03**：未给 SSH 前提自检（`ssh -T git@github.com`）。本机实测通过，但换机器/无密钥会第一步即失败，且文档开头只说「必须走 SSH」未说「需已有可用密钥」。
- **SUG-04**：「用 HTTPS 推送会被直接拒绝」是无条件断言；实际仅当凭据无 `workflow` scope 时被拒（SSH key、或有 workflow scope 的 token 不受此限），且同节后文又给出 `gh auth refresh -s workflow` 后可走 HTTPS，两处口径略有张力。建议加限定「在当前 gh token 下」。

---

## 6. 编码期发现（Mode 2 跨 P 承继）

- 已读 `.harness-kb/mode2-log.md` 全文：现存 6 条（D12×3 / D14×1 / D15×1 / D16×1），**均已标注修复并附变异复测**，无 OPEN/未处理项。
- 本轮（README 纯文档改动）**无新增 Mode 2 条目**，未触发 D11-D16；P2 期间无遗留未消解告警。
- D16（弱化测试）与 D12（假完成）两条曾由 tester 挖出，本轮**无复发信号**：本次 P3 未采信任何自报，全部 6 类断言（含 SSH 可达、tag 语义、命令语法）均为独立实跑。
- P2 DoD 前置门：task #1 描述为单行需求，**未附 DoD 勾选清单**，故无法逐条核勾；改以「逐项实测复现全部 P2 声称」替代，未发现「声称已完成但实测不成立」的项（唯一不精确处见 DEF-01，且非 P2 声称项）。

---

## 7. 缺陷与建议汇总

| 编号 | 级别 | 内容 | 证据 | 建议处置 |
|------|------|------|------|----------|
| DEF-01 | 缺陷（轻微，非阻断） | `^{}` 语义段用通配 `vX.Y.Z` 表述「tag object SHA ≠ commit SHA 属正常」，未声明 annotated 前提；本仓 v1.6.0/v1.7.0/v1.7.2 为 lightweight tag，`^{}` 与本体同 SHA（`b4b9266...` 两次相同），对该 3 个 tag 该规律不成立 | `git cat-file -t` 六 tag 类型表 + `rev-parse v1.6.0` vs `v1.6.0^{}` | 加限定「仅对 annotated tag（`git tag -a`）」；或改为「本仓 v1.8.x 均为 annotated」 |
| SUG-01 | 建议 | 缺「创建 tag」命令，读者可能用 lightweight 打出与 `^{}` 说明不符的 tag | §5 | 补一行 `git tag -a vX.Y.Z -m "..."` |
| SUG-02 | 建议 | 红线写「禁止 `--force-all`」，该开关在 git 2.56.1 已不存在；当今「整仓强推」的实际开关是 `--mirror` | `git push -h` 仅列 `--[no-]force` / `--force-with-lease` / `--force-if-includes` / `--[no-]mirror` | 改为「禁止 `--mirror`（整仓强推）、禁止 `--force` 不带 refspec」 |
| SUG-03 | 建议 | 未提 SSH 前提自检 | `ssh -T git@github.com` rc=0（本机可用） | 补一句自检命令与「无密钥先配 key」 |
| SUG-04 | 建议 | 「用 HTTPS 会被直接拒绝」无条件化，与后文 `gh auth refresh -s workflow` 可走 HTTPS 略有张力 | `gh auth status` scopes；`gh auth refresh --help` | 加限定「在当前 gh token（无 workflow scope）下」 |

**阻断：0。缺陷：1（轻微）。建议：4。**
未修改任何实现；未 commit；未动 version/tag；未执行任何真实 push / force push；临时文件（`/tmp/ahg-mirror.git`、`/tmp/w122.txt`、`/tmp/h122.txt`、`/tmp/ve-out.txt`、`/tmp/ve-check*.json`）已清理。

**最终交付判定：可交付**（DEF-01 与 4 条建议可选返工，不影响本轮交付成立；若返工，建议只改章节内文字，仍须保持纯追加/或改动仅限 124-172 行内）。
