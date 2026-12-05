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
    # A-2（04-test/archive/复验报告-R2 建议 S-2）：改「先提取再等值比较」——词边界 \b 会放行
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
    """检测 PEP 604 联合注解（X | Y）：只在「注解位置」内找 BitOr（注解道）。

    反例（本函数修复的根因，DEF-01）：直接遍历 ast.walk 找 ``ast.BinOp`` 再读
    ``getattr(n, "annotation")`` —— BinOp 节点没有 annotation 属性，getattr 恒取
    None，``isinstance(None, ast.AST)`` 恒为 False，判定恒假、告警永不触发。
    正解：先收集注解根节点（函数参数 / 变量注解 / 返回值注解），再在其子树里找
    ``BinOp(BitOr)``。这样带注解的正样本能被命中，不带注解的代码不会误报。

    与表达式道（_union_expression_hits）的分工（PK-guard-005 双道分流）：
      - **注解道**：裸注解在 3.9 缺 future 时求值炸；加 ``from __future__ import
        annotations`` 可延迟求值 → **有效**修复 ⇒ 文案指 future。
      - **表达式道**：X|Y 出现在会被立即求值的表达式位置，future **无效**
        （future 只延迟注解求值）⇒ 文案指 typing.Optional/Union 或升 3.10。
      两道修复指引相反，**互为禁令**：注解道文案不得出现 Optional/Union 指引，
      表达式道文案不得出现「加 future」指引（future 只允许出现在否定语境）。
    边界：注解位只收 arg.annotation / AnnAssign.annotation / 函数返回值注解；
    参数**默认值**是表达式道（导入期即炸，future 无效），见 _EVAL_POSITIONS。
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
    """判定节点是否「类型性」：X|Y 表达式判据的**第一道闸**（不得绕过）。

    类型性 = None 常量、已知内建类型名、typing 成员、或「类型性值上的成员访问 /
    下标订阅」。Attribute 链两种入口：① 根名是 typing 的模块别名（``import
    typing as t`` 后的 ``t.Optional[int]``——别名集由 _typing_aliases 从
    Import 节点静态收集）；② 属性名本身是已知 typing 成员（``xxx.Optional``）。
    纯数字/字符串常量、白名单外的裸 Name（含 ``np.ndarray`` 这类未知根）都不算
    类型性——``x = 1 | 2`` 由此判负；不确定一律不报（宁漏勿假阳）。

    本函数是**唯一**的类型性判据事实源：表达式道的所有求值位置（赋值/默认参数/
    装饰器/实参/下标/比较/f-string…）共用它，任何位置都不另写一套（防两套判据
    漂移，PK-guard-003 族谱证伪的教训）。它**只判操作数是否类型性**，不判该
    位置是否会被求值——位置由 _expr_children / _stmt_exprs 的求值位白名单负责。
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


# ---------------------------------------------------------------------------
# SUG-1 / SUG-2 族谱扩围：求值位白名单（位置闸）+ 位置标签
# ---------------------------------------------------------------------------
# 位置标签表：key = 位置标识，value = 命中文案里的中文位置名。
# 标签取**最内层**求值位置（内层优先）：`x = f(int | None)` 报「调用实参」，
# 因为真正承载 X|Y 的是实参位；`def f(x=int | None)` 报「默认参数」。
# 全部以中文开头 ⇒ 拼接成「第 N 行XXX使用了 X|Y」时无需中英混排空格处理。
_EVAL_LBL = {
    "assign": "赋值表达式",
    "annassign": "带注解赋值表达式",
    "augassign": "增强赋值表达式",
    # walrus 文案与 S-1 归档（复验报告 §5 记录的 note 原文）保持字节一致
    "walrus": "赋值表达式（walrus形态）",
    "expr_stmt": "表达式语句",
    "return": "返回值表达式",
    "if_test": "条件表达式",
    "comp_if": "条件表达式",
    "for_iter": "迭代表达式",
    "with_ctx": "上下文表达式",
    "assert_test": "断言表达式",
    "raise_exc": "异常表达式",
    "class_base": "基类表达式",
    "class_kw": "类定义关键字实参",
    "default": "默认参数",
    "kwdefault": "关键字专用默认参数",
    "lambda_default": "匿名函数默认参数",
    "lambda_kwdefault": "匿名函数关键字专用默认参数",
    "decorator": "装饰器实参",
    "call_func": "调用目标表达式",
    "call_arg": "调用实参",
    "call_kw": "关键字实参",
    "container": "容器字面量元素表达式",
    "dict_key": "字典字面量键表达式",
    "dict_value": "字典字面量值表达式",
    "subscript": "下标表达式",
    "slice": "切片表达式",
    "compare": "比较表达式",
    "fstring": "格式化字符串插值表达式",
    "generic": "求值表达式",
}

