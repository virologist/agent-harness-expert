#!/usr/bin/env python3
"""三源同步后校验钩子（独立后置命令，不挂 git hook）。

设计依据：02-design/架构设计文档.md §8.3 / §9.1 / §9.2 / §10.2 / §16.4。

校验内容：
  A. CANON↔MIRROR：git HEAD parity + status；未提交改动单列 uncommitted note，
     与 HEAD 漂移区分（不误判为漂移）。
  B. CANON↔EXPERT_DIR：逐文件比对（排除集见 §10.2）；6 个符号链接 fixture 用
     islink + readlink + 目标存在性判定，不用字节比对；运行时目录不进比对；
     自指归档 JSON（evals/results/sync-check.json）比对时剔除纯易变时间戳字段
     （captured_at）后比语义内容（A-3 裁决方案 3，防自指 content-diff）。
  C. 关键门禁文件三源存在性：run_tests.py / run_benchmark.py / validate_expert.py / ci.yml。
  D. 配置口径漂移（必检，error 级）：CANON↔MIRROR、CANON↔EXPERT 逐一比对
     .gitignore 内容，差异判 config-drift。目标态写死为三源统一（CANON 为基准，
     D-13 管家裁决）。当前实况（CANON 已加 .harness-kb/、另两源未加）应报红。
  D1 特殊：EXPERT_DIR 出现 settings.json -> unexpected-extra + "禁止手工补写"。

不挂 git hook 的理由：EXPERT_DIR 非 git 仓库、hook 不随包分发、三源拓扑不同。

退出码：0=一致；1=漂移/配置漂移（error）；2=不可核对（git 失败/路径缺失）。
路径纪律：CANON 根从本文件位置解析；MIRROR/EXPERT 用 --mirror/--expert 或
env AHE_MIRROR/AHE_EXPERT 覆盖，默认值来自本团队三源拓扑（可覆盖非硬编码）。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

# CANON 根：本脚本位于 CANON/scripts/，parents[1] 即 CANON
CANON = Path(__file__).resolve().parents[1]
# 三源拓扑默认位置（可用 argv/env 覆盖）
DEFAULT_MIRROR = "/Users/biodog/Library/CloudStorage/OneDrive-Personal/GPT/Claude/agent-harness-expert"
DEFAULT_EXPERT = "/Users/biodog/.workbuddy/plugins/marketplaces/experts/plugins/agent-harness-expert"

# §10.2 排除集：注意 .gitignore 不在其中——它是配置口径文件，必须参与 config-drift 比对
# 单一事实源：compare_trees 刻意不收 exclude 形参（SUG-02——形参被忽略是哑参数，
# 真被使用则调用方可漏检 .gitignore），一律取本常量；§8.3 原签名据此简化。
# 注：集合里不再写 "*.pyc" 字面项——按路径段等于匹配永远命不中该通配；
# .pyc 由 _is_excluded 的 part.endswith(".pyc") 分支处理（该分支务必保留）。
EXCLUDE = frozenset({
    ".git", "settings.json", ".downloaded_at", "__pycache__",
    ".pytest_cache", ".claude", ".remember", "receipts", ".harness-kb",
    "02-design", ".venv-py39",
})
# D1 特殊：settings.json 是 CANON 发布资产，EXPERT_DIR 出现即为违规
D1_FORBIDDEN_IN_EXPERT = "settings.json"
# C 关键门禁文件（相对 CANON 根）
CRITICAL_FILES = [
    "tests/run_tests.py",
    "evals/run_benchmark.py",
    "scripts/validate_expert.py",
    ".github/workflows/ci.yml",
]
# 配置口径文件（D 必检）
CONFIG_FILES = [".gitignore"]
# A-3 自指消解：JSON 比对时剔除的「纯易变字段」单一事实源。
# 背景（待办清单 A-3 / PK-release-004）：sync-check.json 参与三源比对，同时每次
# 运行都改写自身 captured_at ⇒ 跑完 check_sync 必然产生一处 content-diff + 一处
# uncommitted note（实测复现：第一次 rc=0 但改写归档，第二次即报
# [content-diff] evals/results/sync-check.json，rc=1）。破法（主理人裁决方案 3
# 「剔除 captured_at 及其它纯易变字段」）：比对时先解析 JSON、剔除
# VOLATILE_JSON_FIELDS 后比语义内容，保住 D-10「结果 JSON 入 git」约束，且
# **不动 EXCLUDE 排除集**（§10.2 单一事实源纪律，04-test 具独立审计价值）。
# 入集判据（"纯易变"的边界）：字段描述的是「探针在何时/何 HEAD 上采集」，属于
# 运行时自我指涉元数据，不是需要三源对齐的内容——
#   captured_at：每次运行必然变化（时点戳）；
#   git_head：每次运行写入当时 HEAD，归档提交后必然落后一笔、永远追不平
#     （实测：对齐态第二次运行即因 git_head 4618565≠e78ccb8 报语义不一致）。
# 零检测增益论证：真实的三源 commit 漂移由 A 段 read_head 实时 parity 硬校验
# 独立守护（error 级），归档内的 git_head 对该守卫无任何补充——剔除它不放过
# 任何真实漂移。语义层（version / exit_code / all_pass / items）仍全量比对：
# 本剔除集不是"JSON 差异豁免"，只豁免"纯运行时刻"这一个维度。
VOLATILE_JSON_FIELDS = frozenset({"captured_at", "git_head"})
# 命中该集合的 JSON 归档文件（相对路径；精确匹配，防通配误伤合法产物——PK-ci-001）
VOLATILE_JSON_FILES = frozenset({"evals/results/sync-check.json"})
# 注：7 个 design_*.md fixture 中，6 个是 symlink、1 个
# (design_boundary_headings_only.md) 是普通文件；一律按实际 is_symlink() 动态判定，
# 不按文件名前缀假设，避免误伤普通文件 fixture。


class GitError(RuntimeError):
    """git rev-parse 失败 / 路径缺失 -> 退出码 2。"""


@dataclass(frozen=True)
class SyncPaths:
    """CANON / MIRROR / EXPERT 三源路径（§8.3）。"""

    canon: Path
    mirror: Path
    expert: Path


@dataclass(frozen=True)
class DiffItem:
    """差异条目（§9.2）。"""

    path: str
    kind: str  # content-diff / missing / symlink-broken / symlink-kind-mismatch / unexpected-extra / config-drift / uncommitted
    note: str


def read_head(repo: Path) -> str:
    """git -C <repo> rev-parse HEAD；失败抛 GitError（不以“一致”兜底）。"""
    if not (repo / ".git").exists():
        raise GitError(f"非 git 仓库或路径缺失: {repo}")
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"git rev-parse 调用异常: {repo} ({exc})") from exc
    if proc.returncode != 0:
        raise GitError(f"git rev-parse 失败: {repo} ({(proc.stderr or proc.stdout).strip()[-200:]})")
    head = proc.stdout.strip()
    if not head:
        raise GitError(f"git rev-parse 返回空: {repo}")
    return head


def _porcelain(repo: Path) -> list[str] | None:
    """读取工作区未提交改动（仅 CANON/MIRROR 等 git 仓库调用）。

    返回 None 表示「查不到」——git 调用异常或返回非 0；**不得**用空列表 [] 兜底，
    因为 [] 的语义是"工作区干净"，会把"未提交改动"这条 note 静默吞掉
    （与 PK-contract-001 同型的静默失败）。调用方必须把 None 呈现为
    ``uncommitted: unavailable``，而不是"无事发生"。
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return [ln for ln in proc.stdout.splitlines() if ln.strip()]


