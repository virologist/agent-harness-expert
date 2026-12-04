# 复验报告 — SUG-1/SUG-2 族谱扩围 · 独立对抗验证

| 项 | 值 |
|---|---|
| 验证人 | agent-harness-tester（P3，独立执行，不复用 coder 任何结果） |
| 验证对象 | CANON @ `5c9e9ba`（= 21ecfa6 主实现 → 4732411 归档 → 0052f95 format_spec 补收 → 5c9e9ba 归档），version 1.8.3 |
| 验证日期 | 2026-12-04 |
| 方法 | PK-guard-002 正/负/干扰探针独立构造（34 正样本 + 9 延迟位 + 35 位运算干扰）+ uv cpython-3.9.23 求值实测 27 片段 + 文案双源反查 + 双闸变异实验 + A/B 对照（9abd4dc 旧版）+ 门禁全套独立重跑 |
| 工件 | 全部在 /tmp/ahe-t3-sug/（探针脚本、uv 实测日志、变异镜像、venv-py39-tester、实测 JSON），CANON 验证后净态 |

---

## 1. 四态裁决

## ✅ 通过（阻断 0 / 缺陷 0 / 建议 3）

SUG-1/SUG-2 扩围真实有效且质量过硬：族谱全景表「该报」位独立构造 34 探针**全部命中且标签指向最内层位置**；「不该报」位（await/lambda 体/yield/yield from）全部不报且经 uv 3.9.23 实测导入不炸；位运算干扰 **35 种形态 0 误报**（独立枚举，超出 coder 自报的 33 种）；format_spec 位经 uv 独立实测**导入期即炸** + 检测器命中，coder「族谱外新增」声明属实；文案双道分流经源码构造点 grep + 运行时 note 逐行审计双源反查 0 违禁；全库 33 个 .py 零假阳性；门禁全套独立重跑全绿（run_tests 156/156 / pytest 156 / benchmark 16/16 且归档字节一致 / validate 0 errors / make gate rc=0 / uv 3.9.23 全链 rc=0 156/156 / 错误路径 rc=2 fail-closed）；双闸变异实验证明位置闸与类型性闸各自独立起效。发现的 3 条建议均为后续立项方向（Call 形态漏报 / 标签精度 / 归档刷新时点），不构成本轮交付缺陷。

---

## 2. 族谱对账（验证要求 1：逐位该报/实报）

### 2.1 「该报」位正样本（tester 独立构造，非复用 coder 用例源码）

probe_pos.py 实测：**该报 34 个，实报 34，漏报 0**。逐位对账（族谱全景表判定源 → 新实现实报标签）：