# 位置特化表：父位置 → 其内嵌「调用实参/关键字实参」的专用标签。
# 装饰器位与类定义关键字实参位在语义上也是「调用」，但族谱全景表按
# 「装饰器实参」「类定义关键字实参」这两个名字点名 → 特化保留定位价值。
_CALL_ARG_SPECIALIZE = {
    "decorator": "decorator",
    "class_kw": "class_kw",
}


def _sub_positions(expr: ast.expr, parent_label: str = "") -> list[tuple[ast.expr | None, str | None]]:
    """列出表达式节点下「会被求值的子表达式」及其位置标签。

    返回 (子表达式, 标签) 列表；标签为 None 表示**原地求值**（沿用父标签），
    非 None 表示**独立求值位**（用自己的标签）。这是「位置闸」的唯一事实源：
    只有本函数列出的子表达式才进入收集，其余子树一律不扫。

    parent_label 是**当前所在位置**（用于装饰器位/类关键字实参位的特化：
    ``@deco(int | None)`` 的实参应报「装饰器实参」而非泛化的「调用实参」）。

    刻意排除（延迟求值位 / 非本守卫管辖，见 _union_expression_hits 边界声明）：
      - ast.Lambda 的**体**：lambda 体只在调用时求值（3.9 导入期不炸）。
        但 lambda 的**默认值**在定义时求值 → 仍收（"匿名函数默认参数"）。
      - ast.Await 的**操作数**：协程体延迟到 await 时才求值（3.9 导入期不炸）。
      - ast.Yield / ast.YieldFrom 的**值**：生成器产出时才求值（3.9 导入期不炸，
        迭代即炸 → 潜伏型，族谱全景表 E 类；本守卫使命是「导入期即炸」）。
    刻意排除（注解道管辖）：ast.arg.annotation / AnnAssign.annotation /
    函数返回值注解 —— 修复指引与表达式位相反，不可混用（PK-guard-005）。
    """
    if isinstance(expr, ast.BinOp):
        return [(expr.left, None), (expr.right, None)]
    if isinstance(expr, ast.BoolOp):
        return [(v, None) for v in expr.values]
    if isinstance(expr, ast.UnaryOp):
        return [(expr.operand, None)]
    if isinstance(expr, ast.Attribute):
        return [(expr.value, None)]
    if isinstance(expr, ast.Starred):
        return [(expr.value, None)]
    if isinstance(expr, ast.Subscript):
        # slice 可能是下标表达式（d[int|None]）或 ast.Slice（s[int|None:2]）
        return [(expr.value, None), (expr.slice, "subscript")]
    if isinstance(expr, ast.Slice):
        return [(expr.lower, "slice"), (expr.upper, "slice"), (expr.step, "slice")]
    if isinstance(expr, ast.Call):
        # 装饰器位 / 类关键字实参位的实参沿用专用标签（定位价值更高）
        arg_label = _CALL_ARG_SPECIALIZE.get(parent_label, "call_arg")
        kw_label = _CALL_ARG_SPECIALIZE.get(parent_label, "call_kw")
        return ([(expr.func, "call_func")]
                + [(a, arg_label) for a in expr.args]
                + [(kw.value, kw_label) for kw in expr.keywords])
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        return [(e, "container") for e in expr.elts]
    if isinstance(expr, ast.Dict):
        # keys 里可能有 None（** 展开），跳过
        return ([(k, "dict_key") for k in expr.keys if k is not None]
                + [(v, "dict_value") for v in expr.values])
    if isinstance(expr, ast.Compare):
        # 比较式两侧都在比较语境里求值 → 同标 compare，避免左右标签不一致
        return [(expr.left, "compare")] + [(c, "compare") for c in expr.comparators]
    if isinstance(expr, ast.IfExp):
        return [(expr.test, "if_test"), (expr.body, None), (expr.orelse, None)]
    if isinstance(expr, ast.NamedExpr):
        # walrus（:=）：值在**该语句求值时**立即求值（3.9 导入期炸）
        return [(expr.value, "walrus")]
    if isinstance(expr, ast.FormattedValue):
        # f-string 插值：value（被格式化的值）与 format_spec（嵌套格式说明，
        # 如 f"{v:{int|None}}"）**两者都会在导入期求值** —— 3.9.23 实测
        # format_spec 位同样 TypeError（族谱全景表未单列此位，属族谱外新增，
        # 由本轮独立猎捕发现）。两处都收，避免 format_spec 位漏报。
        return [(expr.value, "fstring"), (expr.format_spec, "fstring")]
    if isinstance(expr, ast.JoinedStr):
        return [(v, "fstring") for v in expr.values]
    if isinstance(expr, ast.Lambda):
        # 只收默认值；体不收（延迟求值）
        return ([(d, "lambda_default") for d in expr.args.defaults]
                + [(d, "lambda_kwdefault") for d in expr.args.kw_defaults if d is not None])
    if isinstance(expr, (ast.Await, ast.Yield, ast.YieldFrom)):
        # 延迟求值位：3.9 导入期不炸 → 不收（族谱全景表 E 类「不报合理」）
        return []
    if isinstance(expr, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
        return ([(expr.elt, "container")]
                + [(g.iter, "for_iter") for g in expr.generators]
                + [(c, "comp_if") for g in expr.generators for c in g.ifs])
    if isinstance(expr, ast.DictComp):
        return ([(expr.key, "dict_key"), (expr.value, "dict_value")]
                + [(g.iter, "for_iter") for g in expr.generators]
                + [(c, "comp_if") for g in expr.generators for c in g.ifs])
    return []


def _scan_expr(expr: ast.expr | None, label: str, out: list) -> None:
    """在「求值位」内扫描 BitOr 节点（位置闸的第二半：只认白名单位置）。

    label 是当前位置标签；向「原地求值」子表达式下降时沿用它，向「独立求值位」
    下降时换成子位置标签（内层优先 ⇒ 命中文案落在最内层位置）。
    每个节点最多访问一次 ⇒ 同一处 X|Y 只报一条。
    """
    if expr is None:
        return
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):
        out.append((expr, label))
    for child, child_label in _sub_positions(expr, label):
        _scan_expr(child, label if child_label is None else child_label, out)