def _is_excluded(rel: str) -> bool:
    """判断相对路径是否命中排除集（逐段等于匹配 + .pyc 后缀分支）。"""
    parts = PurePosixPath(rel).parts
    for part in parts:
        if part in EXCLUDE:
            return True
        if part.endswith(".pyc"):
            return True
    return False


def _symlink_target_exists(link: Path) -> bool:
    """解析符号链接目标存在性（相对链接所在目录）。"""
    try:
        target = os.readlink(link)
    except OSError:
        return False
    t = Path(target)
    if not t.is_absolute():
        t = link.parent / t
    return t.exists()


def _compare_symlink(rel: str, src_link: Path, dst_link: Path) -> list[DiffItem]:
    """符号链接专门判定：islink + readlink + 目标存在性，不用字节比对。"""
    diffs: list[DiffItem] = []
    if not dst_link.is_symlink():
        diffs.append(DiffItem(rel, "symlink-kind-mismatch",
                              "源为符号链接、目标为普通文件（或缺失），禁止用字节比对蒙混"))
        return diffs
    try:
        src_target = os.readlink(src_link)
        dst_target = os.readlink(dst_link)
    except OSError as exc:
        diffs.append(DiffItem(rel, "symlink-broken", f"readlink 失败: {exc}"))
        return diffs
    if src_target != dst_target:
        diffs.append(DiffItem(rel, "symlink-broken",
                              f"链接目标不一致: src={src_target}, dst={dst_target}"))
    if not _symlink_target_exists(dst_link):
        diffs.append(DiffItem(rel, "symlink-broken", f"符号链接目标不存在: {dst_link} -> {dst_target}"))
    return diffs


