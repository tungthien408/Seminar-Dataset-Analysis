"""Run Gate D3 from a source checkout or extracted benchmark kit."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from seminar_eda.gate_d3.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
