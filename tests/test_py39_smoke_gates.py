"""run_py39_smoke.py A-1/A-2/S-1 修正的回归测试（PK-guard-002 正样本探针纪律）。

背景（待办清单 v1.8.3 收尾 A-1/A-2，04-test/archive/复验报告-R2 建议 S-1/S-2，S-1 已立项裁决）：
  A-1 旧判定 _uses_union_annotation 只遍历注解位置，``MyT = int | None`` 这类
      赋值表达式漏检（3.9 导入求值 TypeError，compileall 也放过）；
  A-2 旧身份门词边界 ``\\b3.9.23\\b`` 放行 3.9.23.1 / 3.9.23-dev / 3.9.23+local；
  S-1 walrus 形态 ``if (w := int | None)``（ast.NamedExpr）与赋值表达式同族，
      3.9 导入求值同样 TypeError，已纳入 _union_expression_hits 收集范围。

样本三分类纪律（PK-guard-002）：正样本（应命中）/ 负样本（带抑制条件的已修写法）/
干扰样本（形似但不应命中）。真实库全绿不算验证——真实库恰好没有触发条件。
"""
from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

from _harness import Workspace, contains, eq, is_true

REPO_ROOT = Path(__file__).resolve().parents[1]
SMOKE = REPO_ROOT / "scripts" / "run_py39_smoke.py"

_spec = importlib.util.spec_from_file_location("run_py39_smoke", SMOKE)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["run_py39_smoke"] = _mod
_spec.loader.exec_module(_mod)

# ---------------------------------------------------------------------------
# A-2 身份门：先提取再等值比较（六拒二放）
# ---------------------------------------------------------------------------

def test_a2_identity_gate_accepts_exact_version():
    is_true(_mod._identity_gate_passes("Python 3.9.23") is True,
            "Python 3.9.23 必须放行")
    is_true(_mod._identity_gate_passes("Python 3.9.23 (main, Jun 6 2025, 00:00:00)") is True,
            "带元信息后缀的 3.9.23（真实 --version 形态）必须放行")


def test_a2_identity_gate_rejects_all_suffix_variants():
    """验收六条全拒样本：.1 后缀 / -dev / +local / 230 / 13.9.23 / 3.9.6。

    其中 3.9.23.1 是「裸提取贪婪截断假放行」的高危样本——无右边界的先提取骨架
    会把前三段截出来误判等于 3.9.23，现实现的右边界负向类必须拦住它。
    """
    for bad in ("Python 3.9.23.1", "Python 3.9.23-dev", "Python 3.9.23+local",
                "Python 3.9.230", "Python 13.9.23", "Python 3.9.6",
                "Python 3.9.231.4"):
        is_true(_mod._identity_gate_passes(bad) is False,
                f"{bad!r} 必须拒绝")


# ---------------------------------------------------------------------------
# A-1 表达式型 X|Y：独立判定 _union_expression_hits
# ---------------------------------------------------------------------------

def _hits(src: str) -> list[str]:
    return _mod._union_expression_hits(ast.parse(src))


def test_a1_positive_expression_union_is_detected():
    """正样本：赋值表达式 X|Y 必须报出（旧判定漏检的全部形态）。"""
    for src in ("MyT = int | None",
                "MyT = str | None",
                "import typing as t\nX = t.Optional[int] | None",
                "import typing\nY = typing.Union[int, str] | None",
                "def f():\n    loc = dict[str, int] | None",
                "N: object = None\nZ = str | bytes"):
        hits = _hits(src)
        is_true(len(hits) > 0, f"正样本必须报出: {src!r}")


def test_a1_negative_annotation_with_future_not_reported():
    """负样本：注解位置 + future import 属旧判定管辖，表达式判定不得越界误报。"""
    src = ("from __future__ import annotations\n"
           "def f(x: int | None) -> str | None:\n"
           "    return x\n")
    is_true(len(_hits(src)) == 0, "注解位置的 X|Y 不属表达式判定管辖，不得误报")


