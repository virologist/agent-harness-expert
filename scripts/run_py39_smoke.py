#!/usr/bin/env python3
"""F-03：Python 3.9.23 运行时实测载体（uv-managed，隔离 venv）。

主口径（三道门，任一不成立即不放行；每条都具备可失败输入）：
    0. 解释器身份门（fail-closed 前置门，在 resolve_interpreter 内硬拦）：
       解析出的 --version 必须含主口径 "3.9.23"，否则抛 UntrustedResult →
       退出码 2。可失败输入：--prefer 3.9.6 / 假 uv 指向系统解释器。
    1. run_tests.py 在 uv 3.9.23 下全数通过（计数取 tests/run_tests.py 内
       MODULES 实际用例数，不做跨源硬编码）且退出码 0；
    2. run_benchmark.py 在 uv 3.9.23 下 16/16 且退出码 0。

事实记录（不参与判据，仅落盘留证）：
    interpreter.version / interpreter.source 两项只记录实际解析结果，不当判据。
    本载体绝不回退系统 python（D-02），故 source 恒为 "uv-managed"——既然不存在
    能产出 system-fallback 的输入，它就是恒真断言，参与与运算等于没检查；
    同理 is_py39 已被版本硬拦（含 3.9.23 必含 3.9.）蕴含，也非独立判据。

降级纪律（不可违反）：
    uv python install 3.9.23 失败重试 1 次；仍失败 → 退出码 2（结果不可信），
    **绝不回退 /usr/bin/python3（3.9.6）充当实测**——后者实测缺 pytest、
    注解依赖 future import，用它跑门禁是"看似绿实则门禁不全"的假绿。
    3.9.6 的唯一有限价值是 compileall 裸解释器语法冒烟（辅助证据
    syntax_smoke_396，覆盖 v1.8.2 future import 缺失根因），不计入主口径判据。

辅助证据（不计入主口径判据）：
    check_static_closure：静态检查 3.10+ 语法与 future import 覆盖；
    syntax_smoke_396：/usr/bin/python3 -m compileall 语法层冒烟。

退出码（三态，§9.3）：0=实测通过 1=实测失败 2=不可信（uv 失败/超时/输入异常）
路径可覆盖：env AHE_UV_BIN / AHE_CANON_ROOT / AHE_VENV_DIR；或 CLI 参数。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DEFAULT_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_UV = os.environ.get("AHE_UV_BIN", "/Users/biodog/.local/bin/uv")
# install/find 的目标版本（可被 --prefer 覆盖，仅用于定位解释器）
_PREFER = "3.9.23"
# 主口径身份（D-02 硬门禁）：门禁解释器 --version 必须含此版本串。
# **刻意与 _PREFER 分离**：若身份门直接比对 _PREFER，则"改 install 目标"与
# "改判据"是同一个变量——把 _PREFER 下调成 3.9.6 时门禁随之漂移、3.9.6 全绿
# 放行（实测过，见 SUG-01 修复记录）。守卫不得与被守卫对象同源可变（PK-schema-002）。
_REQUIRED_VERSION = "3.9.23"
# 判据 1 期望计数（A-1 连带）：不再硬编码 "114/114" 字面量——测试计数随用例增长，
# 字面量与 run_tests.py 内容是两处独立事实，加测试忘改这里门禁即恒红（口径漂移）。
# 正解：从 run_tests.py 源码解析其 MODULES 清单，动态统计 test_ 函数数作为期望值；
# 与被守卫对象同源（PK-schema-003 反例的镜像场景——判据反而要**跟随**被守卫对象，
# 而非反向锁死一个会过期的数字）。解析失败显式抛错，不用 0 兜底（宁红勿假绿）。
_RUN_TESTS_PATH = _DEFAULT_ROOT / "tests" / "run_tests.py"


def _expected_test_summary() -> str:
    """从 tests/run_tests.py 解析 MODULES，动态统计 test_ 用例数 → "N/N"。

    run_tests.py 的计数口径 = sorted(dir(mod)) 里以 test_ 开头且 callable 的项，
    本函数用同一口径解析源码统计，保证两边一致；源码形态变化导致解析失败时
    显式抛 ValueError（调用方转 UntrustedResult 语义的报错文案），绝不静默兜底。
    """
    try:
        tree = ast.parse(_RUN_TESTS_PATH.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as e:
        raise ValueError(f"无法解析 {_RUN_TESTS_PATH}: {e}") from e
    modules: list[str] | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "MODULES" for t in node.targets
        ):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                modules = [
                    elt.value for elt in node.value.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                ]
            break
    if modules is None:
        raise ValueError(f"{_RUN_TESTS_PATH} 中未找到 MODULES 字面列表")
    total = 0
    for name in modules:
        mod_path = _RUN_TESTS_PATH.parent / f"{name}.py"
        try:
            mod_tree = ast.parse(mod_path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError) as e:
            raise ValueError(f"无法解析测试模块 {mod_path}: {e}") from e
        total += sum(
            1 for n in mod_tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name.startswith("test_")
        )
    return f"{total}/{total}"


_EXPECTED_TESTS = _expected_test_summary()


class UntrustedResult(Exception):
    """uv 下载/定位失败、超时、输入畸形 → 结果不可信 → 退出码 2。"""


@dataclass
class InterpreterInfo:
    path: str
    version: str
    # 事实记录：恒为 "uv-managed"（D-02 禁止回退系统 python，本载体不存在
    # system-fallback 分支）；无失败输入 → 不参与判据，只落盘留证。
    source: str
    # 由 "--version 含主口径 3.9.23" 蕴含（3.9.23 必含 3.9.），不独立成判据。
    is_py39: bool


@dataclass
class SuiteResult:
    test_exit: int
    test_summary: str
    bench_exit: int
    bench_pass: bool
    timeout_hit: bool = False


@dataclass
class CheckResult:
    id: str
    status: str  # ok / error / warning
    detail: str


@dataclass
class Summary:
    errors: int
    warnings: int
    exit_code: int
    items: list[CheckResult] = field(default_factory=list)


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    """统一子进程执行；超时抛 UntrustedResult（结果不可信）。"""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise UntrustedResult(f"子进程超时: {cmd[0]} ({timeout}s)") from e
    except OSError as e:
        raise UntrustedResult(f"子进程启动失败: {cmd[0]}: {e}") from e


def _identity_gate_passes(version: str) -> bool:
    """身份门（A-2）：先提取 "Python X.Y.Z" 再与 _REQUIRED_VERSION 等值比较。

    旧法（词边界 ``\\\\b{v}\\\\b``）放行了 3.9.23.1 / 3.9.23-dev / 3.9.23+local——
    ``\\\\b`` 在这些后缀字符（`.`/`-`/`+` 均非单词字符）前成立，语义上是"包含同前缀
    的其它版本"，非"就是该版本"。先提取 ``Python (\\\\d+\\\\.\\\\d+\\\\.\\\\d+)`` 再 ==
    比较是主理人裁决的骨架；但裸提取对任意后缀都会**贪婪截断**（`-dev`/`+local`
    不进提取组、组值照样等于 3.9.23 而假放行；`.1`/`231.4` 四段式截前三段同理），
    故提取组后追加右边界负向类 ``(?![+\\\\-.\\\\w])``：版本段之后不得再出现任何
    版本式字符（加号/连字符/点/字母数字下划线）——四段式、dev/local 后缀一律
    拒绝；版本串后跟空白或圆括号元信息（如 "Python 3.9.23 (main, ...)"）仍放行。
    判据仍绑定独立常量 _REQUIRED_VERSION（PK-schema-003），"改目标"不等价于"改判据"。
    """
    m = re.search(r"Python (\d+\.\d+\.\d+)(?![+\-.\w])", version)
    return bool(m and m.group(1) == _REQUIRED_VERSION)


def resolve_interpreter(prefer: str = _PREFER, uv_bin: str = _DEFAULT_UV) -> InterpreterInfo:
    """优先 uv 托管 prefer（3.9.23）；失败重试 1 次；仍失败抛 UntrustedResult。

    绝不回退系统 python（D-02）。身份门在此 fail-closed：--version 提取出的
    Python X.Y.Z 不等于主口径 3.9.23 即抛 UntrustedResult（退出码 2），因此本函数
    正常返回时身份已确定，下游不得再拿 source / is_py39 当判据（无失败输入 = 恒真）。
    source 仅为事实记录（恒为 uv-managed，path 必来自 uv python find）。
    """
    uv = Path(uv_bin)
    if not uv.is_file():
        raise UntrustedResult(f"uv 不存在: {uv}（请设 AHE_UV_BIN 或 --uv）")

    # install：失败重试 1 次（共 2 次）
    last = ""
    for attempt in (1, 2):
        proc = _run([str(uv), "python", "install", prefer], timeout=300)
        if proc.returncode == 0:
            break
        last = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["<无输出>"]
        last = last[0]
        if attempt == 1:
            print(f"[retry] uv python install {prefer} 失败，重试 1 次: {last}", file=sys.stderr)
    else:
        raise UntrustedResult(f"uv python install {prefer} 两次均失败: {last}")

    # find：取绝对路径
    proc = _run([str(uv), "python", "find", prefer], timeout=30)
    path = proc.stdout.strip()
    if proc.returncode != 0 or not path or not Path(path).is_file():
        raise UntrustedResult(f"uv python find {prefer} 失败: {(proc.stderr or proc.stdout).strip()}")

    # 版本断言
    proc = _run([path, "--version"], timeout=20)
    version = (proc.stdout + proc.stderr).strip()
    is_py39 = bool(re.search(r"\b3\.9\.", version))

    # 硬判据（R1 DEF-02）：本轮唯一主口径是 _REQUIRED_VERSION=3.9.23。
    # 3.9.6（/usr/bin/python3 或 uv 缓存）缺 pytest、注解依赖 future import，
    # 绝非门禁解释器（D-02/D-11）。判据绑定独立常量 _REQUIRED_VERSION 而非
    # _PREFER：否则下调 install 目标即等于下调判据，门禁随目标漂移。
    # A-2（复验报告-R2 建议 S-2）：改「先提取再等值比较」——词边界 \b 会放行
    # "3.9.23.1"/"3.9.23-dev"/"3.9.23+local"（\b 在 . - + 等非单词字符前成立）；
    # 等值比较只认"就是 3.9.23"，任何后缀一律拒绝（实测见 tests 回归用例）。
    # 解析出的版本不等于 3.9.23 → 直接判不可信（rc=2），绝不产出 uv-managed 绿。
    if not _identity_gate_passes(version):
        raise UntrustedResult(
            f"解释器版本 {version!r} 不是主口径 {_REQUIRED_VERSION}；3.9.6 及任何"
            f"其它版本/后缀变体不得充当门禁解释器（D-02），拒绝放行"
        )
    return InterpreterInfo(path=path, version=version, source="uv-managed", is_py39=is_py39)


def _ensure_venv(interpreter: InterpreterInfo, venv_dir: Path, uv_bin: str) -> Path:
    """在 uv 解释器上建隔离 venv 并装 pytest（不污染系统 Python）。"""
    uv = str(Path(uv_bin))
    venv_py = venv_dir / "bin" / "python"
    if not venv_py.is_file():
        proc = _run([uv, "venv", "--python", interpreter.path, str(venv_dir)], timeout=120)
        if proc.returncode != 0:
            raise UntrustedResult(f"uv venv 失败: {(proc.stderr or proc.stdout).strip()}")
    if not venv_py.is_file():
        raise UntrustedResult(f"venv 解释器未生成: {venv_py}")
    # 装 pytest（隔离环境；已有则 uv 秒过）
    proc = _run([uv, "pip", "install", "--python", str(venv_py), "pytest"], timeout=300)
    if proc.returncode != 0:
        raise UntrustedResult(f"venv 装 pytest 失败: {(proc.stderr or proc.stdout).strip()}")
    return venv_py


def _read_version(root: Path) -> str:
    """从 plugin.json 取纯数字版本（不带 v），失败回退空串。"""
    try:
        plugin = json.loads((root / ".codebuddy-plugin/plugin.json").read_text(encoding="utf-8"))
        return plugin.get("version", "")
    except (OSError, json.JSONDecodeError, AttributeError):
        return ""


def run_suite(interpreter: str, root: Path, timeout: int = 180, version: str = "") -> SuiteResult:
    """在指定解释器下执行 run_tests.py + run_benchmark.py 门禁子集。"""
    summary_re = re.compile(r"结果:\s*通过\s*(\d+)\s*/\s*(\d+)")
    timeout_hit = False

    # run_tests.py（纯标准库，无需 pytest 口径即可跑全量计数）
    try:
        t = _run([interpreter, str(root / "tests/run_tests.py")], timeout=timeout)
    except UntrustedResult:
        return SuiteResult(-1, "", -1, False, True)
    m = summary_re.search(t.stdout + t.stderr)
    test_summary = f"{m.group(1)}/{m.group(2)}" if m else ""
    test_exit = t.returncode

    # run_benchmark.py --version <纯数字>（落盘 results/<version>.json，无时间戳，确定性）
    bench_exit, bench_pass = -1, False
    if version:
        try:
            b = _run([interpreter, str(root / "evals/run_benchmark.py"), "--version", version],
                     timeout=timeout)
            bench_exit = b.returncode
            result_json = root / "evals/results" / f"{version}.json"
            if result_json.is_file():
                data = json.loads(result_json.read_text(encoding="utf-8"))
                samples = data.get("samples", [])
                bench_pass = (
                    bool(data.get("all_pass"))
                    and len(samples) == 16
                    and all(s.get("verdict") == "PASS" for s in samples)
                )
        except (UntrustedResult, OSError, json.JSONDecodeError, ValueError):
            timeout_hit = True

    return SuiteResult(test_exit, test_summary, bench_exit, bench_pass, timeout_hit)


def _uses_union_annotation(tree: ast.AST) -> bool:
    """检测 PEP 604 联合注解（X | Y）：只在「注解位置」内找 BitOr。

    反例（本函数修复的根因，DEF-01）：直接遍历 ast.walk 找 ``ast.BinOp`` 再读
    ``getattr(n, "annotation")`` —— BinOp 节点没有 annotation 属性，getattr 恒取
    None，``isinstance(None, ast.AST)`` 恒为 False，判定恒假、告警永不触发。
    正解：先收集注解根节点（函数参数 / 变量注解 / 返回值注解），再在其子树里找
    ``BinOp(BitOr)``。这样带注解的正样本能被命中，不带注解的代码不会误报。
    """
    roots: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            roots.append(node.annotation)
        elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
            roots.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            roots.append(node.returns)
    return any(
        isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr)
        for root in roots
        for sub in ast.walk(root)
    )


# 类型性内建名集合：表达式型 X|Y 判据用。保守列举——集合里没有的名字一律
# 按「不类型性」处理（宁漏报勿假阳性）；遇到不在集合内的名字时整体不报。
_TYPEISH_BUILTINS = frozenset({
    "int", "float", "complex", "bool", "str", "bytes", "bytearray",
    "list", "tuple", "dict", "set", "frozenset", "object", "type",
})
# typing 模块成员同理保守列举（A-1 判据限定，与内置名单同纪律）
_TYPEISH_TYPING = frozenset({"Optional", "Union", "List", "Dict", "Set", "Tuple",
                             "FrozenSet", "Callable", "Iterable", "Iterator",
                             "Sequence", "MutableMapping", "Mapping", "Any"})


def _is_typeish(node: ast.expr, typing_aliases: frozenset[str] = frozenset()) -> bool:
    """判定节点是否「类型性」：X|Y 表达式判据的核心保守谓词。

    类型性 = None 常量、已知内建类型名、typing 成员、或「类型性值上的成员访问 /
    下标订阅」。Attribute 链两种入口：① 根名是 typing 的模块别名（``import
    typing as t`` 后的 ``t.Optional[int]``——别名集由 _typing_aliases 从
    Import 节点静态收集）；② 属性名本身是已知 typing 成员（``xxx.Optional``）。
    纯数字/字符串常量、白名单外的裸 Name（含 ``np.ndarray`` 这类未知根）都不算
    类型性——``x = 1 | 2`` 由此判负；不确定一律不报（宁漏勿假阳）。
    """
    if isinstance(node, ast.Constant):
        return node.value is None
    if isinstance(node, ast.Name):
        # 名称型：仅接受已知内建类型名 / typing 成员；未知名字不判定为类型性
        # （宁漏勿假阳——变量别名如 a = int; a | None 这类间接形态留待人工）
        return node.id in _TYPEISH_BUILTINS or node.id in _TYPEISH_TYPING
    if isinstance(node, ast.Attribute):
        # 属性链：根是 typing 别名且属性名为已知 typing 成员（t.Optional 等），
        # 或属性名本身是已知 typing 成员（保守：不在成员名单里的属性不判定）
        if node.attr in _TYPEISH_TYPING and (
            (isinstance(node.value, ast.Name)
             and (node.value.id in _TYPEISH_TYPING or node.value.id in typing_aliases))
        ):
            return True
        return _is_typeish(node.value, typing_aliases)
    if isinstance(node, ast.Subscript):
        return _is_typeish(node.value, typing_aliases)
    return False


def _typing_aliases(tree: ast.AST) -> frozenset[str]:
    """收集指向 typing 模块的别名名（``import typing as t`` → {"t","typing"}）。"""
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "typing":
                    aliases.add(alias.asname or alias.name)
    return frozenset(aliases)


def _union_expression_hits(tree: ast.AST) -> list[str]:
    """检测「立即求值表达式」里的 X|Y（A-1 判定，S-1 扩展 walrus 形态）。

    背景（待办清单 A-1 + 复验报告 S-1）：``MyT = int | None`` 这类模块级/函数级
    赋值表达式、以及 ``if (w := int | None):`` 这类 walrus（NamedExpr）赋值
    表达式，在 3.9 下模块导入求值时直接 TypeError，而 compileall 只查语法层
    照样放过——旧判定 _uses_union_annotation 只遍历注解位置，恰好漏掉这两类。
    族谱覆盖（S-1 裁决）：Assign.value / AnnAssign.value / NamedExpr.value
    三种收集根，共用同一 _is_typeish 类型性判据（单一事实源，防两套判据漂移）。
    遍历走 ast.walk 全树：NamedExpr 可嵌在 if/while/comprehension/任意表达式
    上下文中，不是语句层节点；模块级/函数级/类体内的 walrus 由全树遍历统一覆盖。

    边界声明（如实记录，不假装全覆盖）：调用实参位 ``h(int | None)``、返回值位
    ``return int | None``、增强赋值 ``acc |= int | None`` 不在本判定族谱内——
    3.9 求值同样会炸，但超出 A-1/S-1 裁决的收集边界，漏报已如实留痕（复验报告
    §3.5），是否扩围由后续族谱全景证伪裁决，不在本函数擅自扩张。

    保守判据（防位运算误报，``x = 1 | 2`` 必须不报）：只认「所有操作数均为
    类型性节点」的 BitOr——None 常量 / 已知内建类型名 / typing 成员 / 其上的
    Attribute / Subscript。任何不确定（未知名字、未知节点形态）一律不报，
    宁漏勿假阳。**注意**：本判定不看未来态——表达式在 3.9 是立即求值的，
    ``from __future__ import annotations`` 对它无效，因此调用方文案绝不提示
    加 future import（见 check_static_closure 内 union_expr 文案）。
    """
    hits: list[str] = []
    typing_aliases = _typing_aliases(tree)
    for node in ast.walk(tree):
        value = None
        label = ""
        if isinstance(node, ast.Assign):
            value = node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            value = node.value
        elif isinstance(node, ast.NamedExpr):
            # walrus（:=）：3.8+ 节点，检测器在 3.9 下运行可直接引用；被检测源码
            # 的求值行为与检测器无关——树已在内存，ast.walk 不做求值。
            value = node.value
            label = "walrus"
        if value is None:
            continue
        for sub in ast.walk(value):
            if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr):
                if all(_is_typeish(op, typing_aliases) for op in (sub.left, sub.right)):
                    mark = f"（{label}形态）" if label else ""
                    hits.append(f"第 {sub.lineno} 行赋值表达式{mark}使用了 X|Y")
    return hits


def check_static_closure(root: Path) -> list[str]:
    """静态闭合检查（辅助证据，不替代实测）：3.10+ 语法与 future import 覆盖。"""
    notes: list[str] = []
    for py in sorted(root.rglob("*.py")):
        # 跳过运行时目录与隔离 venv
        rel = py.relative_to(root).as_posix()
        if any(seg in {"__pycache__", ".pytest_cache", ".venv-py39", ".git", ".harness-kb"}
               for seg in Path(rel).parts):
            continue
        try:
            src = py.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py))
        except (OSError, UnicodeDecodeError, SyntaxError) as e:
            notes.append(f"{rel}: 静态解析失败 {type(e).__name__}: {e}")
            continue
        has_future = any(
            isinstance(n, ast.ImportFrom) and n.module == "__future__"
            and any(a.name == "annotations" for a in n.names)
            for n in ast.walk(tree)
        )
        # PEP 604 联合注解（X | Y）在 3.9 需 future annotations 才能延迟求值
        if _uses_union_annotation(tree) and not has_future:
            notes.append(f"{rel}: 使用 X|Y 注解但缺 from __future__ import annotations")
        # A-1 独立判定 + 独立文案：赋值/表达式型 X|Y（含 S-1 walrus 形态）在 3.9
        # 导入求值时直接 TypeError，future import 对表达式无效（只延迟注解求值）
        # ——文案绝不提示加 future，套错文案等于给错误修复指引（待办清单 A-1 明令）。
        # 指路 Optional/Union 或升 3.10；hits 自带形态标注（如「walrus形态」）便于定位。
        for hit in _union_expression_hits(tree):
            notes.append(
                f"{rel}: {hit}，3.9 无法求值；需改用 typing.Optional/Union "
                f"或提升最低版本到 3.10（from __future__ import annotations 对表达式无效）"
            )
    return notes


def _syntax_smoke_396(root: Path) -> CheckResult:
    """3.9.6 compileall 裸解释器语法冒烟（辅助，不计入主口径判据）。"""
    sys396 = Path("/usr/bin/python3")
    if not sys396.is_file():
        return CheckResult("syntax_smoke_396", "warning", "/usr/bin/python3 不存在，跳过辅助冒烟")
    targets = [str(root / d) for d in ("skills", "tests", "evals", "scripts") if (root / d).is_dir()]
    if not targets:
        return CheckResult("syntax_smoke_396", "warning", "无 compileall 目标目录")
    proc = _run([str(sys396), "-m", "compileall", "-q", *targets], timeout=120)
    ok = proc.returncode == 0
    return CheckResult(
        "syntax_smoke_396", "ok" if ok else "warning",
        "3.9.6 compileall 语法冒烟通过（辅助，不计入主口径判据）" if ok
        else f"3.9.6 compileall 失败（辅助）: {(proc.stderr or proc.stdout).strip()[:300]}",
    )


def _write_result(out_path: Path, root: Path, info: InterpreterInfo | None,
                  items: list[CheckResult], exit_code: int) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = ""
    payload: dict[str, Any] = {
        "version": _read_version(root),
        "git_head": head,
        "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "interpreter": info.path if info else None,
        "interpreter_version": info.version if info else "",
        "interpreter_source": info.source if info else "",
        # 审计字段（设计 §9.2/§16.1 要求写入）：异常路径 info 为 None → 落 None，
        # 不得伪造成 False（False 会被误读为"解析成功但非 3.9"）。
        "is_py39": info.is_py39 if info else None,
        "exit_code": exit_code,
        "all_pass": (exit_code == 0),
        "items": [
            {"id": r.id, "status": r.status, "detail": r.detail} for r in items
        ],
    }
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=f"F-03：uv 3.9.23 实测载体（{_EXPECTED_TESTS} + 16/16，主口径判据全绿才放行）"
    )
    ap.add_argument("--root", default=os.environ.get("AHE_CANON_ROOT", str(_DEFAULT_ROOT)),
                    help="CANON 根（默认脚本上一级）")
    ap.add_argument("--uv", default=_DEFAULT_UV, help="uv 二进制路径（可 AHE_UV_BIN 覆盖）")
    ap.add_argument("--venv", default=os.environ.get("AHE_VENV_DIR", ""),
                    help="隔离 venv 目录（默认 <root>/.venv-py39）")
    ap.add_argument("--json", "--out", dest="json_out", default=None,
                    help="结果 JSON 路径（默认 <root>/evals/results/py39-smoke.json）")
    ap.add_argument("--prefer", default=_PREFER, help="目标解释器版本（默认 3.9.23）")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    venv_dir = Path(args.venv).resolve() if args.venv else root / ".venv-py39"
    out_path = (Path(args.json_out).resolve() if args.json_out
                else root / "evals/results/py39-smoke.json")
    items: list[CheckResult] = []
    info: InterpreterInfo | None = None

    try:
        # 解释器身份门：由 resolve_interpreter fail-closed 前置（不含 3.9.23 即抛
        # UntrustedResult → rc=2）。此处两项仅为事实记录，不构成判据：
        # source 恒为 uv-managed、is_py39 被版本硬拦蕴含，均无失败输入。
        info = resolve_interpreter(args.prefer, args.uv)
        items.append(CheckResult(
            "interpreter.version", "ok",
            f"事实记录（身份门已由 resolve_interpreter 硬拦）: "
            f"{info.path} --version => {info.version}",
        ))
        items.append(CheckResult(
            "interpreter.source", "ok",
            f"事实记录（不参与判据）: 来源={info.source}；"
            f"本载体不回退系统 3.9.6（D-02），故不存在 system-fallback 分支",
        ))

        # 建隔离 venv（uv 解释器 + pytest）
        venv_py = _ensure_venv(info, venv_dir, args.uv)
        version = _read_version(root)
        suite = run_suite(str(venv_py), root, version=version)

        # 判据 2：run_tests 全数通过（期望计数 _EXPECTED_TESTS 动态解析）
        t_ok = suite.test_exit == 0 and suite.test_summary == _EXPECTED_TESTS
        items.append(CheckResult(
            "gate.run_tests", "ok" if t_ok else "error",
            f"run_tests.py rc={suite.test_exit}, 结果={suite.test_summary or '<未解析>'}（期望 {_EXPECTED_TESTS}）",
        ))
        # 判据 3：16/16
        b_ok = suite.bench_exit == 0 and suite.bench_pass and not suite.timeout_hit
        items.append(CheckResult(
            "gate.run_benchmark", "ok" if b_ok else "error",
            f"run_benchmark.py rc={suite.bench_exit}, all_pass={suite.bench_pass}"
            + ("（超时）" if suite.timeout_hit else ""),
        ))

        # 辅助证据
        closure = check_static_closure(root)
        items.append(CheckResult(
            "check_static_closure", "ok" if not closure else "warning",
            "静态闭合检查无 3.10+ 语法风险" if not closure
            else "静态闭合风险: " + "; ".join(closure[:5]),
        ))
        items.append(_syntax_smoke_396(root))

        # 判据只剩两项，且两项都具备可失败输入（计数缺失/不达标、16/16 不达标、
        # 任一侧退出码非 0 都会红）。解释器身份不在此重复与运算——resolve_interpreter
        # 已 fail-closed 前置（非 3.9.23 → rc=2），再叠加 source=="uv-managed"
        # 或 is_py39 只是恒真断言，等于没检查（SUG-01）。
        gates_ok = t_ok and b_ok
        exit_code = 0 if gates_ok else 1
        if suite.timeout_hit:
            exit_code = 2  # 超时 → 结果不可信
    except UntrustedResult as e:
        items.append(CheckResult("interpreter.resolve", "error",
                                 f"不可信（uv 失败/超时，绝不回退系统 3.9.6）: {e}"))
        exit_code = 2

    errors = sum(1 for r in items if r.status == "error")
    warnings = sum(1 for r in items if r.status == "warning")
    for r in items:
        mark = "OK" if r.status == "ok" else ("WARN" if r.status == "warning" else "ERROR")
        print(f"[{mark}] {r.id}: {r.detail}")

    try:
        _write_result(out_path, root, info, items, exit_code)
    except OSError as e:
        print(f"结果落盘失败: {e}", file=sys.stderr)
        return 2
    print(f"\npy39-smoke: exit_code={exit_code}（{errors} errors, {warnings} warnings）")
    print(f"结果已落盘: {out_path}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
