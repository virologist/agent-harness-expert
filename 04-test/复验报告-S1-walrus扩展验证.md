# 复验报告 — S-1 walrus（NamedExpr）检测扩展 · 独立对抗验证

| 项 | 值 |
|---|---|
| 验证人 | agent-harness-tester（P3，独立执行，不复用 coder 任何结果） |
| 验证对象 | CANON @ `9abd4dc`（= 3244291 fix + 9abd4dc 归档），version 1.8.3，ahead of origin 2 |
| 验证日期 | 2026-12-01 |
| 方法 | PK-guard-002 正/负/干扰探针 + 修复前后 A/B 对照（8540072 旧版）+ PK-guard-003 AST 族谱全景证伪（41 探针 + uv 3.9.23 求值实测 20 片段）+ 门禁全套独立重跑 |
| 工件 | 全部在 /tmp/ahe-t2/（探针脚本、日志、实测 JSON、venv），CANON 验证后净态 |

---

## 1. 四态裁决

## ✅ 通过（阻断 0 / 缺陷 0 / 建议 4）

S-1 修正真实有效且质量过硬：walrus 形态修复经 A/B 对照实证（旧版 8540072 在全部 walrus 探针命中 0，新版全部命中）、正/负/干扰三分类探针零失败、族谱 41 探针无一"不可解释"、门禁全套独立重跑全绿（run_tests 134/134 / pytest 134 / benchmark 16/16 / validate 0 errors / make gate rc=0 / uv 3.9.23 实测 rc=0）、README 口径与归档与实测三方一致、CANON 全库零假阳性、变异测试双向验证 `_EXPECTED_TESTS` 动态解析。发现的 4 条建议均为检测覆盖面的**后续立项方向**（漏报位），不构成本轮交付缺陷——且其中 2 条（默认参数位、装饰器实参位）超出 coder docstring 已声明边界，属族谱全景证伪的**新增产出**，正是本轮 tester 的独立职责所在。

---

## 2. P2 DoD 前置核验（P3 开工门槛）

逐条核验 coder 自查清单，全部通过，未触发返工：

| # | DoD 条目 | 核验方式 | 结果 |
|---|---|---|---|
| 1 | 代码真实可运行、无 stub/占位 | `git grep TODO\|FIXME\|XXX\|NotImplemented` 改动文件 rc=1（零命中）；全 CANON 仅 2 个 v1.8.2 时点 pre-existing 文件命中（check_design_doc 域，非本轮范围） | ✅ |
| 2 | 启动入口可执行 | `python3 scripts/run_py39_smoke.py`（独立实测）+ 全部 6 门禁真实跑通，日志无 fatal/未捕获异常 | ✅ |
| 3 | 端到端 happy path 真实留证 | 本报告 §4：全链命令 + rc + 计数，均 tester 独立执行 | ✅ |
| 4 | 错误路径用例 | `--prefer 3.9.6` → rc=2 fail-closed，报错文案明确拒绝（"绝不回退系统 3.9.6"），落盘 JSON `exit_code=2, all_pass=false, is_py39=null`（异常路径占位正确，无伪 False） | ✅ |
| 5 | 改动只保留任务相关 | `git show 3244291 --stat`：仅 README.md / run_py39_smoke.py / test_py39_smoke_gates.py 3 文件，9abd4dc 仅归档 1 文件，无范围蔓延 | ✅ |
| 6 | 内容含义 LLM/规则边界 | 本改动为确定性 AST 结构检测，规则方案符合例外条款 | ✅ |
| 7 | 写操作幂等 | benchmark 重跑落盘与归档**字节一致**（`git diff` 为空实证）；结果 JSON 固定路径覆盖式、无时间戳漂移 | ✅ |
| 8 | 凭证不进仓库 | `.gitignore` 覆盖运行时目录；改动文件无硬编码凭证（`_DEFAULT_UV` 为本机工具路径，同仓库既有先例） | ✅ |
| 9 | 不在 coder 阶段建 04-test | `git show --stat` 两提交均无 04-test/ 路径 | ✅ |

## 3. Mode 2 跨 P 核验（P3-4）

`.harness-kb/mode2-log.md` 最后一条 = 2026-11-30T09:04:41Z（R3 轮 D15），**S-1 期间（12-01）零新增告警**；历史条目均为已闭环的修复记录（含修复后变异复测证据），无未消解的 D12/D15/D16。无「编码期发现」需纳入。

