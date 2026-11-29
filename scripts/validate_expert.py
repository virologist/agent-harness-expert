#!/usr/bin/env python3
"""本地复现载体（local reproduction）——非 WorkBuddy 平台官方 validate_expert。

边界声明（强制）：本脚本仅做可静态判定的确定性结构校验（文件存在、JSON schema、
团队结构、README 口径行、版本一致性），口径与平台对齐但不等价；平台官方结果以
平台为准。所有 error/warning 信息以 [local] 前缀标识，避免与平台输出混淆。

设计依据：02-design/架构设计文档.md §8.2 / §9.1 / §9.2 / §16.3。
退出码：0=0 errors（可含 warnings）；1=≥1 error；2=manifest 畸形（结果不可信）。
路径纪律：CANON 根从本文件位置解析；结果落 CANON/evals/results/validate_expert.json。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BOUNDARY = (
    "本地复现载体（local reproduction），非 WorkBuddy 平台官方 validate_expert；"
    "仅做确定性结构校验，平台结果以平台为准，两者口径对齐但不等价。"
)

# V1 必需文件（相对 CANON 根）
REQUIRED_FILES = [
    "README.md",
    "settings.json",
    ".codebuddy-plugin/plugin.json",
    "tests/run_tests.py",
    "evals/run_benchmark.py",
    "skills/agent-harness-architect/scripts/check_design_doc.py",
]
# V4 README 三道门禁口径行的稳定锚点（结构校验，非内容语义判断）
README_GATE_LINES = [
    ("pytest", "**pytest**"),
    ("evals benchmark", "**evals benchmark**"),
    ("validate_expert", "**validate_expert**"),
]
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


class ManifestError(RuntimeError):
    """plugin.json/settings.json 畸形到无法取关键字段 -> 退出码 2，不得以通过兜底。"""


@dataclass(frozen=True)
class Manifest:
    """load_manifest 返回（§9.2）。"""

    plugin: dict
    settings: dict
    readme_text: str
    version: str


@dataclass
class CheckResult:
    """单条校验结果（§9.2）。"""

    id: str
    status: str  # ok / error / warning
    detail: str


@dataclass
class Summary:
    """summarize 返回（§9.2）。

    version 由 load_manifest 成功时的 manifest.version 注入；畸形路径下用占位。
    落盘时不再二次读取 plugin.json，避免畸形源导致崩溃/诊断丢失（R1 DEF-01）。
    """

    errors: int
    warnings: int
    exit_code: int
    version: str = "<unavailable>"
    items: list[dict] = field(default_factory=list)


def _load_json(path: Path, label: str) -> dict:
    """读取并解析 JSON；畸形抛 ManifestError（不静默吞错）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestError(f"[local] 无法读取 {label}: {path} ({exc})") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ManifestError(f"[local] {label} JSON 畸形: {path} ({exc})") from exc
    if not isinstance(data, dict):
        raise ManifestError(f"[local] {label} 顶层非对象: {path}")
    return data


def load_manifest(root: Path) -> Manifest:
    """读 plugin.json + settings.json + README；关键字段缺失抛 ManifestError -> rc2。"""
    plugin_path = root / ".codebuddy-plugin" / "plugin.json"
    settings_path = root / "settings.json"
    readme_path = root / "README.md"

    plugin = _load_json(plugin_path, "plugin.json")
    settings = _load_json(settings_path, "settings.json")

    try:
        readme_text = readme_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestError(f"[local] 无法读取 README.md: {readme_path} ({exc})") from exc

    version = plugin.get("version")
    if not isinstance(version, str) or not version:
        raise ManifestError("[local] plugin.json 缺有效 version 字段")
    return Manifest(plugin=plugin, settings=settings, readme_text=readme_text, version=version)