| 族谱判定源 | 探针形态 | 实报标签 | 结论 |
|---|---|---|---|
| G01 A类 | `MyT = int \| None` | 赋值表达式 | ✅ 保持 |
| G03 A类 | 类体 `a: object = int \| None` | 带注解赋值表达式 | ✅ 保持 |
| P01 A类 | `if (w := int \| None):` | 赋值表达式（walrus形态） | ✅ 保持（文案字节一致） |
| G06 C类→SUG-1 | `acc \|= int \| None` | 增强赋值表达式 | ✅ 新覆盖 |
| G07 C类→SUG-1 | `return int \| None` | 返回值表达式 | ✅ 新覆盖 |
| G08 C类→SUG-1 | `h(int \| None)` | 调用实参 | ✅ 新覆盖 |
| G09 D类 | `f(k=int \| None)` | 关键字实参 | ✅ 新覆盖 |
| G10 D类 | `d[int \| None]` | 下标表达式 | ✅ 新覆盖 |
| G11 D类 | `s[int \| None:2]` | 切片表达式 | ✅ 新覆盖 |
| G12 D类→SUG-2 | `def f(x=int \| None)` | 默认参数 | ✅ 新覆盖 |
| G13 D类→SUG-2 | `@deco(int \| None)` | 装饰器实参 | ✅ 新覆盖 |
| —（coder 自述） | `def f(*, k=int \| None)` | 关键字专用默认参数 | ✅ 新覆盖 |
| G14 意外覆盖→转正 | `(int\|None) == (int\|None)` | 比较表达式（2 条，两侧各一） | ✅ 精确化 |
| G15 意外覆盖→转正 | `f"{int \| None}"` | 格式化字符串插值表达式 | ✅ 精确化 |
| —（0052f95 新增） | `f"{v:{int \| None}}"` | 格式化字符串插值表达式 | ✅ 新覆盖（§4 独立实测） |
| —（扩围） | `int \| None`（裸语句） | 表达式语句 | ✅ 新覆盖 |
| —（扩围） | `1 if int\|None else 2` | 条件表达式 | ✅ 新覆盖 |
| G22 | `for x in (int\|None)` | 迭代表达式 | ✅ 新覆盖 |
| —（扩围） | `with (int\|None) as x` | 上下文表达式 | ✅ 新覆盖 |
| —（扩围） | `assert int \| None` | 断言表达式 | ✅ 新覆盖 |
| —（扩围） | `raise int \| None` | 异常表达式 | ✅ 新覆盖 |
| —（扩围） | `except (int \| None):` | 异常表达式 | ✅ 新覆盖（潜伏级，uv 实测导入不炸，§6 观察-1） |
| —（扩围） | `f = lambda x=int\|None: x` | 匿名函数默认参数 | ✅ 新覆盖（uv 实测**导入期炸**） |
| —（扩围） | 推导式 elt / genexp | 容器字面量元素表达式 | ✅ 新覆盖 |
| —（扩围） | 推导式条件位 `if y == (int\|None)` | 比较表达式 | ✅ 新覆盖 |
| —（扩围） | `class C(int\|None)` / `metaclass=int\|None` | 基类表达式 / 类定义关键字实参 | ✅ 新覆盖 |
| —（内层优先设计） | `f(g(int \| None))` | 调用实参（非外层） | ✅ 标签定位正确 |
| —（链式） | `Z = int \| str \| None` | 恰 1 条（内层 BitOr） | ✅ 不重复报 |
| —（目标位） | `d[int\|None] = 1` / `\|=` / `del` | 下标表达式 | ✅ 新覆盖（_scan_target） |

### 2.2 「不该报」位（延迟求值位，报即误报）

probe_neg.py 实测 9 形态 + uv 3.9.23 求值实证（eval39.py）：

| 探针位 | 检测 | uv 3.9.23 求值 | 判定 |
|---|---|---|---|
| G16 `await (int \| None)` | 不报 ✅ | **导入不炸**（实测 rc=0） | 不报合理（E 类判定保持） |
| G23 `lambda: (int \| None)` | 不报 ✅ | 导入不炸 | 不报合理 |
| G17 `yield int \| None` | 不报 ✅ | 导入不炸、迭代即炸 | 不报合理 |
| yield from | 不报 ✅ | 导入不炸 | 不报合理 |
| `async with (int\|None)` | 报「上下文表达式」 | **导入不炸**（实测 rc=0） | 潜伏级，报出=保守安全（§6 观察-2） |
| `async for x in (int\|None)` | 报「迭代表达式」 | **导入不炸** | 同上 |
| `lambda *, k=int\|None: k` | 报「匿名函数关键字专用默认参数」 | **导入期炸**（实测 TypeError） | **报出正确**（kwdefault 定义期求值，tester 探针初标「误报」经 uv 实测改判为正确覆盖） |

### 2.3 位运算干扰样本（coder 自称 33 种，tester 独立验证 35 种 0 误报）

`flags = READ | WRITE`、`x = a | b`、`d[k1] | d[k2]`、`"a" | "b"`、`{1} | {2}`、`[1] | [2]`、`(1,2)|(3,4)`、`1 | 2`、`m = RW | EXEC | OTHER`、`f"{1|2}"`、`f"{v:{1|2}}"`（format_spec 位）、`acc |= 1 | 2`、`return 1|2`、`yield 1|2`、`await (1|2)`、`h(1 | 2)`、默认参数/装饰器/调用实参位上的 `READ | WRITE`、`np.ndarray | None`（未知根）、`UNKNOWN | None`、`t.REQUIRED | 3`（非类型成员）、比较/切片/dict键/类基类/推导式条件/with/for/assert/raise/except 位上的 `1|2` 形态、`for x in range(1|2)` —— **35/35 全部 0 命中**。双闸变异实验（mutation.py，镜像目录隔离）证实两道闸独立起效：去类型性闸 → `flags=READ|WRITE` 误报 1 条；去位置闸（全树扫）→ 注解位/lambda 体/await 全误报；正常版全部 0。变异临时文件已清理，CANON 未触碰。

