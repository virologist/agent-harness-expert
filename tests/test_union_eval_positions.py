"""求值期 X|Y（PEP 604）检测的「求值位族谱」专测（SUG-1 / SUG-2 扩围）。

背景（复验报告 S-1 §6 族谱全景表 · 41 探针 + uv 3.9.23 真实求值实测 20 片段）：
  旧实现只收集「赋值语句的 value」（Assign / AnnAssign / NamedExpr 三根），
  漏掉大量**导入期/调用期即炸**的求值位：
    - SUG-2 首证：默认参数位 ``def f(x=int | None)``、装饰器实参位
      ``@deco(int | None)`` 在 3.9.23 下 **def/装饰时（导入期）即炸**，
      危害同级于赋值位，但两道检测均不接、docstring 亦未声明；
    - SUG-1：AugAssign 位 ``acc |= int | None``（实测导入即炸）、return 位、
      调用实参位、关键字实参位、下标位、切片位等。

  本模块把「哪些位该报 / 哪些位不该报」固化为可独立核对的用例矩阵，让族谱
  覆盖面可被逐条核对（PK-guard-003：守卫的证伪样本必须覆盖目标 AST 节点族谱，
  单测全绿 ≠ 覆盖面完整）。

设计纪律（与实现同构）：
  - **两道闸**：位置闸（求值位白名单）+ 类型性闸（_is_typeish）。两条都不可绕过。
  - **正负 A/B 对照**：同一形态在「求值位」报、在「延迟求值位」不报。
  - **文案双道分流**（PK-guard-005）：表达式位指 Optional/Union 或升 3.10，
    future 只允许出现在否定语境；注解位指 future，且不得出现 Optional 指引。
"""
from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

from _harness import Workspace, contains, eq, is_true, not_contains

REPO_ROOT = Path(__file__).resolve().parents[1]
SMOKE = REPO_ROOT / "scripts" / "run_py39_smoke.py"

_spec = importlib.util.spec_from_file_location("run_py39_smoke_sug", SMOKE)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["run_py39_smoke_sug"] = _mod
_spec.loader.exec_module(_mod)


def _hits(src: str) -> list[str]:
    return _mod._union_expression_hits(ast.parse(src))


def _closure_notes(src: str) -> list[str]:
    """把源码放进临时工作区，跑 check_static_closure 取 note（文案反查用）。"""
    ws = Workspace()
    try:
        ws.write("probe.py", src)
        return _mod.check_static_closure(ws.path)
    finally:
        ws.cleanup()


# ---------------------------------------------------------------------------
# 一、正样本矩阵：每个求值位一条（族谱全景表 §6 的 A/C/D 类「该报」位）
# ---------------------------------------------------------------------------

# (位置名, 源码, 期望命中位置标签)
_POSITIVE_SITES = [
    ("赋值位", "MyT = int | None\n", "赋值表达式"),
    ("带注解赋值位", "class C:\n    a: object = int | None\n", "带注解赋值表达式"),
    ("增强赋值位", "acc = 0\nacc |= int | None\n", "增强赋值表达式"),
    ("walrus 位", "if (w := int | None):\n    pass\n", "赋值表达式（walrus形态）"),
    ("表达式语句位", "int | None\n", "表达式语句"),
    ("返回值位", "def f():\n    return int | None\n", "返回值表达式"),
    ("默认参数位", "def f(x=int | None):\n    pass\n", "默认参数"),
    ("关键字专用默认参数位", "def f(*, k=int | None):\n    pass\n", "关键字专用默认参数"),
    ("装饰器实参位", "@deco(int | None)\ndef f():\n    pass\n", "装饰器实参"),
    ("调用实参位", "h(int | None)\n", "调用实参"),
    ("关键字实参位", "f(k=int | None)\n", "关键字实参"),
    ("容器字面量元素位", "[int | None]\n", "容器字面量元素表达式"),
    ("字典字面量键位", "{int | None: 1}\n", "字典字面量键表达式"),
    ("字典字面量值位", "{1: int | None}\n", "字典字面量值表达式"),
    ("下标位", "d[int | None]\n", "下标表达式"),
    ("切片位", "s[int | None:2]\n", "切片表达式"),
    ("比较位", "x = (int | None) == (int | None)\n", "比较表达式"),
    ("格式化字符串插值位", 'msg = f"{int | None}"\n', "格式化字符串插值表达式"),
    ("格式化字符串格式说明位", 'v = 1\nmsg = f"{v:{int | None}}"\n', "格式化字符串插值表达式"),
    ("条件表达式位", "x = 1 if int | None else 2\n", "条件表达式"),
    ("迭代表达式位", "for x in (int | None):\n    pass\n", "迭代表达式"),
    ("上下文表达式位", "with (int | None) as x:\n    pass\n", "上下文表达式"),
    ("断言表达式位", "assert int | None\n", "断言表达式"),
    ("异常表达式位", "raise int | None\n", "异常表达式"),
    ("匿名函数默认参数位", "f = lambda x=int | None: x\n", "匿名函数默认参数"),
    # 推导式条件位：内层 walrus 的标签优先（内层优先设计）——「赋值表达式（walrus形态）」
    ("推导式条件位", "vals = [y for x in data if (y := x) or (z := int | None)]\n",
     "赋值表达式（walrus形态）"),
]


