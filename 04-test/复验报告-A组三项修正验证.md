# 复验报告 · A 组三项修正验证（v1.8.3 收尾）

> 验证人：agent-harness-tester（P3 独立对抗性验证）
> 日期：2026-12-01
> 验证对象：HEAD `bc4012e`（coder 自报，已独立核实 `git rev-parse HEAD`），version 1.8.3（`.codebuddy-plugin/plugin.json` 独立读取）
> 权威源：`待办清单_v1.8.3收尾_20261130.md` A-1/A-2/A-3 验收原文
> 方法：全部结论来自本报告内**我自己执行的命令与输出**；不复用、不转述 coder 的任何运行结果。所有临时文件在 `/tmp/ahe-p3-verify/`（沙箱），验证结束 CANON `git status` 干净（已核实）。

---

## 0. 四态裁决

# **通过**

- 阻断：0
- 缺陷：0
- 建议：1（S-1 walrus 形态漏报，验收原文不覆盖，详见 §3.5）
- 环境级 open_item：1（E-1 EXPERT_DIR 被宿主重置为 v1.5.2 旧快照，三源暂不对齐；与本轮代码无关，详见 §5.6）

A-1/A-2/A-3 三项的**全部验收原文条款**均在我独立执行下通过；证伪尝试未推翻任何验收结论。

---

## 1. P3 开工前置门：DoD 核验

依据 `agents/agent-harness-coder.md`「DoD 清单」9 条，基于 diff（`git diff v1.8.3..HEAD --stat`）与实际执行逐条核验：

| # | 条目 | 结论 | 证据 |
|---|---|---|---|
| 1 | 代码真实可运行 | ✓ | 三脚本真实执行（§4/§5/§6），无 stub/TODO（`grep -n "TODO\|FIXME" scripts/*.py` 零命中） |
| 2 | 启动验证 | ✓ | `python3 scripts/run_py39_smoke.py`（真实 uv）rc=0；`python3 scripts/check_sync.py` 正常启动产出完整报告 |
| 3 | 端到端 happy path | ✓ | run_py39_smoke 正常路径 rc=0、129/129+16/16（§5.2）；check_sync 沙箱双跑 rc=0（§5.4） |
| 4 | 错误路径用例 | ✓ | `--prefer 3.9.6` rc=2 拒绝（§5.3）；畸形 MODULES 抛 ValueError（§7.2）；畸形 JSON 回退字节比对（§6.2） |
| 5 | 改动只保留任务相关 | ✓ | diff v1.8.3..HEAD 共 10 文件：2 脚本 + 2 新测试 + run_tests 注册 + 4 归档 JSON + README + R3 报告（前轮 tester 产物），无无关改动 |
| 6 | 内容含义 LLM / 确定性走规则 | ✓ | 本轮全为确定性守卫，按设计走规则方案（AST/JSON 语义比对），无越界 |
| 7 | 写操作幂等 | ✓ | check_sync 双跑 error 清单逐项一致（§6.1）；`_json_content_equal` 纯函数语义 |
| 8 | 凭证不进仓库 | ✓ | diff 无凭证类文件；EXPERT_DIR 无 settings.json 残留（§6.5） |
| 9 | coder 不建 04-test | ✓ | 04-test 仅前轮 tester 报告，本轮无越界 |

**前置门通过，进入必跑命令清单。**

---

## 2. 环境与门禁全套独立重跑（§8.4 最小验证集）

| 门禁 | 我的命令（摘要） | 我的实测 | 结论 |
|---|---|---|---|
| run_tests.py | `python3 tests/run_tests.py` | `结果: 通过 129 / 129，失败 0`，rc=0 | ✓ |
| pytest | `python3 -m pytest tests/ -q` | `129 passed in 15.01s`，rc=0 | ✓ |
| benchmark | `python3 evals/run_benchmark.py --version 1.8.3` | rc=0；JSON 实测 `all_pass=True, samples=16, verdicts={PASS}` | ✓ |
| validate_expert | `python3 scripts/validate_expert.py --json /tmp/...`（重定向，防自造漂移） | `0 errors`，rc=0 | ✓ |
| make gate | `make gate` | `[gate] 4 道门禁全部通过`，rc=0 | ✓ |
| run_py39_smoke | `python3 scripts/run_py39_smoke.py --json /tmp/...`（真实 uv 3.9.23） | rc=0；`gate.run_tests rc=0 结果=129/129（期望 129/129）`；`gate.run_benchmark rc=0 all_pass=True` | ✓ |
| check_sync | `python3 scripts/check_sync.py --json /tmp/...` ×2 | rc=1（144 项 EXPERT_DIR 环境漂移，见 §6）；**双跑清单逐项一致，无自指 content-diff** | ✓（代码）/ ⚠（环境） |