---

## 3. 文案双道分流反查（验证要求 2，双源复核）

**源一（运行时）**：note_probe.py 对 8 种表达式位 + 注解位逐行审计——表达式位 6 形态 note 原文全部为「…使用了 X|Y，3.9 无法求值；需改用 typing.Optional/Union 或提升最低版本到 3.10（from __future__ import annotations 对表达式无效）」，future 仅出现于否定语境；注解位 note 仅「使用 X|Y 注解但缺 from __future__ import annotations」，无 Optional/Union/3.10 字样；**违禁计数 0**。future 不抑制实验：表达式位加 future 后检测照报（与 uv 实测「加 future 仍炸」语义一致）；注解位加 future 后两道均静默。

**源二（源码 grep）**：文案构造点仅两处（`run_py39_smoke.py:757-758` 注解道、`run_py39_smoke.py:766-770` 表达式道），指令形态 grep「加 future/建议加」全脚本唯一命中在 `run_py39_smoke.py:295` docstring 注解道说明（非用户可见文案）。双源一致，无违规指引。

---

## 4. format_spec 位独立实测（验证要求 3，不以 coder 结论为准）

- **真实性**：uv cpython-3.9.23 实测 `v = 1; x = f"{v:{int | None}}"` → **导入期 TypeError 炸**（eval39.py 实录），双层嵌套 `f"{f'{v:{int|None}}':{int|None}}"` 同炸。coder「族谱外新增、导入期即炸」声明属实。
- **检测命中**：检测器报 1 条「格式化字符串插值表达式」，标签正确（`_sub_positions` 对 FormattedValue 收 `format_spec`，run_py39_smoke.py:482-487）。
- **A/B 对照**：旧版 9abd4dc 经赋值节点 ast.walk 下降也能命中该形态但误标「赋值表达式」；新版标签精确化。非回退，为定位精度提升。

---

## 5. 门禁全套独立重跑（验证要求 4/5/6）

| 命令 | rc | 关键输出 | 证据文件 |
|---|---|---|---|
| `python3 tests/run_tests.py`（/tmp cwd） | 0 | `结果: 通过 156 / 156，失败 0`；`test_union_eval_positions` 模块已登记 MODULES（run_tests.py:29），22 用例全 PASS | run_tests.log |
| `python3 -m pytest tests/ -q` | 0 | `156 passed in 29.93s` | pytest.log |
| `python3 evals/run_benchmark.py --version 1.8.3` | 0 | 16 PASS；落盘后 `git status/diff` **空 = 归档字节一致** | benchmark.log |
| `python3 scripts/validate_expert.py --json /tmp/...` | 0 | V1–V5 全 OK，`0 errors` | validate.log |
| `make gate` | 0 | `[gate] 4 道门禁全部通过` | make_gate.log |
| `run_py39_smoke.py --root CANON --venv /tmp/ahe-t3-sug/venv-py39-tester --json /tmp/...` | **0** | 解释器 = uv cpython-3.9.23-macos-aarch64，`--version => Python 3.9.23`；`gate.run_tests: rc=0, 结果=156/156（期望 156/156）`；0 errors 0 warnings | py39_smoke.log / py39-smoke-tester.json |
| 归档字段级比对 | — | `evals/results/py39-smoke.json`（git_head 定格 0052f95）vs tester 实测（HEAD 5c9e9ba）：**语义字段 diff = 0**，items 6 项逐项一致（PK-sync-001 正常形态） | — |
| `--prefer 3.9.6`（错误路径） | **2** | fail-closed：`exit_code=2（1 errors）`，拒绝放行系统 3.9.6 | py39_smoke_396.log |
| 3.9.6 兼容 | 0 | `/usr/bin/python3`（实测 Python 3.9.6）`py_compile` run_py39_smoke.py + test_union_eval_positions.py 通过 | — |
| 全 CANON 零假阳性 | — | tester 自写 canon_scan.py：33 个 .py，表达式道命中 0，`check_static_closure` notes=0 | canon_scan.py |
| 计数口径 | — | tester 独立清点：HEAD `def test_` 全库 156（test_union_eval_positions 22）；9abd4dc 基线 134；**134→156 = +22 与声明吻合**；README L3/L20「156/156、+22」与实测一致 | — |
| 收尾 | — | 验证中 `make gate` 曾刷新 `evals/results/validate_expert.json`（旧归档停留在 c98fdb6 时点），已 `git checkout` 还原；终态 `git status --short` 空 = 净态 | — |