---

## 4. 门禁全套独立重跑（tester 独立执行证据，第 6 条）

所有产物重定向 /tmp（PK-release-002），CANON 全程净态。逐命令真实证据：

| 命令 | rc | 关键输出 | 证据文件 |
|---|---|---|---|
| `python3 tests/run_tests.py`（/tmp cwd） | 0 | `结果: 通过 134 / 134，失败 0`，PASS 行数=134 | run_tests_full.log |
| `python3 -m pytest tests/ -q` | 0 | `134 passed in 12.30s` | pytest_full.log |
| `python3 evals/run_benchmark.py --version 1.8.3` | 0 | 16 个 PASS；落盘与归档**字节一致**（git diff 空） | benchmark.log |
| `python3 scripts/validate_expert.py --json /tmp/...` | 0 | `0 errors`，V1–V5 全 OK | validate.log |
| `make gate`（CANON 根） | 0 | `[gate] 4 道门禁全部通过`（134/134 + pytest 134 + benchmark + validate 0 errors） | make_gate.log |
| `python3 scripts/run_py39_smoke.py --root CANON --venv /tmp/ahe-t2/venv-py39-tester --json /tmp/ahe-t2/py39-smoke-tester.json` | **0** | `[OK] ×6`，`134/134（期望 134/134）`，all_pass=True，0 errors 0 warnings；解释器 = uv cpython-3.9.23-macos-aarch64，`--version => Python 3.9.23` | py39_smoke.log / py39-smoke-tester.json |
| `--prefer 3.9.6`（错误路径） | **2** | fail-closed 拒绝：`'Python 3.9.6' 不是主口径 3.9.23 … 拒绝放行` | py39_smoke_396.log |
| 3.9.6 兼容（第 9 条） | 0 | `/usr/bin/python3 -m py_compile` 两个改动文件通过（系统 3.9.6） | — |
| 收尾 | — | `git status --short` 空 = **净态**；ahead of origin 2（未 push 未动 tag，与任务单一致） | — |

门禁出口只有 0/1/2 三种，不可信结果（uv 失败/超时/版本不符）绝不静默降级——错误路径探针实证了 2 分支真实可达。

## 5. S-1 验收逐条（验收 1–6）

### 验收 1：正样本（walrus 全上下文必须报出 + 文案纪律）✅

41 探针脚本（/tmp/ahe-t2/probe_s1.py）实测，全部命中且带 `（walrus形态）` 标注：

| 上下文 | 探针 | 实测 |
|---|---|---|
| 模块级 | `if (w := int | None):` | 命中 1 条 |
| 函数级 | `def f(): if (w := int | None):` | 命中 1 条 |
| 类体 | `class C: if (w := int | None):` | 命中 1 条 |
| while | `while (w := int | None): break` | 命中 1 条 |
| comprehension | `[y for x in data if (y := x) or (z := int | None)]` | 命中 2 条（含非 walrus 的 `(z := …)`） |
| BoolOp 嵌套 | `if (w := int | None) or flag:` | 命中 1 条 |
| 嵌套 walrus | `if (w := (q := int | None)):` | 命中 2 条（两个 NamedExpr 各 1） |

文案纪律（独立反查 + future import 不抑制实验）：
- note 实测原文：`bad.py: 第 1 行赋值表达式（walrus形态）使用了 X|Y，3.9 无法求值；需改用 typing.Optional/Union 或提升最低版本到 3.10（from __future__ import annotations 对表达式无效）`
- 指向 Optional/Union ✓ / 给出升 3.10 ✓ / 明示"对表达式无效" ✓ / 标注 walrus 形态 ✓
- **否定语境反查**：全文 future 仅出现 1 次且在「对表达式无效」否定语境；无任何「加 future」修复指引 ✓
- **future 不抑制实验**（uv 3.9.23 实测）：同一 walrus 代码加 `from __future__ import annotations` 后**依然 TypeError 炸**（rc≠0），检测器照报——证明"future 对表达式无效"文案与 3.9 真实语义一致，检测不受 future 干扰 ✓

### 验收 2：负样本不报 ✅

`if (w := f(x)):` / `if (n := len(data)) > 10:` / `while (r := read()):` / `g(a) | h(b)`（赋值位）全部 0 命中（N01–N04）。