def _json_content_equal(sp: Path, dp: Path) -> bool | None:
    """JSON 语义比对：剔除 VOLATILE_JSON_FIELDS 后比结构化内容。

    返回 True/False = 语义判定结论；返回 None = 解析失败（任意一侧非 JSON、
    畸形、编码异常），调用方**回退字节比对**（绝不把"解析不了"当"内容一致"——
    与 PK-contract-002 同型纪律：不用兜底值伪装结论）。比对前先检查两侧是否
    同为合法 JSON：一侧合法一侧畸形本身就是 content-diff，走字节比对自然报出。
    """
    try:
        left = json.loads(sp.read_text(encoding="utf-8"))
        right = json.loads(dp.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None

    def strip_volatile(obj):
        """递归剔除 VOLATILE_JSON_FIELDS 内的纯易变字段（防御性递归到嵌套结构）。"""
        if isinstance(obj, dict):
            return {k: strip_volatile(v) for k, v in obj.items()
                    if k not in VOLATILE_JSON_FIELDS}
        if isinstance(obj, list):
            return [strip_volatile(x) for x in obj]
        return obj

    return strip_volatile(left) == strip_volatile(right)


def compare_trees(src: Path, dst: Path) -> list[DiffItem]:
    """逐文件比对两棵目录树；符号链接按专门逻辑判定，不按字节。

    排除集固定取模块常量 EXCLUDE（§10.2 单一事实源）；刻意不提供 exclude 形参，
    以免调用方传入自定义集而把 .gitignore 等配置口径文件漏出比对范围（那会让
    D 段 config-drift 守卫静默失效）。配置口径文件（CONFIG_FILES）在下方单独
    排除，转由 _compare_config 专用判定。
    A-3：命中 VOLATILE_JSON_FILES 的 JSON 走 _json_content_equal 语义比对
    （剔除 captured_at 后比较），其余文件维持字节比对不变。
    """
    diffs: list[DiffItem] = []
    if not src.is_dir() or not dst.is_dir():
        raise GitError(f"比对目录缺失: src={src}, dst={dst}")

    src_files: dict[str, Path] = {}
    dst_files: dict[str, Path] = {}
    for base, bucket in ((src, src_files), (dst, dst_files)):
        for p in base.rglob("*"):
            # 只纳入文件与符号链接；目录本身不参与内容比对（否则 Is a directory 噪音）
            if not (p.is_file() or p.is_symlink()):
                continue
            rel = p.relative_to(base).as_posix()
            if _is_excluded(rel):
                continue
            # 配置口径文件由 D 段专用逻辑判 config-drift，不在此按普通字节比对，
            # 避免同一差异既报 content-diff 又报 config-drift（性质不同，勿混淆）。
            if rel in CONFIG_FILES:
                continue
            bucket[rel] = p

    all_rel = sorted(set(src_files) | set(dst_files))
    for rel in all_rel:
        sp, dp = src_files.get(rel), dst_files.get(rel)
        if sp is None:
            note = "D1: EXPERT_DIR 出现 settings.json，禁止手工补写（宿主同步会覆盖）" \
                if rel == D1_FORBIDDEN_IN_EXPERT else "目标源多出文件"
            diffs.append(DiffItem(rel, "unexpected-extra", note))
            continue
        if dp is None:
            diffs.append(DiffItem(rel, "missing", "目标源缺少该文件"))
            continue

        # 命中符号链接（含 6 个 design_*.md fixture）：走专门判定，不用字节比对。
        # 只要任一侧是 symlink 就走此分支：变体②把 symlink 换成字节相同的普通
        # 文件时，会因 is_symlink() 不一致报 symlink-kind-mismatch。
        if sp.is_symlink() or dp.is_symlink():
            if sp.is_symlink():
                diffs.extend(_compare_symlink(rel, sp, dp))
            else:
                diffs.append(DiffItem(rel, "symlink-kind-mismatch",
                                      "目标为符号链接、源为普通文件（或缺失）"))
            continue

        # 普通文件比对：A-3 命中自指归档（如 sync-check.json）走 JSON 语义比对，
        # 剔除纯易变字段（captured_at）后比较——时间戳漂移不再自造 content-diff；
        # 语义层（exit_code / items / git_head 等）漂移照常报。解析失败回退字节
        # 比对（None ≠ True，"解析不了"绝不当"内容一致"兜底）。其余文件不变。
        try:
            if rel in VOLATILE_JSON_FILES:
                equal = _json_content_equal(sp, dp)
                if equal is None:
                    equal = sp.read_bytes() == dp.read_bytes()
                if not equal:
                    diffs.append(DiffItem(rel, "content-diff", "语义内容不一致（已剔除易变时间戳字段后仍不同）"))
            elif sp.read_bytes() != dp.read_bytes():
                diffs.append(DiffItem(rel, "content-diff", "字节内容不一致"))
        except OSError as exc:
            diffs.append(DiffItem(rel, "content-diff", f"读取失败: {exc}"))
    return diffs


def _compare_config(canon: Path, other: Path, label: str) -> list[DiffItem]:
    """D 配置口径漂移：逐行比对 .gitignore 内容，差异判 config-drift（error）。"""
    diffs: list[DiffItem] = []
    cp, op = canon / ".gitignore", other / ".gitignore"
    if not cp.is_file():
        diffs.append(DiffItem(".gitignore", "config-drift", f"CANON 缺少 .gitignore（{label}）"))
        return diffs
    if not op.is_file():
        diffs.append(DiffItem(".gitignore", "config-drift", f"{label} 缺少 .gitignore"))
        return diffs
    try:
        c_lines = cp.read_text(encoding="utf-8").splitlines()
        o_lines = op.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        diffs.append(DiffItem(".gitignore", "config-drift", f"读取失败: {exc}"))
        return diffs
    if c_lines != o_lines:
        only_c = sorted(set(c_lines) - set(o_lines))
        only_o = sorted(set(o_lines) - set(c_lines))
        diffs.append(DiffItem(
            ".gitignore", "config-drift",
            f"{label} 与 CANON 不一致（目标态：三源统一，CANON 为基准）"
            f"；仅 CANON 有: {only_c}；仅 {label} 有: {only_o}",
        ))
    return diffs


def _run_checks(paths: SyncPaths) -> tuple[list[DiffItem], list[DiffItem]]:
    """返回 (errors, notes)。errors 计入退出码 1；notes 仅提示（如 uncommitted）。"""
    errors: list[DiffItem] = []
    notes: list[DiffItem] = []

    # A. CANON↔MIRROR HEAD parity
    canon_head = read_head(paths.canon)       # 失败抛 GitError -> rc2
    mirror_head = read_head(paths.mirror)     # 失败抛 GitError -> rc2
    if canon_head != mirror_head:
        errors.append(DiffItem("HEAD", "content-diff",
                               f"CANON={canon_head}, MIRROR={mirror_head}"))
    # A 附：未提交改动单列 note（不误判为漂移）
    for label, repo in (("CANON", paths.canon), ("MIRROR", paths.mirror)):
        changes = _porcelain(repo)
        if changes is None:
            # 查不到 ≠ 干净：必须显式报"不可得"，否则"未提交改动"这条 note 静默消失
            notes.append(DiffItem(
                "worktree", "uncommitted",
                f"{label} uncommitted: unavailable（git status 调用失败或返回非 0，"
                f"不得据此认定工作区干净）",
            ))
        elif changes:
            notes.append(DiffItem("worktree", "uncommitted",
                                  f"{label} 有未提交改动（{len(changes)} 项）: "
                                  + "; ".join(changes[:6])))

    # B. CANON↔EXPERT 逐文件比对
    if not paths.expert.is_dir():
        raise GitError(f"EXPERT_DIR 路径缺失: {paths.expert}")
    errors.extend(compare_trees(paths.canon, paths.expert))

    # D1 特殊（显式独立检查）：settings.json 在 EXCLUDE 集中会被 compare_trees 过滤，
    # 但「EXPERT 出现 settings.json」本身是 D1 违规（F-05：宿主过滤、禁止手工补写），
    # 必须单独判定，否则该守卫恒不触发（假完成）。CANON 有、EXPERT 无才是合法态。
    if (paths.expert / D1_FORBIDDEN_IN_EXPERT).exists():
        errors.append(DiffItem(
            D1_FORBIDDEN_IN_EXPERT, "unexpected-extra",
            "D1: EXPERT_DIR 出现 settings.json，禁止手工补写（宿主同步会覆盖；"
            "F-05：程序不依赖该文件）",
        ))

    # C. 关键门禁文件三源存在性
    for rel in CRITICAL_FILES:
        for label, base in (("CANON", paths.canon), ("MIRROR", paths.mirror), ("EXPERT", paths.expert)):
            if not (base / rel).exists():
                errors.append(DiffItem(rel, "missing", f"{label} 缺少关键门禁文件"))

    # D. 配置口径漂移（error 级，必检）
    errors.extend(_compare_config(paths.canon, paths.mirror, "MIRROR"))
    errors.extend(_compare_config(paths.canon, paths.expert, "EXPERT"))

    return errors, notes


def _git_head(root: Path) -> str:
    """CANON HEAD（结果溯源字段）。"""
    try:
        return read_head(root)
    except GitError:
        return "unknown"


def _write_result(root: Path, out_path: Path, version: str, exit_code: int,
                  errors: list[DiffItem], notes: list[DiffItem]) -> None:
    """按 §9.1 统一外壳落盘 sync-check.json。"""
    payload = {
        "version": version,
        "git_head": _git_head(root),
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "interpreter": None,
        "exit_code": exit_code,
        "all_pass": not errors,
        "items": [{"path": d.path, "kind": d.kind, "note": d.note} for d in errors + notes],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果已落盘: {out_path}")


def _plugin_version(root: Path) -> str:
    try:
        data = json.loads((root / ".codebuddy-plugin" / "plugin.json").read_text(encoding="utf-8"))
        return str(data.get("version", ""))
    except (OSError, json.JSONDecodeError):
        return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="三源同步后校验钩子（独立后置命令）；退出码 0=一致 1=漂移 2=不可核对"
    )
    ap.add_argument("--canon", default=str(CANON), help="CANON 根（默认本脚本所在包的根）")
    ap.add_argument("--mirror", default=os.environ.get("AHE_MIRROR", DEFAULT_MIRROR),
                    help="MIRROR 根（覆盖 env AHE_MIRROR）")
    ap.add_argument("--expert", default=os.environ.get("AHE_EXPERT", DEFAULT_EXPERT),
                    help="EXPERT_DIR 根（覆盖 env AHE_EXPERT）")
    ap.add_argument("--json", default=str(CANON / "evals" / "results" / "sync-check.json"),
                    help="结果落盘路径")
    args = ap.parse_args(argv)

    paths = SyncPaths(
        canon=Path(args.canon).expanduser().resolve(),
        mirror=Path(args.mirror).expanduser().resolve(),
        expert=Path(args.expert).expanduser().resolve(),
    )
    out_path = Path(args.json).expanduser().resolve()

    try:
        errors, notes = _run_checks(paths)
    except GitError as exc:
        print(f"[check_sync] 不可核对: {exc}", file=sys.stderr)
        _write_result(paths.canon, out_path, _plugin_version(paths.canon), 2,
                      [DiffItem("git", "config-drift", str(exc))], [])
        return 2

    print(f"CANON:  {paths.canon}")
    print(f"MIRROR: {paths.mirror}")
    print(f"EXPERT: {paths.expert}")
    print(f"\n配置漂移 / 文件差异（error，{len(errors)} 项）:")
    for d in errors:
        print(f"  [{d.kind}] {d.path}: {d.note}")
    print(f"\n提示（note，{len(notes)} 项，不判漂移）:")
    for d in notes:
        print(f"  [{d.kind}] {d.path}: {d.note}")

    exit_code = 1 if errors else 0
    _write_result(paths.canon, out_path, _plugin_version(paths.canon), exit_code, errors, notes)
    print(f"\n判定: {'三源一致' if exit_code == 0 else '检出漂移（error 级）'}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
