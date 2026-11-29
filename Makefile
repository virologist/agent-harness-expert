# 门禁固化（管家节点裁决 D-06：独立后置命令 + Makefile target 两者都做）
# 在本包根（CANON）执行：make gate / make sync-check / make py39-smoke
# 路径全部相对包根解析，不硬编码绝对路径；MIRROR/EXPERT 可用环境变量覆盖。
PYTHON ?= python3
VER := $(shell $(PYTHON) -c 'import json;print(json.load(open(".codebuddy-plugin/plugin.json"))["version"])')

.PHONY: gate run-tests pytest benchmark validate py39-smoke sync-check all help

help:
	@echo "可用 target:"
	@echo "  make gate        跑 4 道门禁（run_tests + pytest + benchmark + validate_expert）"
	@echo "  make py39-smoke   F-03：uv 3.9.23 真实 3.9 实测（失败不可信，绝不回退 3.9.6）"
	@echo "  make sync-check   三源同步后校验（可设 AHE_MIRROR / AHE_EXPERT 覆盖路径）"
	@echo "  make all          gate + py39-smoke + sync-check"

# 4 道门禁：与 .github/workflows/ci.yml 同源口径（版本从 plugin.json 取纯数字）
gate: run-tests pytest benchmark validate
	@echo "[gate] 4 道门禁全部通过"

run-tests:
	@echo "[gate 1/4] run_tests.py"
	$(PYTHON) tests/run_tests.py

pytest:
	@echo "[gate 2/4] pytest"
	$(PYTHON) -m pytest tests/ -q

benchmark:
	@echo "[gate 3/4] benchmark --version $(VER)"
	$(PYTHON) evals/run_benchmark.py --version $(VER)

validate:
	@echo "[gate 4/4] validate_expert（本地复现载体，非平台官方）"
	$(PYTHON) scripts/validate_expert.py

py39-smoke:
	@echo "[F-03] Python 3.9 运行时实测"
	$(PYTHON) scripts/run_py39_smoke.py

sync-check:
	@echo "[P4] 三源同步后校验"
	$(PYTHON) scripts/check_sync.py

all: gate py39-smoke sync-check