**3.9 兼容性静态审查**（纪律项）：
- `/usr/bin/python3 -m py_compile`（3.9.6）对 4 个新增/修改 .py 全部编译通过；
- AST 检查：4 文件均含 `from __future__ import annotations`，无 `match` 等 3.10+ 语法，无 3.10+ typing 用法漏入。✓

---

## 3. A-1 表达式型 X|Y 检测（`_union_expression_hits`）

### 3.1 验收 1 —— 正样本必须报出且文案合规 ✓

探针 `/tmp/ahe-p3-verify/probes/a1_msg_probe.py`（独立加载模块、独立 tmp 工作区）：

```
notes: ['bad.py: 第 1 行赋值表达式使用了 X|Y，3.9 无法求值；需改用 typing.Optional/Union
        或提升最低版本到 3.10（from __future__ import annotations 对表达式无效）']
  [PASS] 指向 Optional/Union
  [PASS] 给出升 3.10
  [PASS] 明示 future 对表达式无效
  [PASS] 无「加 future import」指引
  [PASS] 注解+future 负样本与位运算干扰样本均不触发
A-1 MSG PROBE: PASS (rc=0)
```

「不得出现加 future import 的修复指引字样」逐项反查通过——文案唯一提及 future 处是**明示其无效**，与验收原文「套错文案会给出错误修复指引」的禁令方向一致。

### 3.2 验收 2 —— 负样本不报 ✓

`from __future__ import annotations` + `def f(x: int | None) -> str | None` → `_union_expression_hits` 返回 `[]`（探针 a1_probe.py `[negative] OK`，3 形态全过：参数注解/返回值注解/无值 AnnAssign）。注解位置由旧判定 `_uses_union_annotation` 管辖，新判定不越界。

### 3.3 验收 3 —— 干扰样本全不报 ✓

我的探针覆盖 **12 种**干扰形态（超出任务要求的 6 种），全部 0 命中：

```
int bitwise (x=1|2) / int bitwise multi (4|8|16) / str "a"|"b" / bytes b"x"|b"y"
IntEnum vars (F.R | F.W) / bool (True|False) / set union names / float 1.5|2.5
list concat names / t.REQUIRED_LINES|3（typing 模块上的未知属性）/ np.ndarray|None（未知根）/ c=a|b（变量）
→ 全部 hits=[]
```

### 3.4 验收 4 —— CANON 全库 0 假阳性 ✓

`/tmp/ahe-p3-verify/probes/a1_fullscan.py` 独立遍历（scripts/ tests/ evals/ skills/ 全部 .py）：

```
scanned .py files: 32
hits: 0    (rc=0)
```

### 3.5 额外证伪（任务单要求 3-5 个 coder 未覆盖边界）

| 边界 | 我的实测 | 判定 |
|---|---|---|
| `t.Optional[int] | None` 下标链 | 报出 ✓ | 合理（Attribute+Subscript 递归） |
| `list[int] | None` | 报出 ✓ | 合理 |
| lambda 内 `lambda: (int \| None)` | 报出 ✓ | 合理（lambda body 归入 Assign.value 子树） |
| 类体内 `class C: T = int \| None` | 报出 ✓ | 合理 |
| 多目标 `a = b = int \| None` / 元组解包 `a, b = int \| None, str \| None` | 报出（解包 2 命中）✓ | 合理 |
| 推导式 `[int \| None for _ in ...]` / dict 值 `{'t': int \| None}` | 报出 ✓ | 合理（值子树内求值即炸） |
| 嵌套 `typing.Optional[int] \| typing.Optional[str]` | 报出 ✓ | 合理 |
| **walrus：`if (w := int \| None) is not None:`** | **漏报** | **S-1 建议**，见下 |
| `h(int \| None)`（调用实参位） | 不报 | 边界内（非赋值表达式，3.9 调用时炸；设计明示只管赋值） |
| `return int \| None`（返回值位） | 不报 | 同上 |
| `acc \|= int \| None`（AugAssign） | 不报 | 同上（3.9 求值会炸但超出「赋值表达式」验收立意） |

