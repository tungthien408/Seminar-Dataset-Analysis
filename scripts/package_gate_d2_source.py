"""Create a checksum-pinned Colab source ZIP from the current project files."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from seminar_eda.checkpoint import sha256_file

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output.resolve()
    sidecar = output.with_suffix(output.suffix + ".sha256")
    if output.exists() or sidecar.exists():
        raise FileExistsError("Source archive or sidecar already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    files = [
        *ROOT.glob("*.md"),
        ROOT / ".python-version",
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
    ]
    for name, extensions in {
        "configs": {".json"},
        "src": {".py"},
        "scripts": {".sh", ".py"},
        "tests": {".py", ".json"},
        "notebooks": {".ipynb"},
        "docs": {".md", ".csv", ".json"},
    }.items():
        files.extend(
            path
            for path in (ROOT / name).rglob("*")
            if not path.is_symlink()
            and path.is_file()
            and path.suffix in extensions
            and not any(part.startswith(".") for part in path.relative_to(ROOT).parts)
        )
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT))
    digest = sha256_file(output)
    with sidecar.open("x", encoding="ascii") as checksum:
        checksum.write(f"{digest}  {output.name}\n")
    print(f"{digest}  {output}")


if __name__ == "__main__":
    main()