def test_sug_positive_every_eval_site_is_reported():
    """正样本：每个求值位都必须报出，且命中标签指向**该位**（内层优先）。"""
    for site, src, expected_label in _POSITIVE_SITES:
        hits = _hits(src)
        is_true(len(hits) > 0, f"{site} 正样本必须报出: {src!r}（实际: {hits}）")
        is_true(
            any(expected_label in h for h in hits),
            f"{site} 命中标签应为 {expected_label!r}，实际: {hits}",
        )


def test_sug_sug2_default_and_decorator_are_reported():
    """SUG-2 首证两条（危害同级于赋值位，3.9.23 导入期即炸）必须报出。

    这两条是本轮扩围的立项依据——旧实现完全漏报且 docstring 未声明。
    """
    for src, site in (("def f(x=int | None):\n    pass\n", "默认参数"),
                      ("@deco(int | None)\ndef f():\n    pass\n", "装饰器实参")):
        hits = _hits(src)
        is_true(len(hits) == 1, f"{site} 应恰好命中 1 条，实际 {len(hits)}: {hits}")
        contains(hits[0], site, f"{site} 命中标签必须点名该位置")


def test_sug_augassign_import_time_bomb_is_reported():
    """SUG-1 增强赋值位：3.9.23 实测**导入即炸**（危害同级），必须报出。"""
    hits = _hits("acc = 0\nacc |= int | None\n")
    is_true(len(hits) == 1, f"增强赋值位应恰好命中 1 条，实际 {hits}")
    contains(hits[0], "增强赋值", "命中标签必须点名增强赋值位")


def test_sug_chain_union_reported_once_per_site():
    """链式三联合 ``int | str | None``：内层 BitOr 先命中，报告一条。"""
    hits = _hits("Z = int | str | None\n")
    is_true(len(hits) == 1, f"链式三联合应命中 1 条，实际 {hits}")


def test_sug_nested_call_argument_takes_inner_label():
    """内层优先：``f(g(int | None))`` 报「调用实参」而非外层标签（定位价值）。"""
    hits = _hits("f(g(int | None))\n")
    is_true(len(hits) == 1, f"嵌套调用应命中 1 条，实际 {hits}")
    contains(hits[0], "调用实参", "内层实参位标签应优先")


def test_sug_fstring_format_spec_is_covered():
    """f-string 的 format_spec 位（``f"{v:{int | None}}"``）也须覆盖。

    3.9.23 实测 format_spec 位**导入期即炸**（TypeError），但它不在
    FormattedValue.value 上——只收 value 会漏报此位。本条是独立猎捕
    （不复用实现者用例集）发现的族谱外新增位。
    """
    hits = _hits("v = 1\nx = f\"{v:{int | None}}\"\n")
    is_true(len(hits) == 1, f"f-string format_spec 位须命中 1 条，实际 {hits}")
    contains(hits[0], "格式化字符串", "命中标签须为格式化字符串插值位")


# ---------------------------------------------------------------------------
# 一之二、潜伏级位（导入期不炸、运行期炸）：报出属「偏保守安全」，不算误报
# ---------------------------------------------------------------------------
# 判据依据（S-1 族谱全景表 G02 行）：函数体赋值位「导入不炸（调用时才炸）」
# 判定为「覆盖合理（潜伏级，报出偏保守安全）」。同理，下列位导入期不炸但
# 运行时必炸 → 报出正确，不属误报。
_LATENT_SITES = [
    ("函数体赋值位", "def f():\n    MyT = int | None\n"),
    ("嵌套函数默认值", "def outer():\n    def inner(x=int | None):\n        pass\n"),
    ("except 异常类型位", "try:\n    pass\nexcept (int | None):\n    pass\n"),
    ("assert 消息位", "assert True, int | None\n"),
    ("return 位", "def f():\n    return int | None\n"),
    ("生成器表达式位", "x = (int | None for _ in range(3))\n"),
]


