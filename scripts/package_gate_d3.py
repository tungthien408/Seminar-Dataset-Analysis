"""Build the compact D3 handoff with internal and external SHA-256 inventories."""

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seminar_eda.gate_d3.artifacts import archive_files, read_json  # noqa: E402
from seminar_eda.gate_d3.plan import make_plan, read_config  # noqa: E402

DOCS = (
    "EXPERIMENTAL_DESIGN",
    "QUERY_SUITES",
    "COMMON_INPUT_CONTRACT",
    "COMMON_OUTPUT_CONTRACT",
    "METRICS",
    "MEASUREMENT_PROTOCOL",
    "RESOURCE_POLICY",
    "BENCHMARK_ARCHITECTURE",
    "CHECKPOINT_RESUME_PROTOCOL",
    "TEAM_EXECUTION_PLAN",
    "KAGGLE_QUICKSTART",
    "GATE_D4_PILOT_PLAN",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "results/gate-d3/gate_d3_benchmark_kit.zip"
    )
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    config_root = ROOT / "configs"
    derived = config_root / "gate_d3_manifests"
    plan = make_plan(read_config(config_root), derived)
    if plan["plan_id"] != read_json(derived / "manifest.json")["plan_id"]:
        raise ValueError("Derived plans are stale. Run the prepare command first.")
    paths = [
        ROOT / name
        for name in (
            "GATE_D3_QUICKSTART.md",
            "GATE_D3_REPORT.md",
            "TEAM_HANDOFF.md",
            "VISUALIZATION_GUIDELINES.md",
            "pyproject.toml",
            "uv.lock",
            "scripts/run_gate_d3.py",
            "scripts/check_gate_d3_e2.py",
            "scripts/package_gate_d3.py",
            "notebooks/Seminar_Benchmark_Master.ipynb",
            "src/seminar_eda/__init__.py",
            "src/seminar_eda/gate_b/__init__.py",
            "src/seminar_eda/gate_b/newsp.py",
            "src/seminar_eda/gate_b/records.py",
        )
    ]
    paths += [ROOT / f"docs/{name}.md" for name in DOCS]
    paths += list((ROOT / "src/seminar_eda/gate_d3").glob("*.py"))
    paths += list(derived.iterdir())
    paths += [
        config_root / f"{name}.json"
        for name in ("gate_d3", "experiments", "resource_policy", "engine_registry")
    ]
    commit = (
        subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        if (ROOT / ".git").exists()
        else None
    )
    checksum = archive_files(
        args.output,
        ROOT,
        paths,
        {
            "kind": "D3_BENCHMARK_KIT",
            "schema_version": 1,
            "plan_id": plan["plan_id"],
            "source_base_commit": commit,
            "input_sha256": plan["input_sha256"],
        },
    )
    print(f"{checksum}  {args.output}")


if __name__ == "__main__":
    main()