def test_a1_distractor_bitwise_ops_not_reported():
    """干扰样本：位运算/未知根/变量混合一律不报（保守判据，宁漏勿假阳）。"""
    for src in ("x = 1 | 2",
                "flags = 4 | 8 | 16",
                "s = \"a\" | \"b\"",
                "import typing as t\nn = t.REQUIRED_LINES | 3",
                "import numpy as np\nv = np.ndarray | None",
                "a = 1\nb = 2\nc = a | b"):
        hits = _hits(src)
        is_true(len(hits) == 0, f"干扰样本不得报出: {src!r}（命中: {hits}）")


def test_a1_typing_alias_import_tracked():
    """typing 别名收集：import typing as t 收别名 t；import typing 收本名；
    非 typing 导入不进集合。"""
    aliases = _mod._typing_aliases(ast.parse("import typing as t\nimport os as o"))
    is_true("t" in aliases, "import typing as t 的别名 t 应进别名集")
    is_true("o" not in aliases, "非 typing 导入的别名不得误收")
    aliases2 = _mod._typing_aliases(ast.parse("import typing"))
    is_true("typing" in aliases2, "import typing 的本名应进别名集")


def test_a1_canon_real_tree_zero_false_positive():
    """真实 CANON 全库扫描零假阳性（验收第四条）。"""
    hits_total: list[str] = []
    for py in sorted(REPO_ROOT.rglob("*.py")):
        if any(seg in {"__pycache__", ".pytest_cache", ".venv-py39", ".git",
                       ".harness-kb"} for seg in py.parts):
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for hit in _mod._union_expression_hits(tree):
            hits_total.append(f"{py.relative_to(REPO_ROOT).as_posix()}: {hit}")
    is_true(not hits_total, f"CANON 真实库不得有假阳性，实际命中: {hits_total}")


def test_a1_closure_message_never_suggests_future_import():
    """文案纪律（A-1 明令）：表达式型文案指向 Optional/Union 或升 3.10，
    绝不提示加 from __future__ import annotations（对表达式无效）。"""
    ws = Workspace()
    try:
        ws.write("bad.py", "MyT = int | None\n")
        notes = _mod.check_static_closure(ws.path)
        is_true(len(notes) >= 1, "表达式型 X|Y 必须产生 note")
        joined = "\n".join(notes)
        contains(joined, "typing.Optional/Union", "文案必须指向 Optional/Union 修复")
        contains(joined, "3.10", "文案必须给出升 3.10 备选")
        contains(joined, "对表达式无效", "文案必须明示 future import 对表达式无效")
    finally:
        ws.cleanup()


# ---------------------------------------------------------------------------
# S-1 walrus（NamedExpr）形态：纳入收集族谱，与 Assign/AnnAssign 同判据
# ---------------------------------------------------------------------------

def test_s1_walrus_union_detected_in_all_contexts():
    """正样本（S-1 验收 1）：模块级/函数级/类体三种上下文的 walrus X|Y 必须报出。"""
    for src in ("if (w := int | None):\n    pass\n",
                "def f():\n    if (w := int | None):\n        pass\n",
                "class C:\n    if (w := int | None):\n        pass\n",
                "while (w := int | None):\n    break\n",
                "vals = [y for x in data if (y := x) or (z := int | None)]\n"):
        hits = _hits(src)
        is_true(len(hits) > 0, f"walrus 正样本必须报出: {src!r}（实际: {hits}）")