**S-1（建议）**：walrus 形态 `if (w := int | None)` 在 3.9 导入求值同样 `TypeError`，与 A-1 立意同族但 `ast.NamedExpr` 不在 `Assign`/`AnnAssign` 收集范围 → 漏报。评估：① 验收原文四条全部通过，A-1 明确立意是「赋值表达式」，NamedExpr 属扩展边界；② 设计纪律「宁漏勿假阳」明示了该取舍；③ CANON 库现无此形态（全库扫描 0 命中佐证）；④ 即便漏检，3.9 实测门（run_py39_smoke）仍会在导入期兜住。→ 不构成缺陷，记录为后续增强候选。**另一观察**：dict/list 字面量值内的 X|Y 会报（值子树 walk），call/return/aug-assign 位不报——判据边界非完全对称，均可解释但建议在 docstring 补一句边界说明，便于后人理解粒度选择。

---

## 4. A-2 身份门「先提取再等值比较」（`_identity_gate_passes`）

### 4.1 单元级矩阵（探针 `/tmp/ahe-p3-verify/probes/a2_gate_probe.py`，19/19 PASS）

| 类别 | 样本 | 实测 |
|---|---|---|
| 放行 | `Python 3.9.23` | True ✓ |
| 放行 | `Python 3.9.23 (main, Jun 18 2025, ...) [Clang]` | True ✓ |
| 放行 | 尾随空格 / 换行 / **制表符** | True ✓（`\t` 属空白，负向类不拦） |
| 拒 | `Python 3.9.23.1` / `-dev` / `+local` / `3.9.230` / `13.9.23` / `3.9.6` | False ✓（验收六拒全过） |
| 拒（自造） | `Python 3.9.231.4`（四段宽版） | False ✓ |
| 拒（自造） | 裸 `3.9.23`（无 Python 前缀） | False ✓ |
| 拒（自造） | `Python 3.9.23+` / `Python 3.9.23-`（尾随符号） | False ✓ |
| 拒（自造） | `Python 3.10.23` / 空串 / 纯垃圾串 | False ✓ |
| 放行（自造） | `Python 3.9.23, Python 3.9.6`（双版本串取首个） | True（re.search 取首个匹配，可解释） |

### 4.2 真实 `--prefer 3.9.6`（验收：rc=2 且为身份门拒绝）

```
$ python3 scripts/run_py39_smoke.py --prefer 3.9.6 --json /tmp/ahe-p3-verify/out/py39-prefer396.json
rc=2
[ERROR] interpreter.resolve: 不可信（uv 失败/超时，绝不回退系统 3.9.6）:
        解释器版本 'Python 3.9.6' 不是主口径 3.9.23；3.9.6 及任何其它版本/后缀变体
        不得充当门禁解释器（D-02），拒绝放行
```

拒绝路径确实落在身份门（interpreter.resolve error），非其它错误。✓

### 4.3 真实正常路径（验收：rc=0）

```
$ python3 scripts/run_py39_smoke.py --json /tmp/ahe-p3-verify/out/py39-normal.json
rc=0
[OK] interpreter.version: ... --version => Python 3.9.23
[OK] gate.run_tests: run_tests.py rc=0, 结果=129/129（期望 129/129）
[OK] gate.run_benchmark: run_benchmark.py rc=0, all_pass=True
[OK] check_static_closure: 静态闭合检查无 3.10+ 语法风险
[OK] syntax_smoke_396: 3.9.6 compileall 语法冒烟通过
```

JSON 均重定向 /tmp（PK-release-002），未触碰 CANON 归档。✓

---

## 5. A-3 `check_sync.py` JSON 语义比对

### 5.1 验收 1 —— 真实三源双跑

两次真实运行 `python3 scripts/check_sync.py --json /tmp/ahe-p3-verify/out/sync-run{1,2}.json`：
- rc1=1 / rc2=1，两轮 **error 清单逐项 diff 为空**（完全一致）——运行本身幂等；
- 两轮均 **0 条 `evals/results/sync-check.json` 自指 content-diff**——A-3 的核心目标（自指消解）在真实三源下成立；
- CANON 工作区归档未被本次运行以外的差异污染（本轮 JSON 全部重定向 /tmp）。

