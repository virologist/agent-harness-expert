#!/usr/bin/env python3
"""F-03：Python 3.9.23 运行时实测载体（uv-managed，隔离 venv）。

主口径（三道门，任一不成立即不放行；每条都具备可失败输入）：
    0. 解释器身份门（fail-closed 前置门，在 resolve_interpreter 内硬拦）：
       解析出的 --version 必须含主口径 "3.9.23"，否则抛 UntrustedResult →
       退出码 2。可失败输入：--prefer 3.9.6 / 假 uv 指向系统解释器。
    1. run_tests.py 在 uv 3.9.23 下输出 114/114 且退出码 0；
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
_EXPECTED_TESTS = "114/114"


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


def resolve_interpreter(prefer: str = _PREFER, uv_bin: str = _DEFAULT_UV) -> InterpreterInfo:
    """优先 uv 托管 prefer（3.9.23）；失败重试 1 次；仍失败抛 UntrustedResult。

    绝不回退系统 python（D-02）。身份门在此 fail-closed：version 不含主口径
    3.9.23 即抛 UntrustedResult（退出码 2），因此本函数正常返回时身份已确定，
    下游不得再拿 source / is_py39 当判据（无失败输入 = 恒真）。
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
    # 用词边界正则整体匹配版本号，而非裸子串 in —— 子串会放过 "3.9.230"/"13.9.23"
    # 这类包含关系造成的假命中（3.9.230 并非 3.9.23）。
    # 解析出的 version 不含 3.9.23 → 直接判不可信（rc=2），绝不产出 uv-managed 绿。
    if not re.search(rf"\b{re.escape(_REQUIRED_VERSION)}\b", version):
        raise UntrustedResult(
            f"解释器版本 {version!r} 不含主口径 {_REQUIRED_VERSION}；3.9.6 等其它版本"
            f"不得充当门禁解释器（D-02），拒绝放行"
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

    # run_tests.py（纯标准库，无需 pytest 口径即可跑 114/114）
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
        description="F-03：uv 3.9.23 实测载体（114/114 + 16/16，主口径判据全绿才放行）"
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

        # 判据 2：114/114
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

        # 判据只剩两项，且两项都具备可失败输入（114/114 缺失、16/16 不达标、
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
