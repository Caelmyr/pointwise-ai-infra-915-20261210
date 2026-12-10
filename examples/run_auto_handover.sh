#!/usr/bin/env bash
# 从本机任意目录重跑“扫描小格 → 开口板提经卡”自动交机示例。
# 用法: examples/run_auto_handover.sh [--ledger /path/loom.log] [--fresh]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"
export PYTHONDONTWRITEBYTECODE=1
exec python3 -u "${SCRIPT_DIR}/auto_handover.py" "$@"
