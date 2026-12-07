"""Check all source notebooks and optionally run the audit in a fresh kernel."""

import argparse
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]


def execute(path: Path) -> None:
    notebook = nbformat.read(path, as_version=4)
    client = NotebookClient(notebook, timeout=240, kernel_name="python3")
    client.execute(cwd=str(ROOT), env={**os.environ, "SEMINAR_PROJECT_ROOT": str(ROOT)})
    for cell in notebook.cells:
        for output in cell.get("outputs", []):
            if output.output_type == "stream" and output.name == "stdout":
                print(output.text, end="")
    print(f"Executed {path.name} in a fresh local kernel without saving cell outputs.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--execute-audit", action="store_true")
    action.add_argument("--gate-b", action="store_true", help="Validate source notebooks 01–03")
    action.add_argument("--execute-gate-b", action="store_true")
    action.add_argument("--gate-c", action="store_true", help="Validate Gate C Master source")
    action.add_argument("--gate-d1", action="store_true", help="Validate Gate D1 Master source")
    action.add_argument("--gate-d2", action="store_true", help="Validate Gate D2 Master source")
    action.add_argument(
        "--gate-d3", action="store_true", help="Validate Seminar Benchmark Master source"
    )
    args = parser.parse_args()
    paths = sorted(path for path in (ROOT / "notebooks").glob("*.ipynb") if path.name[0].isdigit())
    if args.gate_b or args.execute_gate_b:
        paths = [path for path in paths if path.name[:2] in {"01", "02", "03"}]
        expected = ["01", "02", "03"]
    else:
        expected = [f"{index:02}" for index in range(6)]
    if [path.name[:2] for path in paths] != expected:
        raise ValueError(f"Expected notebooks numbered {', '.join(expected)}")
    masters = {
        gate: ROOT / "notebooks" / f"Gate_{gate.upper()}_Master.ipynb" for gate in ("c", "d1", "d2")
    }
    masters["d3"] = ROOT / "notebooks" / "Seminar_Benchmark_Master.ipynb"
    selected = [path for gate, path in masters.items() if getattr(args, f"gate_{gate}")]
    if selected:
        paths = selected
    elif not (args.gate_b or args.execute_gate_b or args.execute_audit):
        paths.extend(master for master in masters.values() if master.exists())
    for path in paths:
        notebook = nbformat.read(path, as_version=4)
        nbformat.validate(notebook)
        for cell in notebook.cells:
            if cell.cell_type == "code":
                if cell.execution_count is not None or cell.outputs:
                    raise ValueError(f"Saved code outputs in {path.name}")
                compile(cell.source, f"{path.name}:{cell.id}", "exec")
        print(f"Validated {path.name}")
    if args.execute_audit:
        execute(paths[0])
    if args.execute_gate_b:
        for path in paths:
            execute(path)


if __name__ == "__main__":
    main()