def _scan_target(target: ast.expr, out: list) -> None:
    """扫描赋值/删除目标位：只有下标目标会被求值（``d[int|None] = 1``）。"""
    if isinstance(target, ast.Subscript):
        _scan_expr(target.value, "generic", out)
        _scan_expr(target.slice, "subscript", out)


def _scan_body(stmts: list[ast.stmt], out: list) -> None:
    """扫描一条语句序列（模块体 / 函数体 / 类体 / 复合语句体）。"""
    for stmt in stmts:
        _scan_stmt(stmt, out)


def _scan_stmt(stmt: ast.stmt, out: list) -> None:
    """扫描一条语句的求值位（语句层白名单）。

    纪律：每个语句节点只被访问一次——处理完本语句的专属求值位后，
    其余子节点走 _scan_children 递归，**不重复**扫已处理过的字段
    （否则同一处 X|Y 会被报两次）。
    """
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        # 默认值在 def 行求值 → 导入期即炸（SUG-2 首证，危害同级于赋值位）。
        # 注：默认值不在 ast.arg 上（3.9 的 ast.arg 无 default 属性），而在
        # args.defaults / args.kw_defaults 上——写 getattr(arg,"default") 会恒为
        # None，整条默认参数位静默失效（PK-schema-005 同款恒假守卫陷阱）。
        for d in stmt.args.defaults:
            _scan_expr(d, "default", out)
        for d in stmt.args.kw_defaults:
            if d is not None:
                _scan_expr(d, "kwdefault", out)
        for dec in stmt.decorator_list:
            _scan_expr(dec, "decorator", out)
        _scan_body(stmt.body, out)
        return
    if isinstance(stmt, ast.ClassDef):
        for b in stmt.bases:
            _scan_expr(b, "class_base", out)
        for kw in stmt.keywords:
            _scan_expr(kw.value, "class_kw", out)
        for dec in stmt.decorator_list:
            _scan_expr(dec, "decorator", out)
        _scan_body(stmt.body, out)
        return
    if isinstance(stmt, ast.Expr):
        _scan_expr(stmt.value, "expr_stmt", out)
        return
    if isinstance(stmt, ast.Assign):
        for t in stmt.targets:
            _scan_target(t, out)
        _scan_expr(stmt.value, "assign", out)
        return
    if isinstance(stmt, ast.AnnAssign):
        # 注解（stmt.annotation）归注解道，本函数不碰（修复指引相反）
        _scan_target(stmt.target, out)
        if stmt.value is not None:
            _scan_expr(stmt.value, "annassign", out)
        return
    if isinstance(stmt, ast.AugAssign):
        _scan_target(stmt.target, out)
        _scan_expr(stmt.value, "augassign", out)
        return
    if isinstance(stmt, ast.Return):
        _scan_expr(stmt.value, "return", out)
        return
    if isinstance(stmt, ast.Delete):
        for t in stmt.targets:
            _scan_target(t, out)
        return
    if isinstance(stmt, ast.If):
        _scan_expr(stmt.test, "if_test", out)
        _scan_body(stmt.body, out)
        _scan_body(stmt.orelse, out)
        return
    if isinstance(stmt, ast.While):
        _scan_expr(stmt.test, "if_test", out)
        _scan_body(stmt.body, out)
        _scan_body(stmt.orelse, out)
        return
    if isinstance(stmt, ast.For):
        _scan_expr(stmt.iter, "for_iter", out)
        _scan_target(stmt.target, out)
        _scan_body(stmt.body, out)
        _scan_body(stmt.orelse, out)
        return
    if isinstance(stmt, ast.AsyncFor):
        _scan_expr(stmt.iter, "for_iter", out)
        _scan_target(stmt.target, out)
        _scan_body(stmt.body, out)
        return
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        for item in stmt.items:
            _scan_expr(item.context_expr, "with_ctx", out)
        _scan_body(stmt.body, out)
        return
    if isinstance(stmt, ast.Assert):
        _scan_expr(stmt.test, "assert_test", out)
        _scan_expr(stmt.msg, "assert_test", out)
        return
    if isinstance(stmt, ast.Raise):
        _scan_expr(stmt.exc, "raise_exc", out)
        _scan_expr(stmt.cause, "raise_exc", out)
        return
    if isinstance(stmt, ast.Try):
        _scan_body(stmt.body, out)
        for h in stmt.handlers:
            if h.type is not None:
                _scan_expr(h.type, "raise_exc", out)
            _scan_body(h.body, out)
        _scan_body(stmt.orelse, out)
        _scan_body(stmt.finalbody, out)
        return
    # 其余语句（Break/Continue/Pass/Global/Import/Match 等）走通用兜底
    _scan_children(stmt, out)