def run_checks(root: Path, manifest: Manifest) -> list[CheckResult]:
    """执行 V1-V5 全部结构校验项，返回逐项结果（error 信息带 [local] 前缀）。"""
    results: list[CheckResult] = []

    # V1 必需文件存在
    missing = [p for p in REQUIRED_FILES if not (root / p).exists()]
    results.append(CheckResult(
        id="V1.required_files",
        status="ok" if not missing else "error",
        detail=("必需文件齐全" if not missing
                else f"[local] 缺少必需文件: {', '.join(missing)}"),
    ))

    # V2 plugin.json schema
    plugin = manifest.plugin
    version = str(plugin.get("version", ""))
    schema_errors: list[str] = []
    if not VERSION_RE.match(version):
        schema_errors.append(f"version={version!r} 不匹配 ^\\d+\\.\\d+\\.\\d+$（不带 v）")
    agents = plugin.get("agents")
    if not isinstance(agents, list) or not agents:
        schema_errors.append("agents[] 缺失或为空")
    else:
        bad_agents = [a for a in agents if not isinstance(a, str) or not (root / a.lstrip("./")).is_file()]
        if bad_agents:
            schema_errors.append(f"agents[] 路径文件不存在: {bad_agents}")
    skills = plugin.get("skills")
    if not isinstance(skills, list) or not skills:
        schema_errors.append("skills[] 缺失或为空")
    else:
        bad_skills = [s for s in skills if not isinstance(s, str) or not (root / s.lstrip("./")).is_dir()]
        if bad_skills:
            schema_errors.append(f"skills[] 目录不存在: {bad_skills}")
    results.append(CheckResult(
        id="V2.plugin_schema",
        status="ok" if not schema_errors else "error",
        detail=("plugin.json schema 合法" if not schema_errors
                else "[local] " + "; ".join(schema_errors)),
    ))

    # V3 团队结构：agents 数 == memberAgents + 1，agentName == leadAgent
    team = plugin.get("teamInfo") if isinstance(plugin.get("teamInfo"), dict) else {}
    members = team.get("memberAgents")
    lead = team.get("leadAgent")
    team_errors: list[str] = []
    if not isinstance(agents, list):
        team_errors.append("agents[] 非数组，无法核对团队结构")
    elif not isinstance(members, list):
        team_errors.append("teamInfo.memberAgents 非数组")
    elif len(agents) != len(members) + 1:
        team_errors.append(f"agents 数={len(agents)} != memberAgents+1={len(members) + 1}")
    agent_name = plugin.get("agentName")
    if not isinstance(lead, str) or not lead:
        team_errors.append("teamInfo.leadAgent 缺失")
    elif agent_name != lead:
        team_errors.append(f"agentName={agent_name!r} != leadAgent={lead!r}")
    results.append(CheckResult(
        id="V3.team_structure",
        status="ok" if not team_errors else "error",
        detail=("团队结构自洽" if not team_errors
                else "[local] " + "; ".join(team_errors)),
    ))

    # V4 README 三道门禁口径行存在（确定性结构校验，非语义判断）
    lines = manifest.readme_text.splitlines()
    missing_lines = [label for label, anchor in README_GATE_LINES
                     if not any(anchor in ln for ln in lines)]
    results.append(CheckResult(
        id="V4.readme_gates",
        status="ok" if not missing_lines else "error",
        detail=("README 三道门禁口径行齐全" if not missing_lines
                else f"[local] README 缺少门禁口径行: {', '.join(missing_lines)}"),
    ))

    # V5 版本一致性：plugin.json version 与 README 头部“版本”行一致（允许 v 前缀）
    match = re.search(r"\*\*版本\*\*[：:]\s*v?(\d+\.\d+\.\d+)", manifest.readme_text)
    if not match:
        v5 = "[local] README 头部未找到 **版本** 行"
    elif match.group(1) != version:
        v5 = f"[local] 版本不一致: plugin.json={version}, README={match.group(1)}"
    else:
        v5 = ""
    results.append(CheckResult(
        id="V5.version_consistency",
        status="ok" if not v5 else "error",
        detail=("版本一致" if not v5 else v5),
    ))

    return results


def summarize(results: list[CheckResult]) -> Summary:
    """聚合 errors/warnings；0 errors -> 退出码 0。"""
    errors = sum(1 for r in results if r.status == "error")
    warnings = sum(1 for r in results if r.status == "warning")
    exit_code = 0 if errors == 0 else 1
    return Summary(
        errors=errors, warnings=warnings, exit_code=exit_code,
        items=[{"id": r.id, "status": r.status, "detail": r.detail} for r in results],
    )


def _git_head(root: Path) -> str:
    """读取 CANON HEAD；失败返回 unknown（仅作溯源字段，不阻断校验）。"""
    import subprocess
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=30,
        )
        return proc.stdout.strip() if proc.returncode == 0 else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _write_result(root: Path, out_path: Path, summary: Summary) -> None:
    """按 §9.1 统一外壳落盘 validate_expert.json。

    version 取自 summary.version（已由 load_manifest 注入），不重读 plugin.json——
    畸形路径下二次读取会再次抛 ManifestError 导致崩溃且诊断 JSON 丢失。
    """
    payload = {
        "version": summary.version,
        "git_head": _git_head(root),
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "interpreter": None,
        "exit_code": summary.exit_code,
        "all_pass": summary.errors == 0,
        "errors": summary.errors,
        "warnings": summary.warnings,
        "items": summary.items,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果已落盘: {out_path}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="本地 validate_expert 复现载体：" + BOUNDARY,
        epilog="边界：" + BOUNDARY,
    )
    ap.add_argument("--json", default=str(ROOT / "evals" / "results" / "validate_expert.json"),
                    help="结果落盘路径（默认 CANON/evals/results/validate_expert.json）")
    args = ap.parse_args(argv)
    out_path = Path(args.json).expanduser().resolve()

    try:
        manifest = load_manifest(ROOT)
    except ManifestError as exc:
        # 畸形路径：仍落盘诊断 JSON（exit_code=2），version 用占位，不重读畸形源
        print(f"[validate_expert] 载体异常（结果不可信）: {exc}", file=sys.stderr)
        items = [{"id": "manifest.load", "status": "error", "detail": str(exc)}]
        summary = Summary(errors=1, warnings=0, exit_code=2,
                          version="<unavailable>", items=items)
        _write_result(ROOT, out_path, summary)
        print("validate_expert: 1 errors（manifest 畸形，结果不可信）")
        return 2

    results = run_checks(ROOT, manifest)
    summary = summarize(results)
    summary.version = manifest.version  # 注入已解析版本，落盘不再重读 plugin.json
    for r in results:
        mark = {"ok": "OK", "error": "ERROR", "warning": "WARN"}.get(r.status, r.status.upper())
        print(f"[{mark}] {r.id}: {r.detail}")
    _write_result(ROOT, out_path, summary)
    print(f"validate_expert: {summary.errors} errors（本地复现载体，非平台官方）")
    return summary.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