### 验收 3：干扰样本不报 ✅

`if (flags := READ | WRITE):`（IntEnum 形态）/ `if (m := RW | EXEC | OTHER):` / `if (x := 1 | 2):` / `if (s := "a" | "b"):` / `x = 1 | 2` 全部 0 命中（D01–D04）——类型性判据（宁漏勿假阳）有效。

### 验收 4：Assign 位与 walrus 位判定一致性 ✅

机械化同判验证 7 组表达式（int|None、t.Optional[int]|None、typing.Union[int,str]|None、dict[str,int]|None、1|2、UNKNOWN_NAME|None、np.ndarray|None）：**两形态判定 7/7 一致**（类型性同报、非类型性同不报），共用单一 `_is_typeish` 判据无漂移。

### 验收 5：全 CANON 零假阳性 ✅

独立全库扫描（tester 自写脚本，非复用测试用例）：32 个 .py 文件，表达式道命中 0、`check_static_closure` 全链 notes=0。

### 验收 6：A-1/A-2 既有用例回归不变 ✅

8 条 A-1/A-2 用例在独立 `run_tests.py` 全量跑中全部 PASS（清单见 §4 证据文件），行为无回归；A/B 对照同时证实旧版对 A-1 场景（`MyT = int | None`）命中能力保持（旧=1 新=1）、干扰抑制保持（`x = 1 | 2` 两版均 0）。

### A/B 对照（PK-guard-002 纪律，超验收单的加固证据）✅

8540072 旧版 vs 3244291 新版，同一探针集：walrus 5 形态**旧全 0 / 新全命中**——修复真实生效，非测试绿灯假象。

---

## 6. 族谱全景表（PK-guard-003，41 探针 + uv 3.9.23 求值实证）

判定列图例：**A=检测覆盖**（表达式道接住）/ **B=双道协同**（注解道接住，文案正确）/ **C=已声明漏报**（coder docstring 留痕）/ **D=新增发现漏报**（本验证首证，docstring 未声明）/ **E=不报合理**（3.9 求值不炸）。求值列 = uv cpython-3.9.23 实测。

### A 类：检测覆盖（X|Y 在 3.9 求值会炸，且检测器报出）

| 探针位 | 源码形态 | 检测 | 3.9 求值 | 判定 |
|---|---|---|---|---|
| Assign/模块级 (G01) | `MyT = int | None` | 报 | **导入即炸** TypeError | 覆盖合理 |
| Assign/函数级 (G02) | 函数体 `MyT = int | None` | 报 | 导入不炸（调用时才炸） | 覆盖合理（潜伏级，报出偏保守安全） |
| AnnAssign 带值 (G03) | `class C: a: object = int | None` | 报 | 导入即炸 | 覆盖合理 |
| NamedExpr 全上下文 (P01–P06,G22) | `if (w := int | None):` 等 | 报（带 walrus 标注） | **导入即炸** | 覆盖合理（本轮 S-1 交付） |
| 链式三联合 (G24) | `Z = int | str | None` | 报 | 导入即炸 | 覆盖合理 |
| *意外覆盖：Compare 位 (G14) | `x = (int|None) == (int|None)` | 报（经 Assign.value 下降） | 导入即炸 | 覆盖合理（下降式收集副产物） |
| *意外覆盖：f-string (G15) | `msg = f"{int | None}"` | 报（同上） | 导入即炸 | 覆盖合理 |
| *意外覆盖：IfExp/BoolOp/Starred/TuplePack (G18/G19/G20/G21) | 各赋值位嵌套形态 | 报（同上） | 导入即炸 | 覆盖合理 |

*注：意外覆盖依赖"外面套赋值节点"——裸形态（如 `print(int|None)` 调用位）不受覆盖，见 C/D 类。

### B 类：双道协同（表达式道不接、注解道 `_uses_union_annotation` 接住）

| 探针位 | 检测 | 3.9 求值 | 判定 |
|---|---|---|---|
| 类体裸注解 (G04) `class C: a: int | None` | 注解道报：「缺 future import」 | **炸**；但**加 future 后不炸**（3.9.23 实测 rc=0） | 双道协同正确——该位 future 是**有效**修复，文案给 future 指引恰恰正确 |
| 模块级裸注解 (G05) `a: int | None` | 同上 | 同上 | 同上 |
| 裸注解+future (G25) | 两道均不报 | 不炸（3.9.23 实测） | 不报合理 |
| 语法层兜底 | 3.9.6 compileall 通过 | — | 与"裸注解语法合法、仅求值受 future 影响"的分层一致 |