def _scan_children(node: ast.AST, out: list) -> None:
    """通用兜底：按子节点类型递归（语句→语句位；表达式→求值位）。

    兜底的排除纪律：ast.arg / ast.arguments 的注解与默认值已在定义位处理，
    此处不重复进入，否则注解道与表达式道会双报同一处 X|Y。
    """
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.stmt):
            _scan_stmt(child, out)
        elif isinstance(child, ast.expr):
            _scan_expr(child, "generic", out)
        elif isinstance(child, (ast.arg, ast.arguments)):
            continue  # 注解归注解道；默认值已在定义位处理
        elif isinstance(child, ast.withitem):
            _scan_expr(child.context_expr, "with_ctx", out)
        elif isinstance(child, ast.comprehension):
            _scan_expr(child.iter, "for_iter", out)
            for cond in child.ifs:
                _scan_expr(cond, "comp_if", out)
        elif isinstance(child, ast.excepthandler):
            if child.type is not None:
                _scan_expr(child.type, "raise_exc", out)
            _scan_body(child.body, out)


def _collect_union_sites(tree: ast.AST) -> list[tuple[ast.BinOp, str]]:
    """收集「可求值上下文」里的 BitOr 节点（位置闸；类型性闸在调用方）。

    这是「求值位白名单」的入口：只有被 _scan_stmt / _scan_expr 显式列为求值位
    的子树才被扫描——**不是**全树找 BinOp(BitOr)。全树扫描会把
    ``flags = READ | WRITE``、``x = a | b`` 这类合法位运算全部误报。
    """
    out: list[tuple[ast.BinOp, str]] = []
    body = getattr(tree, "body", None)
    if isinstance(tree, (ast.Module, ast.Interactive)):
        for stmt in body:
            _scan_stmt(stmt, out)
    elif isinstance(tree, ast.stmt):
        _scan_stmt(tree, out)
    else:
        _scan_expr(tree, "generic", out)
    return out