144 项 error 的归因见 §6（环境漂移取证，与本轮代码无关）。

### 5.2 证伪 —— 语义比对不豁免真实漂移（探针 10/10 PASS）

`/tmp/ahe-p3-verify/probes/a3_semantic_probe.py`：

```
[PASS] 仅 captured_at 差异 => True（豁免纯易变）
[PASS] 仅 git_head 差异 => True（主理人批准并入易变集）
[PASS] exit_code 漂移 => False（必须报）
[PASS] items 漂移 => False（必须报）
[PASS] version 漂移 => False（必须报）
[PASS] 一侧畸形 => None（回退字节比对，绝不伪装相等）
[PASS] 嵌套 captured_at 剔除 => True（防御性递归生效）
[PASS] 嵌套 real 字段漂移 => False（递归不扩大豁免面）
[PASS] 树级 compare_trees 仅时间戳差异 => 0 content-diff
[PASS] 树级 exit_code 漂移 => 报 content-diff
```

剔除集只豁免「纯运行时刻」维度（captured_at/git_head），语义层（version/exit_code/all_pass/items）漂移照报——**不是 JSON 差异豁免**。✓

### 5.3 端到端沙箱双跑（自建，独立于 coder 的 _prepare_sandbox）

`/tmp/ahe-p3-verify/probes/a3_sandbox_e2e.py`：自建三源沙箱（两仓同内容提交 → 改 CANON 工作区归档 captured_at+git_head 模拟自指日常态）→

```
run1 rc=0, run2 rc=0
run1 content-diff 数 = 0, run2 content-diff 数 = 0
run1 含 uncommitted note（如实记录改写）: True
判定: 三源一致（两轮均）
A-3 SANDBOX E2E DOUBLE-RUN v2: PASS
```

验收原文「连续跑两次，第二次不产生 content-diff」在自建沙箱成立，且改写被如实记为 uncommitted note（不吞证据）。✓

（过程备注：我的 v1 沙箱夹具两仓提交内容不同致 HEAD parity 失败——check_sync 正确抓出该夹具错误，反向印证 A 段 parity 守卫有效。）

### 5.4 畸形 JSON 回退（验收 3）✓

单元级：一侧非法 JSON → `_json_content_equal` 返回 `None`（探针 §5.2 第 6 条）；调用方 `compare_trees` 中 `None → 回退 read_bytes() 字节比对`（代码 L277-280 实读核实），**不伪装相等**（PK-contract-002 纪律落地）。✓

### 5.5 EXPERT_DIR settings.json 残留复核（验收 4）✓

```
$ ls /Users/biodog/.workbuddy/plugins/marketplaces/experts/plugins/agent-harness-expert/settings.json
ls: ... No such file or directory
```

EXPERT_DIR 现无 settings.json 残留（coder 自报的误 rsync → D1 移除已独立确认；D1 独立检查逻辑在 check_sync.py L348-356，与 EXCLUDE 过滤分离，守卫不恒真）。✓

### 5.6 环境级发现 E-1（open_item，非本轮代码缺陷）

真实三源 check_sync 报 144 项 error。独立取证链：

| 证据 | 实测 |
|---|---|
| EXPERT_DIR 全部 mtime | `2026-12-01 07:55`（今晨，晚于 coder 末次归档 `2026-11-30T23:46Z` 约 8 小时） |
| `.downloaded_at` | `2026-11-30T23:55:26.022Z`（晚于 coder 末次归档 9 分钟） |
| EXPERT_DIR `plugin.json` version | **1.5.2** |
| 25 项 content-diff 字节对账 | **25/25 与 CANON 首提交 `3fc5a68`（v1.5.2 baseline）完全一致** |
| 119 项 missing | tests/ evals/ scripts/ Makefile/ .github/ .gitignore 等宿主下载布局不含的目录 |
| MIRROR 侧 | HEAD=`bc4012e` 与 CANON parity ✓、工作区干净 ✓、A 组新文件齐全 ✓ |
| HEAD parity | 无漂移项 ✓ |