def test_s1_walrus_hits_message_marks_form_and_complies():
    """文案合规（S-1 验收 1 后半）：note 指向 Optional/Union 或升 3.10、
    明示 future import 对表达式无效、绝不出现「加 future」修复指引；
    note 中标注 walrus 形态便于定位（标注允许，指引禁止）。"""
    hits = _hits("if (w := int | None):\n    pass\n")
    is_true(len(hits) == 1, f"单条 walrus 命中恰好 1 条，实际 {len(hits)}")
    contains(hits[0], "walrus", "命中描述应标注 walrus 形态便于定位")
    contains(hits[0], "使用了 X|Y", "命中描述须保留 X|Y 核心描述")
    ws = Workspace()
    try:
        ws.write("bad.py", "if (w := int | None):\n    pass\n")
        notes = _mod.check_static_closure(ws.path)
        is_true(len(notes) >= 1, "walrus 形态 X|Y 必须产生 note")
        joined = "\n".join(notes)
        contains(joined, "typing.Optional/Union", "文案必须指向 Optional/Union 修复")
        contains(joined, "3.10", "文案必须给出升 3.10 备选")
        contains(joined, "对表达式无效", "文案必须明示 future import 对表达式无效")
        # 反查禁令：文案中 future 的唯一合法出现是「对表达式无效」的否定语境
        for line in joined.splitlines():
            if "future" in line:
                contains(line, "对表达式无效",
                         "出现 future 的行必须是「无效」否定语境，不得是修复指引")
    finally:
        ws.cleanup()


def test_s1_walrus_non_typeish_value_not_reported():
    """负样本（S-1 验收 2）：walrus 但值不是类型性 BitOr → 不报（含未知函数调用）。"""
    for src in ("if (w := f(x)):\n    pass\n",
                "if (n := len(data)) > 10:\n    pass\n",
                "while (chunk := read(size)):\n    pass\n",
                "if (y := g(a) | h(b)):\n    pass\n"):
        hits = _hits(src)
        is_true(len(hits) == 0, f"非类型性 walrus 不得报出: {src!r}（命中: {hits}）")


def test_s1_walrus_bitwise_distractor_not_reported():
    """干扰样本（S-1 验收 3）：IntEnum 位运算形似 walrus X|Y，类型性判据已挡，不报。"""
    for src in ("if (flags := READ | WRITE):\n    pass\n",
                "if (m := RW | EXEC | OTHER):\n    pass\n",
                "if (x := 1 | 2):\n    pass\n",
                "if (s := \"a\" | \"b\"):\n    pass\n"):
        hits = _hits(src)
        is_true(len(hits) == 0, f"位运算 walrus 干扰样本不得报出: {src!r}（命中: {hits}）")


def test_s1_walrus_shares_typeish_judgement_with_assign():
    """同判据纪律（S-1 实现要求 1）：同一表达式分别出现在 Assign 位与 walrus 位，
    判定结果必须一致——两形态复用同一 _is_typeish，不得各写一套判据漂移。"""
    for expr in ("int | None",
                 "t.Optional[int] | None",
                 "1 | 2",
                 "UNKNOWN_NAME | None",
                 "np.ndarray | None"):
        src_assign = f"MyT = {expr}\n"
        src_walrus = f"if (w := {expr}):\n    pass\n"
        hits_a = _hits(src_assign)
        hits_w = _hits(src_walrus)
        is_true(bool(hits_a) == bool(hits_w),
                f"同表达式两形态判定必须一致: {expr!r} "
                f"Assign位={hits_a} walrus位={hits_w}")


# ---------------------------------------------------------------------------
# A-1 连带：期望计数动态解析（_EXPECTED_TESTS 不再硬编码字面量）
# ---------------------------------------------------------------------------

def test_expected_test_summary_tracks_run_tests_modules():
    """期望计数与 tests/run_tests.py 现状同源：静态解析值 = 真实执行计数。

    变异含义：往 MODULES 里加用例，期望值自动跟随，不再出现「加测试忘改判据」
    的口径漂移。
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


def test_expected_test_summary_raises_on_broken_source():
    """run_tests.py 源码不可解析时必须抛 ValueError（禁止静默兜底 0/空串）。"""
    ws = Workspace()
    orig = _mod._RUN_TESTS_PATH
    try:
        ws.write("run_tests.py", "MODULES = 42\n")  # 非 List 字面量 → 解析失败
        _mod._RUN_TESTS_PATH = ws.path / "run_tests.py"
        try:
            _mod._expected_test_summary()
        except ValueError as e:
            contains(str(e), "MODULES", "解析失败信息应点名 MODULES")
        else:
            raise AssertionError("畸形 run_tests.py 必须抛 ValueError，不得静默返回")
    finally:
        _mod._RUN_TESTS_PATH = orig
        ws.cleanup()