def test_sug_latent_sites_reported_as_conservative_alarm():
    """潜伏级位：3.9 导入期不炸但运行期炸 → 报出属保守安全，非误报。

    依据族谱全景表 G02：函数体赋值位「导入不炸、调用时才炸」判定为
    「覆盖合理（潜伏级，报出偏保守安全）」——本条把该判定扩展到其余
    潜伏位，避免后人把它们误当误报而「弱化」实现。
    """
    for site, src in _LATENT_SITES:
        hits = _hits(src)
        is_true(len(hits) > 0, f"{site} 潜伏位应报出（保守安全）: {src!r}（实际: {hits}）")


def test_sug_latent_vs_delayed_distinction():
    """区分「潜伏位（报）」与「延迟位（不报）」：判据是**守卫的求值范围**。

    潜伏位 = X|Y 表达式本身在 3.9 必炸，只是求值时机延后到调用/运行期
    → 报出（保守安全）；
    延迟位 = await 操作数 / lambda 体 / yield 值——这些位在 3.9 属于
    **语法上完全合法**的延迟求值构造（导入期连求值都不发生），
    且属「调用图分析」范畴 → 不报（族谱全景表 E 类）。
    """
    # 潜伏位：报
    is_true(len(_hits("def f():\n    return int | None\n")) == 1,
            "return 位属潜伏位，须报出")
    # 延迟位：不报
    is_true(len(_hits("async def f():\n    await (int | None)\n")) == 0,
            "await 操作数属延迟位，须不报")
    is_true(len(_hits("f = lambda: (int | None)\n")) == 0,
            "lambda 体属延迟位，须不报")


# ---------------------------------------------------------------------------
# 二、负样本：延迟求值位（3.9 实测导入不炸，报了是误报）
# ---------------------------------------------------------------------------

# (位置名, 源码)
_NEGATIVE_DELAYED = [
    ("await 操作数位", "async def f():\n    await (int | None)\n"),
    ("lambda 体位", "f = lambda: (int | None)\n"),
    ("yield 表达式位", "def f():\n    yield int | None\n"),
]


def test_sug_negative_delayed_eval_sites_not_reported():
    """负样本：await / lambda 体 / yield —— 3.9 导入期**不炸**，报即误报。

    族谱全景表 E 类判定「不报合理」：这些位属潜伏缺陷 + 调用图分析范畴，
    超出本守卫「导入期求值即炸」的使命。
    """
    for site, src in _NEGATIVE_DELAYED:
        hits = _hits(src)
        is_true(len(hits) == 0, f"{site} 不得报出（导入期不炸）: {src!r}（实际: {hits}）")


def test_sug_negative_await_lambda_ab_contrast():
    """正负 A/B 对照：同一 X|Y 表达式，放到「立即求值位」报、放到「延迟位」不报。

    这条对照证明守卫的判定依据是**求值时机**而非表达式形态——正是族谱全景表
    A 类 vs E 类的分界。
    """
    expr = "int | None"
    eager = _hits(f"def f(x={expr}):\n    pass\n")     # 默认参数：定义期求值
    lazy = _hits(f"f = lambda: ({expr})\n")             # lambda 体：调用期求值
    is_true(len(eager) == 1, f"立即求值位必须报出，实际 {eager}")
    is_true(len(lazy) == 0, f"延迟求值位必须不报，实际 {lazy}")


# ---------------------------------------------------------------------------
# 三、干扰样本：位置闸与类型性闸双防（合法位运算不得误报）
# ---------------------------------------------------------------------------

# (说明, 源码)
_DISTRACTORS = [
    ("枚举位运算", "flags = READ | WRITE\n"),
    ("多枚举位运算", "m = RW | EXEC | OTHER\n"),
    ("整数位运算", "x = 1 | 2\n"),
    ("字符串位运算", 's = "a" | "b"\n'),
    ("变量位运算", "a = 1\nb = 2\nc = a | b\n"),
    ("未知根属性", "import numpy as np\nv = np.ndarray | None\n"),
    ("未知名字", "UNKNOWN_NAME | None\n"),
    ("typing 非类型成员", "import typing as t\nn = t.REQUIRED_LINES | 3\n"),
    ("立即求值位上的合法位运算", "def f(x=READ | WRITE):\n    pass\n"),
    ("调用实参位上的合法位运算", "h(READ | WRITE)\n"),
    ("装饰器位上的合法位运算", "@deco(READ | WRITE)\ndef f():\n    pass\n"),
]