### C 类：已声明漏报（coder docstring 边界留痕，复核属实）

| 探针位 | 检测 | 3.9 求值 | 判定 |
|---|---|---|---|
| AugAssign (G06) `acc \|= int | None` | 不报 | **导入即炸**（3.9.23 实测） | 漏报需立项（SUG-1）——炸点在导入期，危害同级于 S-1 目标形态 |
| Return 位 (G07) `return int | None` | 不报 | 导入不炸、**调用即炸** | 漏报需立项（潜伏型，SUG-1 一并） |
| 调用实参位 (G08) `h(int | None)` | 不报 | **调用即炸** | 已声明（docstring 如实留痕），随 SUG-1 一并立项 |

### D 类：新增发现漏报（本验证首证，coder docstring 未点名）

| 探针位 | 检测 | 3.9 求值（3.9.23 实测） | 判定 |
|---|---|---|---|
| **默认参数位 (G12)** `def f(x=int | None)` | 不报 | **def 行求值即炸**（导入期） | **漏报需立项（SUG-2）**——炸点在导入期，与 S-1 目标危害同级，docstring 未声明 |
| **装饰器实参位 (G13)** `@deco(int | None)` | 不报 | **装饰时即炸**（导入期） | **漏报需立项（SUG-2）**——同上 |
| 关键字实参 (G09) / 下标位 (G10) / 切片位 (G11) `d[int|None]` / `s[int|None:2]` | 不报 | 调用/求值即炸 | G08 已声明位的同族延伸（同属立即求值调用语境），docstring 未逐一点名，随 SUG-1 一并 |

### E 类：不报合理（求值不炸或延迟求值，检测器不报 = 正确）

| 探针位 | 检测 | 3.9 求值 | 判定 |
|---|---|---|---|
| await 位 (G16) `await (int | None)` | 不报 | **导入不炸**（协程体延迟执行，3.9.23 实测 import ok） | 不报合理（潜伏缺陷属更深层的调用图分析，超出本守卫"导入求值"使命） |
| lambda 体 (G23) `lambda: (int | None)` | 不报 | **导入不炸**（调用时才求值） | 不报合理（同上） |
| yield 位 (G17) `yield int | None` | 不报 | 导入不炸、迭代即炸 | 边界可解释（潜伏型），若扩围可随 SUG-1 一并评估 |

### 族谱小结

- 检测器覆盖边界与 docstring 声明**逐条相符，无夸大**；发现的"新漏报"（G12/G13）不属于 docstring 声明过的边界，属全景证伪的新产出。
- 覆盖哲学自洽：**"导入期会炸的赋值/绑定形态"已全接（Assign/AnnAssign/NamedExpr + 裸注解双道），"延迟求值形态"如实不报**。扩围建议见 §8。

---

## 7. 口径与归档一致性（验收 7/8/9）

### 7. README 134 口径与实际一致 ✅

- README 第 3 行 `pytest 134/134`、第 20 行 `134/134 通过（… S-1 walrus 纳入 +5）`；
- 实测：`run_tests.py` 134/134、pytest 134 passed、全库 `def test_` 计数=134；
- 基线核验：8540072 时点各模块 `def test_` 合计=**129**（gates 模块 10），HEAD=**134**（gates 模块 15，+5 恰为新用例数）——「活口径 129→134」声明与事实吻合；
- validate_expert V4 门禁（结构性，锚 `**pytest**` label 非数字）与 V5 版本行在 134 字样存在性检验中不受影响（见 7.3 变异期间实测）。

### `_EXPECTED_TESTS` 动态解析跟涨/跟跌（变异测试）✅

| 变异 | 实测 | 还原 |
|---|---|---|
| A：追加 `test_zz_tester_mutation_probe` | 期望计数跟随 **135/135**，`run_tests` 实跑 135/135 rc=0 | `git checkout` 后 git status 净 |
| B：静默 `test_s1_walrus_bitwise_distractor_not_reported`（改名去 test_ 前缀） | 期望计数跟随 **133/133**，`run_tests` 实跑 133/133 rc=0 | 同上，并复核基线 134/134 rc=0 |
| C（错误路径）：`MODULES = 42` 畸形源 | （既有用例 `test_expected_test_summary_raises_on_broken_source` 在全量跑中 PASS：抛 ValueError 点名 MODULES，无 0 兜底） | — |