---

## 6. 代码走查（验证要求 7）

- 白名单排除属实：`_sub_positions`（run_py39_smoke.py:427-505）对 `Await/Yield/YieldFrom` 返回 `[]`、Lambda 只收默认值不收体（:490-493）、注解三根不进表达式道（:443-444），与 uv 实测语义一致；`_scan_children` 兜底跳过 ast.arg/arguments 防双报（:647-648）；语句各分支处理完专属位后不重复下降，`f"{int|None} {int|None}"` 恰报 2 条无重复。
- 唯一类型性判据 `_is_typeish` 全位置共用，同判据 5 形态 × 5 位置矩阵判定一致（含 typing 别名 `t.Optional[int] | None` 经 `_typing_aliases` 收集后各位命中）。
- 未发现「求值位漏收」或「延迟位误收」的逻辑漏洞（34 正样本 + 9 延迟位 + 15 边缘形态实测无一错判）。

## 7. 发现清单

### 阻断（0）/ 缺陷（0）

无。

### 建议（3，均为后续立项方向，不构成本轮交付缺陷）

| # | 内容 | 依据 |
|---|---|---|
| SUG-5 | **`type(None) \| int`（Call 形态）漏报**：uv 3.9.23 实测**导入期即炸**，检测器 0 命中——`_is_typeish` 对 Call 节点（`type(None)`）返回 False。docstring 边界未声明此形态，属本轮 tester 独立猎捕新产出；立项与否交主理人裁决（保守纪律「宁漏勿假阳」下不扩 Call 集合亦可接受，但应 docstring 留痕）。 | §6 走查 + eval39_edge.py |
| SUG-6 | **except 一元组标签精度**：`except (int \| None,):` 实测导入不炸（潜伏级，报出=保守安全 ✓），但标签报「容器字面量元素表达式」——异常类型语境定位价值更高，可考虑 Tuple 在 except 语境下的标签特化（低优先级）。 | §2.2 + eval39_edge.py |
| SUG-7 | **validate_expert.json 归档时点滞后**：归档 git_head 停留在 c98fdb6（前轮时点），本轮 `make gate` 重跑即刷新——非本轮引入，建议 coder 下轮交付链按惯例随归档提交刷新，保持「归档 = 最新净态快照」口径。 | §5 收尾行 |

### 观察（不计建议）

- 观察-1：`async with/async for` 上下文位 uv 实测导入不炸、运行期炸，检测报出属**潜伏级保守安全**（族谱全景表 G02 同款判定），标签沿用 with_ctx/for_iter，行为一致非缺陷。
- 观察-2：`lambda *, k=int|None: k`（kwonly 默认值）uv 实测**导入期炸**，检测报「匿名函数关键字专用默认参数」正确——tester 初探针误标「误报」，经真实求值改判，kwdefault 覆盖闭环。
- 观察-3：A/B 对照中「lambda 默认/format_spec 计数相同」非回退：旧版经赋值下降误标泛化标签「赋值表达式」，新版精确到具体求值位标签。

---

## 8. 验证环境与独立性声明

- 全部探针、uv 实测、变异实验、门禁由 tester 独立执行：/tmp/ahe-t3-sug/（probe_pos/neg/edge.py、eval39/eval39_edge.py、note_probe.py、canon_scan.py、mutation.py、A/B 镜像、venv-py39-tester、实测 JSON 3 份、各命令日志）；被测模块只读 import，变异实验在镜像目录进行，CANON 零残留、终态净。
- 未复用、未转述 coder 的任何运行结果；coder 自报数字（156/156、16/16、134→156、format_spec 导入期炸、33 种 0 误报）全部被独立实测重新证实或超越（35 种）。tester 自身初判有误处（lambda kwdefault）亦以 uv 实测为准改判，不以任何一方结论为准。
- grep 空结果均经第二源（源码构造点审读 / 运行时 note 实测）复核，无单源结论。