def test_sug_distractors_not_reported_in_any_position():
    """干扰样本：即便落在「危险位」，非类型性 BitOr 一律不报（类型性闸）。"""
    for desc, src in _DISTRACTORS:
        hits = _hits(src)
        is_true(len(hits) == 0, f"干扰样本不得报出（{desc}）: {src!r}（实际: {hits}）")


def test_sug_position_gate_and_typeish_gate_both_required():
    """双闸独立性：位置闸与类型性闸缺一都会放行，验证两道闸都在起作用。

    - 去掉类型性闸 → 危险位上的 ``READ | WRITE`` 会误报（故干扰样本须 0 命中）；
    - 去掉位置闸 → 全树扫描会把「类型性但非求值位」的情形误报（故注解位
      与 lambda 体须 0 命中）。
    """
    # 位置闸：类型性成立但位置不成立 → 不报
    is_true(len(_hits("from __future__ import annotations\n"
                       "def f(x: int | None) -> str | None:\n    return x\n")) == 0,
            "注解位由注解道管辖，表达式道不得越界")
    # 类型性闸：位置成立但类型性不成立 → 不报
    is_true(len(_hits("h(READ | WRITE)\n")) == 0,
            "求值位上的非类型性 BitOr 不得报出（类型性闸）")


def test_sug_typeish_judgement_shared_across_all_sites():
    """同判据纪律：同一表达式放在任意求值位，判定结果必须一致。

    复用单一 _is_typeish，不得各位置另写一套判据（防两套判据漂移）。
    注意 ``t.Optional[int] | None`` 需要 ``import typing as t`` 提供别名——
    别名不在导入上下文里时 ``t`` 是未知名字 → 判负（宁漏勿假阳）。
    """
    for expr, expected in (("int | None", True),
                            ("Optional[int] | None", True),
                            ("1 | 2", False),
                            ("UNKNOWN_NAME | None", False),
                            ("np.ndarray | None", False)):
        for site, src in (
            ("assign", f"MyT = {expr}\n"),
            ("default", f"def f(x={expr}):\n    pass\n"),
            ("decorator", f"@deco({expr})\ndef f():\n    pass\n"),
            ("call_arg", f"h({expr})\n"),
            ("subscript", f"d[{expr}]\n"),
        ):
            hits = _hits(src)
            is_true(bool(hits) == expected,
                    f"表达式 {expr!r} 在 {site} 位判定应为 {expected}，实际 {hits}")


def test_sug_typing_alias_form_detected_at_all_sites():
    """typing 别名形态（``import typing as t`` → ``t.Optional[int] | None``）
    在各求值位均须命中——别名由 _typing_aliases 静态收集，是类型性闸的一部分。"""
    for site, src in (
        ("assign", "import typing as t\nMyT = t.Optional[int] | None\n"),
        ("default", "import typing as t\ndef f(x=t.Optional[int] | None):\n    pass\n"),
        ("call_arg", "import typing as t\nh(t.Optional[int] | None)\n"),
    ):
        hits = _hits(src)
        is_true(len(hits) == 1, f"{site} 位 typing 别名形态须命中 1 条，实际 {hits}")


def test_sug_true_positive_classification():
    """真阳性分类：类型性成立 ⇒ 报出，这些形态在 3.9 **真的炸**（非误报）。

    本组是独立猎捕的产物——初看像「位运算干扰样本」（int|int、typing.List|None、
    None|None 等），但其操作数确为类型性，且 uv 3.9.23 实测全部 TypeError ⇒
    报出是**真缺陷检测**。把它们当干扰样本会诱导后人「弱化」类型性闸。
    """
    for src in ("x = int | int\n",
                "x = int | str\n",
                "import typing\nx = typing.List | None\n",
                "import typing\nx = typing.List | typing.Dict\n",
                "import typing\nx = typing.Optional | typing.Any\n",
                "import typing\nx = typing.List[int] | None\n",
                "x = None | None\n",
                "x = None | int\n"):
        hits = _hits(src)
        is_true(len(hits) > 0, f"类型性成立的 X|Y 须报出（3.9 真炸）: {src!r}")


# ---------------------------------------------------------------------------
# 四、文案双道分流（PK-guard-005：两道指引相反，互为禁令）
# ---------------------------------------------------------------------------

