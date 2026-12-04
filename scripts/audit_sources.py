"""Run or verify the Gate A source audit."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seminar_eda.audit import run_audit  # noqa: E402
from seminar_eda.checkpoint import copy_checkpoint, verify_checkpoint  # noqa: E402
from seminar_eda.config import resolve_paths  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--colab", action="store_true")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verify", type=Path, metavar="RUN_DIR")
    action.add_argument("--publish", nargs=2, type=Path, metavar=("RUN_DIR", "DEST_ROOT"))
    args = parser.parse_args()
    if args.verify:
        print(f"Verified {verify_checkpoint(args.verify)['run_id']}")
    elif args.publish:
        print(copy_checkpoint(*args.publish))
    else:
        paths = resolve_paths(ROOT, colab=args.colab or "COLAB_RELEASE_TAG" in os.environ)
        print(run_audit(ROOT, paths))


if __name__ == "__main__":
    main()
