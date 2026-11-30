"""check_sync.py A-3 自指消解的回归测试。

背景（待办清单 v1.8.3 收尾 A-3 / PK-release-004）：sync-check.json 参与三源
比对，同时每次运行改写自身 captured_at ⇒ 跑完 check_sync 必然自造一处
content-diff。裁决方案 3：JSON 比对剔除易变时间戳字段后比语义内容。

纪律：EXCLUDE 排除集不动（§10.2 单一事实源）；「解析失败」绝不等于「内容一致」
（None 回退字节比对，不用兜底值伪装结论——PK-contract-002 同型）。
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from _harness import Workspace, eq, is_true, not_contains

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECK_SYNC = REPO_ROOT / "scripts" / "check_sync.py"

_spec = importlib.util.spec_from_file_location("check_sync", CHECK_SYNC)
_cs = importlib.util.module_from_spec(_spec)
sys.modules["check_sync"] = _cs
_spec.loader.exec_module(_cs)


def _write_archive(ws: Workspace, name: str, captured_at: str,
                   exit_code: int = 0) -> Path:
    """在 tmp 工作区写一份 sync-check 形态的归档 JSON，返回路径。"""
    payload = {
        "version": "1.8.3", "git_head": "deadbeef",
        "captured_at": captured_at,
        "interpreter": None, "exit_code": exit_code, "all_pass": exit_code == 0,
        "items": [],
    }
    return ws.write(f"evals/results/{name}",
                    json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


# ---------------------------------------------------------------------------
# 单元层：_json_content_equal 三分支
# ---------------------------------------------------------------------------

def test_a3_volatile_timestamp_only_diff_is_equal():
    """仅 captured_at 不同 → 语义相等 True（自指漂移被吞掉）。"""
    ws = Workspace()
    try:
        a = _write_archive(ws, "a.json", "2026-11-30T08:00:00+00:00")
        b = _write_archive(ws, "b.json", "2026-11-30T09:30:00+00:00")
        is_true(_cs._json_content_equal(a, b) is True,
                "仅时间戳差异必须判语义相等")
    finally:
        ws.cleanup()


def test_a3_semantic_drift_still_reported():
    """语义层漂移（exit_code / items）→ False 照报，易变字段剔除不是差异豁免。"""
    ws = Workspace()
    try:
        a = _write_archive(ws, "a.json", "2026-11-30T08:00:00+00:00", exit_code=0)
        b = _write_archive(ws, "b.json", "2026-11-30T08:00:00+00:00", exit_code=1)
        is_true(_cs._json_content_equal(a, b) is False,
                "exit_code 漂移必须判不一致（不得被易变字段剔除掩盖）")
    finally:
        ws.cleanup()


def test_a3_unparsable_json_falls_back_to_bytes():
    """解析失败 → None（调用方回退字节比对），绝不当「内容一致」兜底。"""
    ws = Workspace()
    try:
        good = _write_archive(ws, "a.json", "2026-11-30T08:00:00+00:00")
        bad = ws.write("evals/results/broken.json", "{这不是合法JSON")
        is_true(_cs._json_content_equal(good, bad) is None,
                "畸形 JSON 必须返回 None（回退字节比对），不得伪装相等")
    finally:
        ws.cleanup()


def test_a3_volatile_constant_is_single_source_of_truth():
    """易变字段集 = captured_at + git_head（两者均为运行时自我指涉元数据）；
    命中文件集为精确路径（防通配误伤——PK-ci-001 纪律）。"""
    eq(set(_cs.VOLATILE_JSON_FIELDS), {"captured_at", "git_head"},
       "纯易变字段集合应恰为 captured_at 与 git_head")
    eq(set(_cs.VOLATILE_JSON_FILES), {"evals/results/sync-check.json"},
       "易变归档文件集应为精确相对路径")


# ---------------------------------------------------------------------------
# 端到端：隔离三源沙箱，双跑 rc=0 且 sync-check.json 零 content-diff
# ---------------------------------------------------------------------------

def _prepare_sandbox(root: Path) -> None:
    """构造三源对齐的最小沙箱：关键文件齐全、.gitignore 一致、两仓 HEAD parity。"""
    import os
    import shutil
    for src in ("canon", "mirror", "expert"):
        base = root / src
        (base / "evals/results").mkdir(parents=True, exist_ok=True)
        for f in ("tests/run_tests.py", "evals/run_benchmark.py",
                  "scripts/validate_expert.py", ".github/workflows/ci.yml",
                  "README.md"):
            p = base / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("# fixture\n", encoding="utf-8")
        (base / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
        (base / "evals/results/sync-check.json").write_text(
            json.dumps({"version": "1.8.3", "git_head": "deadbeef",
                        "captured_at": "2026-11-30T08:00:00+00:00",
                        "exit_code": 0, "all_pass": True, "items": []},
                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    env = dict(os.environ,
               GIT_AUTHOR_DATE="2026-11-30T12:00:00 +0000",
               GIT_COMMITTER_DATE="2026-11-30T12:00:00 +0000",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    heads = []
    for repo in ("canon", "mirror"):
        g = root / repo / ".git"
        if g.exists():
            shutil.rmtree(g)
        subprocess.run(["git", "-C", str(root / repo), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(root / repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(root / repo), "commit", "-qm", "init"],
                       check=True, env=env)
        out = subprocess.run(["git", "-C", str(root / repo), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        heads.append(out.stdout.strip())
    eq(heads[0], heads[1], "沙箱两仓 HEAD 必须 parity（夹具自身正确性）")


def test_a3_double_run_no_content_diff_end_to_end():
    """验收原文：连续跑两次 check_sync，第二次不产生 content-diff。

    完整真实形态：CANON 工作区归档被上一次运行改写过 captured_at（未提交），
    三源树在 HEAD 态对齐——这正是自指陷阱的日常样貌。
    """
    ws = Workspace()
    try:
        _prepare_sandbox(ws.path)
        # 模拟「上一次运行已改写 CANON 工作区归档」的自指前置态
        arch = ws.path / "canon/evals/results/sync-check.json"
        data = json.loads(arch.read_text(encoding="utf-8"))
        data["captured_at"] = "2026-11-30T09:30:00+00:00"
        arch.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")

        cmd = [sys.executable, str(CHECK_SYNC),
               "--canon", str(ws.path / "canon"),
               "--mirror", str(ws.path / "mirror"),
               "--expert", str(ws.path / "expert")]
        # 第 1 次：rc=0 且零 content-diff（uncommitted note 允许存在——那是
        # 对「CANON 工作区归档被上次运行改写」的如实记录，非 error 级）
        r1 = subprocess.run(cmd + ["--json", str(ws.path / "out1.json")],
                            capture_output=True, text=True, timeout=120)
        eq(r1.returncode, 0,
           f"第 1 次应 rc=0\nstdout:\n{r1.stdout}\nstderr:\n{r1.stderr}")
        not_contains(r1.stdout, "content-diff", "第 1 次不得产生任何 content-diff")
        # 第 2 次：rc=0 且零 content-diff（验收原文）
        r2 = subprocess.run(cmd + ["--json", str(ws.path / "out2.json")],
                            capture_output=True, text=True, timeout=120)
        eq(r2.returncode, 0,
           f"第 2 次应 rc=0（验收原文）\nstdout:\n{r2.stdout}\nstderr:\n{r2.stderr}")
        not_contains(r2.stdout, "content-diff",
                     "第二次运行不得产生任何 content-diff")
        eq("三源一致" in r2.stdout, True, "第 2 次判定应为三源一致")
    finally:
        ws.cleanup()