**结论**：EXPERT_DIR 于 coder 交付后 9 分钟被宿主重新下载，重置为 v1.5.2 旧版 marketplace 快照。144 项全部归因环境漂移，**与本轮三项修正无关**；同时证明 A-3 修复后双跑稳定（清单逐项一致），且暴露「EXPERT_DIR 会被宿主静默重置」这一发布流程现实——**发布/三源同步前须重建 EXPERT_DIR 对齐**（该动作属 P4 发布域，不在本轮 tester 权限内，移交主理人裁决）。

---

## 6. 口径一致性

### 6.1 README 活口径 ✓

- L3 活口径版本行：`v1.8.3（pytest 129/129 / evals 16/16 / validate 0 errors）` ✓
- 三道门禁节：`- **pytest**：129/129 通过（v1.8.3 收尾修正轮 +15：A-1/A-2/A-3 回归测试）` ✓
- `114/114` 全文仅 1 处，位于 v1.8.2 历史部署语境（历史引述合法保留，与 C 组「不改历史」裁决一致）✓

### 6.2 `_EXPECTED_TESTS` 动态解析真的工作 ✓

`/tmp/ahe-p3-verify/probes/expected_tests_probe.py`（沙箱复制 tests/ 后变异）：

```
baseline: _EXPECTED_TESTS=129/129, 真实计数=129  OK
跟涨(+2 个测试函数): _EXPECTED_TESTS=131/131, 真实计数=131  OK
跟跌(-1 改名去 test_ 前缀): _EXPECTED_TESTS=130/130, 真实计数=130  OK
畸形 MODULES=42: 抛 ValueError OK（禁止静默兜底）
EXPECTED-TESTS DYNAMIC PROBE: PASS
```

期望值与被守卫对象同源跟随（跟涨/跟跌双向验证），解析失败显式抛错。✓

---

## 7. Mode 2 跨 P 核验（P3-4）

`mode2-log.md` 共 8 条告警，逐条核对均有修复与复测记录（D12×3 均附变异复测；D15×2 有保留/修正说明；D14/D16 附三形态变异结果），**无未消解告警**。本轮 A-2 的「先提取再等值比较」正是对 2026-11-29 D12（身份门同源可变）的延续加固，P2 处理真实有效。

---

## 8. 问题清单

**阻断**：无
**缺陷**：无
**建议**：
- **S-1**：`_union_expression_hits` 漏报 walrus 形态（`if (w := int | None)`），3.9 下同样导入求值 TypeError。属验收立意（赋值表达式）的扩展边界，建议后续把 `ast.NamedExpr` 纳入收集范围；可在 docstring 补充「call/return/aug-assign 位不属本判定」的边界说明。
- **E-1（环境 open_item，移交主理人）**：EXPERT_DIR 已被宿主重置为 v1.5.2 快照（`.downloaded_at`=2026-11-30T23:55Z，25 项 content-diff 全部=v1.5.2 baseline 字节一致 + 119 项缺失）。三源当前不对齐（check_sync rc=1），发布前须重建 EXPERT_DIR；发布流程宜增加「同步后立即 check_sync + 留存 rc=0 归档」的时点约束，防宿主静默重置再咬人。

## 9. open_items

1. E-1 三源重建（P4 域，需主理人裁决执行时点）；
2. walrus/NamedExpr 是否纳入 A-1 判据（产品决策，验收原文不要求，本轮不阻塞）；
3. GitHub CI（workflow 推送走 SSH 绕行 PK-release-006）本轮未触及远端 push，`gh run list` 实证留待发布轮（PK-release-003 纪律，本轮无新 push 义务——HEAD 未推送、未动 tag，符合任务边界）。

## 10. learnings 候选

- `PK-guard-003`（候选）：守卫验收的「额外证伪」轮次应系统覆盖 AST 节点族谱（Assign/AnnAssign/NamedExpr/AugAssign/Call/Return），本轮 walrus 漏报即出自 NamedExpr 缺席——单测全绿 + 验收全过 ≠ 判据覆盖面完整。
- `PK-release-007`（候选）：市场宿主会在任意时点静默重新下载、把 EXPERT_DIR 重置为已发布版本快照（本次 23:55Z 重置为 v1.5.2，恰夹在 coder 交付与 P3 复验之间）；三源对齐不能假设持久，发布前须以 check_sync 实跑为准并核对 `.downloaded_at` 时点。
