#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
: "${WORK_ROOT:=/content/seminar_eda}"
: "${PYTHON_BIN:=python}"
export WORK_ROOT
export UV_CACHE_DIR="${UV_CACHE_DIR:-$WORK_ROOT/uv-cache}"
UV_BIN="${UV_BIN:-uv}"

"$PYTHON_BIN" -c 'import sys; sys.exit("Use Python 3.12, 3.13 or 3.14") if not (3, 12) <= sys.version_info[:2] < (3, 15) else print(sys.version)'
PYTHONPATH=src "$PYTHON_BIN" -c 'from pathlib import Path; from seminar_eda.config import resolve_paths; resolve_paths(Path.cwd(), colab=True)'
mkdir -p "$WORK_ROOT"
"$UV_BIN" --version
"$UV_BIN" export --python "$PYTHON_BIN" --locked --no-dev --no-emit-project --output-file "$WORK_ROOT/requirements-audit.txt"
audit_venv="$(mktemp -d "$WORK_ROOT/audit-venv.XXXXXX")"
"$UV_BIN" venv --python "$PYTHON_BIN" "$audit_venv"
"$UV_BIN" pip sync --python "$audit_venv/bin/python" --require-hashes --allow-empty-requirements "$WORK_ROOT/requirements-audit.txt"
PYTHONPATH=src "$audit_venv/bin/python" -c 'from seminar_eda.audit import run_audit; print("Audit import OK")'
PYTHONPATH=src "$audit_venv/bin/python" -m unittest discover -s tests -v
