"""Check all source notebooks and optionally run the audit in a fresh kernel."""

import argparse
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-audit", action="store_true")
    args = parser.parse_args()
    paths = sorted((ROOT / "notebooks").glob("*.ipynb"))
    if [path.name[:2] for path in paths] != [f"{index:02}" for index in range(6)]:
        raise ValueError("Expected six notebooks numbered 00 through 05")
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
        notebook = nbformat.read(paths[0], as_version=4)
        client = NotebookClient(notebook, timeout=60, kernel_name="python3")
        client.execute(cwd=str(ROOT), env={**os.environ, "SEMINAR_PROJECT_ROOT": str(ROOT)})
        for cell in notebook.cells:
            for output in cell.get("outputs", []):
                if output.output_type == "stream" and output.name == "stdout":
                    print(output.text, end="")
        print("Executed audit in a fresh local kernel. Source notebooks were untouched.")


if __name__ == "__main__":
    main()