def test_sug_expression_note_points_to_optional_or_310():
    """表达式位文案：指 Optional/Union 或升 3.10，并明示 future 对表达式无效。"""
    for src in ("MyT = int | None\n",
                "def f(x=int | None):\n    pass\n",
                "@deco(int | None)\ndef f():\n    pass\n"):
        notes = _closure_notes(src)
        is_true(len(notes) >= 1, f"表达式位必须产生 note: {src!r}")
        joined = "\n".join(notes)
        contains(joined, "typing.Optional/Union", "文案必须指向 Optional/Union 修复")
        contains(joined, "3.10", "文案必须给出升 3.10 备选")
        contains(joined, "对表达式无效", "文案必须明示 future import 对表达式无效")


def test_sug_expression_note_never_suggests_future_import():
    """禁令一：表达式位文案中 future 只允许出现在**否定语境**（不得是修复指引）。"""
    for src in ("MyT = int | None\n",
                "def f(x=int | None):\n    pass\n",
                "h(int | None)\n",
                "d[int | None]\n"):
        joined = "\n".join(_closure_notes(src))
        for line in joined.splitlines():
            if "future" in line:
                contains(line, "对表达式无效",
                         "出现 future 的行必须是「无效」否定语境，不得是修复指引")
                not_contains(line, "加 from __future__",
                             "表达式位文案不得提示加 future import")


def test_sug_annotation_note_points_to_future_only():
    """禁令二：注解位文案指 future，且**不得**出现 Optional/Union 指引。"""
    notes = _closure_notes("def f(x: int | None) -> str | None:\n    return x\n")
    is_true(len(notes) >= 1, "裸注解缺 future 必须产生 note")
    joined = "\n".join(notes)
    contains(joined, "from __future__ import annotations", "注解位文案必须指向 future")
    not_contains(joined, "typing.Optional/Union", "注解位文案不得出现 Optional/Union 指引")
    not_contains(joined, "3.10", "注解位文案不得给出升 3.10 指引（与表达式道混用即错）")


def test_sug_two_channels_both_fire_on_mixed_source():
    """双道并存：同一文件里注解位与表达式位各有各的 note，指引互不串味。"""
    joined = "\n".join(_closure_notes(
        "def f(x: int | None) -> str | None:\n"
        "    y = int | None\n"
        "    return y\n"
    ))
    contains(joined, "使用 X|Y 注解但缺 from __future__ import annotations",
             "注解道 note 必须存在")
    contains(joined, "使用了 X|Y", "表达式道 note 必须存在")
    contains(joined, "typing.Optional/Union", "表达式道必须给出 Optional/Union 指引")


def test_sug_annotation_position_not_claimed_by_expression_channel():
    """注解位（含 future）绝不被表达式道接管（两道不重叠）。"""
    hits = _hits("from __future__ import annotations\n"
                 "def f(x: int | None) -> str | None:\n"
                 "    return x\n")
    eq(len(hits), 0, "注解位不属表达式道管辖")


# ---------------------------------------------------------------------------
# 五、全 CANON 库零假阳性 + 计数口径（PK-doc-001 同批追平）
# ---------------------------------------------------------------------------

def test_sug_canon_real_tree_zero_false_positive():
    """真实 CANON 全库扫描零假阳性（扩围后位置闸覆盖面大幅增加，必须重验）。"""
    hits_total: list[str] = []
    for py in sorted(REPO_ROOT.rglob("*.py")):
        if any(seg in {"__pycache__", ".pytest_cache", ".venv-py39", ".git",
                       ".harness-kb"} for seg in py.parts):
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for hit in _mod._union_expression_hits(tree):
            hits_total.append(f"{py.relative_to(REPO_ROOT).as_posix()}: {hit}")
    is_true(not hits_total, f"CANON 真实库不得有假阳性，实际命中: {hits_total}")


def test_sug_expected_test_summary_tracks_new_module():
    """期望计数动态解析：新测试模块加入 MODULES 后，_EXPECTED_TESTS 自动跟随。

    禁硬编码：加测试忘改判据会让门禁恒红（口径漂移，PK-doc-001）。
    """
    expected = _mod._EXPECTED_TESTS
    parts = expected.split("/")
    is_true(len(parts) == 2 and parts[0] == parts[1] and parts[0].isdigit(),
            f"_EXPECTED_TESTS 形态应为 N/N，实际 {expected!r}")
    if str(REPO_ROOT / "tests") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "tests"))
    import run_tests as rt
    total = sum(len(rt.collect(m)) for m in rt.MODULES)
    eq(int(parts[0]), total, f"_EXPECTED_TESTS 计数({parts[0]})应等于真实用例数({total})")
    is_true("test_union_eval_positions" in rt.MODULES,
            "新测试模块必须登记进 run_tests.py 的 MODULES，否则不会被执行")
