#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
: "${WORK_ROOT:=/content/seminar_eda}"
: "${PYTHON_BIN:=python}"
export WORK_ROOT
export UV_PYTHON_DOWNLOADS=never
UV_BIN="${UV_BIN:-uv}"

"$PYTHON_BIN" - <<'PY'
import sys

if not (3, 12) <= sys.version_info[:2] < (3, 15):
    sys.exit("Use Python 3.12, 3.13 or 3.14")
print(f"Runtime Python: {sys.executable} ({sys.version.split()[0]})")
PY
WORK_ROOT="$(PYTHONPATH=src "$PYTHON_BIN" -c 'from pathlib import Path; from seminar_eda.config import resolve_paths; print(resolve_paths(Path.cwd(), colab=True).work)')"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$WORK_ROOT/uv-cache}"
mkdir -p "$WORK_ROOT"
"$UV_BIN" --version
audit_venv="$(mktemp -d "$WORK_ROOT/audit-venv.XXXXXX")"
"$UV_BIN" venv --python "$PYTHON_BIN" "$audit_venv"
"$UV_BIN" export --python "$PYTHON_BIN" --locked --no-dev --no-emit-project \
    --output-file "$audit_venv/requirements-audit.txt"
"$UV_BIN" pip sync --python "$audit_venv/bin/python" --require-hashes \
    --allow-empty-requirements "$audit_venv/requirements-audit.txt"
PYTHONPATH=src "$audit_venv/bin/python" - <<'PY'
import sys

import seminar_eda.audit

if sys.prefix == sys.base_prefix:
    sys.exit("Expected a separate audit virtual environment")
print(f"Test Python: {sys.executable} ({sys.version.split()[0]})")
print("Audit import OK")
PY
PYTHONPATH=src "$audit_venv/bin/python" -m unittest discover -s tests -v