def _union_expression_hits(tree: ast.AST) -> list[str]:
    """检测「立即求值表达式」里的 X|Y（表达式道；A-1 判定 + S-1 walrus + SUG 扩围）。

    背景（待办清单 A-1 + 复验报告 S-1 + SUG-1/SUG-2 族谱扩围）：
    ``MyT = int | None``、``if (w := int | None):``、``def f(x=int | None):``、
    ``@deco(int | None)`` 这类 X|Y 表达式，在 3.9 下模块导入求值时直接 TypeError，
    而 compileall 只查语法层照样放过。旧判定 _uses_union_annotation 只遍历注解
    位置，漏掉全部表达式位；S-1 补了 walrus，但仍只覆盖「赋值语句的 value」。

    设计要点（**求值位白名单**，不是「全树找 BinOp(BitOr)」）：
      ① 位置闸（第一道）：收集范围 = 「会被求值的表达式位置」，由
         _collect_union_sites → _scan_stmt / _scan_expr 逐节点分派决定
         （语句位 / 定义位 / 调用位 / 容器位 / 下标位 / 比较位 / f-string 位 …）。
         若改成全树扫描，``flags = READ | WRITE``、``x = a | b`` 这类合法位运算
         会大量误报——白名单是第一道**位置**闸。
      ② 类型性闸（第二道）：只认「两个操作数均为类型性节点」的 BitOr
         （None 常量 / 已知内建类型名 / typing 成员 / 其上的 Attribute/Subscript）。
         任何不确定（未知名字、未知节点形态）一律不报，宁漏勿假阳。
      ③ 两道闸缺一不可：位置闸挡住「合法位运算落在危险位」，类型性闸挡住
         「危险位上的普通位运算」。

    覆盖的求值位置（族谱全景表 §6 的 A/C/D 类判定源，标签见 _EVAL_LBL）：
      赋值 / 带注解赋值 / 增强赋值 / walrus / 表达式语句 / 返回值 / 条件表达式 /
      迭代表达式 / 上下文表达式 / 断言与异常表达式 / 默认参数 / 关键字专用默认参数 /
      装饰器实参 / 类基类与类关键字实参 / 调用实参 / 关键字实参 / 容器字面量元素 /
      字典字面量键值 / 下标 / 切片 / 比较 / f-string 插值 / lambda 默认参数。

    边界声明（如实记录，不假装全覆盖）：
      - **不覆盖 await 操作数、lambda 体、yield 表达式**：3.9.23 实测导入期
        **不炸**（协程体、lambda 体、生成器产出都延迟到调用/await/迭代时才求值），
        属「潜伏缺陷 + 调用图分析」范畴，超出本守卫「导入期求值即炸」的使命；
        报它们是误报（族谱全景表 E 类判定「不报合理」）。lambda / 函数的
        **默认值**仍覆盖（定义期即求值 → 导入期炸）。
      - **不覆盖注解位**：注解由 _uses_union_annotation（注解道）管辖，两道修复
        指引相反不可混用（PK-guard-005 双道分流）。
      - **不覆盖 from typing import X as Y 的别名形态**：_is_typeish 的名字集合
        只收本名与 typing 模块别名，别名导入（如 ``Opt[int] | None``）判负 →
        漏报（已知边界，如实留痕；属别名解析域，不在本判定范围）。
      - 同一处 X|Y 只报一次：取**最内层**求值位置标签（内层优先），不重复报。
    **注意**：本判定不看未来态——表达式在 3.9 是立即求值的，
    ``from __future__ import annotations`` 对它无效，因此调用方文案绝不提示
    加 future import（见 check_static_closure 内表达式道文案）。
    """
    hits: list[str] = []
    typing_aliases = _typing_aliases(tree)
    for sub, label_key in _collect_union_sites(tree):
        if isinstance(sub.op, ast.BitOr) and all(
            _is_typeish(op, typing_aliases) for op in (sub.left, sub.right)
        ):
            label = _EVAL_LBL.get(label_key, label_key)
            hits.append(f"第 {sub.lineno} 行{label}使用了 X|Y")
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
        # ── 注解道（_uses_union_annotation）────────────────────────────────
        # PEP 604 联合注解（X | Y）在 3.9 需 future annotations 才能延迟求值。
        # 文案指 future —— 对裸注解**有效**修复（3.9.23 实测：加 future 后不炸）。
        if _uses_union_annotation(tree) and not has_future:
            notes.append(f"{rel}: 使用 X|Y 注解但缺 from __future__ import annotations")
        # ── 表达式道（_union_expression_hits）──────────────────────────────
        # 赋值/walrus/默认参数/装饰器/实参/下标/比较/f-string 等**会被求值**的
        # 表达式位上的 X|Y，在 3.9 导入求值时直接 TypeError；future import 对
        # 表达式**无效**（future 只延迟注解求值）——文案绝不提示加 future，
        # 套错文案等于给错误修复指引（PK-guard-005 双道分流：两道指引相反）。
        # 指路 Optional/Union 或升 3.10；hits 自带位置标签（如「默认参数」）
        # 便于定位到具体求值位。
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