判据跟随被守卫对象（PK-schema-003 镜像场景）双向成立；变异全程 CANON 无残留。

### 8. 归档一致性 ✅

`evals/results/py39-smoke.json`（9abd4dc）与 tester 实测（/tmp/ahe-t2/py39-smoke-tester.json）字段级比对：

| 字段 | 归档 | 实测 | 一致 |
|---|---|---|---|
| git_head | `3244291…b65` | `9abd4dc…f60`（=当前 HEAD） | ✅ 归档定格 3244291 与声明一致；实测写当时 HEAD=9abd4dc，两者**语义一致**（归档在 3244291 提交后、归档提交 9abd4dc 前采集，PK-sync-001 状态依赖字段的正常形态） |
| exit_code / all_pass | 0 / true | 0 / true | ✅ |
| version / interpreter_version | 1.8.3 / Python 3.9.23 | 1.8.3 / Python 3.9.23 | ✅ |
| items 6 项 id 与 detail | — | — | ✅ 逐项一致（gate.run_tests detail 字节级相同：`rc=0, 结果=134/134（期望 134/134）`） |
| 语义字段 diff（排除 captured_at/git_head） | — | — | **无差异** |

归档是真实 uv 3.9.23 运行的忠实快照，非手工拼造。

### 9. 3.9 兼容 ✅

`/usr/bin/python3`（实测 `Python 3.9.6`）`-m py_compile` 两个改动文件 rc=0；uv 3.9.23 全链 rc=0（§4）。

---

## 8. 发现清单

### 阻断（0）

无。

### 缺陷（0）

无。

### 建议（4，均为后续立项方向，不构成本轮交付缺陷）

| # | 内容 | 依据 |
|---|---|---|
| SUG-1 | **表达式判定族谱扩围**：AugAssign（`acc \|= int \| None`，3.9.23 实测**导入即炸**）、Return 位、调用实参/关键字实参/下标/切片位（求值即炸或调用即炸）。docstring 已如实声明边界（如实留痕 ✓），扩围与否交主理人裁决；实现上 AugAssign 可用与 NamedExpr 同款 elif（`node.value`），实参/下标位需新的收集根。 | §6 C 类 + G09–G11 |
| SUG-2 | **默认参数位与装饰器实参位漏报**（本验证首证）：`def f(x=int | None)` 与 `@deco(int | None)` 在 3.9.23 下 **def/装饰时（导入期）即炸**，危害同级于 S-1 目标形态，但两道检测均不接、docstring 亦未声明。建议与 SUG-1 同批立项（可共用"表达式求值点"收集根）。 | §6 D 类 |
| SUG-3 | 意外覆盖（Compare/f-string/IfExp/BoolOp/Starred/TuplePack 经赋值节点下降命中）是行为副产物而非设计承诺，建议在 docstring 或测试中以一行注释定性，防后续重构时被误当冗余删除。 | §6 A 类注 |
| SUG-4 | tests/ 存在 2 个 pre-existing 文件含 TODO/FIXME 字样（check_design_doc 域，v1.8.2 时点遗留）：非本轮范围、不影响本交付；若做全库"零 TODO"口径需另行清理。 | §2 DoD-1 |

---

## 9. 验证环境与独立性声明

- 全部门禁与探针由 tester 独立执行：/tmp/ahe-t2/（probe_s1.py + 输出、eval39.py + 输出、A/B 镜像、各命令日志、venv-py39-tester、3 份实测 JSON）；被测模块只读 import，未修改任何 CANON 文件；变异测试的临时改动已全部 `git checkout` 还原并复核净态。
- 未复用、未转述 coder 的任何运行结果；coder 自报数字（134/134、16/16、129→134、git_head 3244291）全部被独立实测重新证实。
- 已知结构性事实（任务单声明，未重复立项）：sync-check.json 归档为 8540072 净态时点、MIRROR 落后 2 commit——净态探针属 P4 交付链动作，不在本轮范围。
- 本轮 learnings 候选：见回传 summary。
