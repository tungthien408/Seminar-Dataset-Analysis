"""Validate or verify bounded Gate B source checkpoints."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seminar_eda.config import resolve_paths  # noqa: E402
from seminar_eda.gate_b.run import publish_run, run_validation, verify_run  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--source")
    actions.add_argument("--verify", type=Path, metavar="RUN_DIR")
    actions.add_argument("--publish", type=Path, nargs=2, metavar=("RUN_DIR", "DEST_ROOT"))
    parser.add_argument("--acquire", action="store_true", help="GET verified inputs only")
    parser.add_argument("--row-limit", type=int)
    parser.add_argument(
        "--rights-reference", help="Non-secret reference to permission for supplied files"
    )
    args = parser.parse_args()
    if args.verify:
        manifest = verify_run(args.verify)
        print(f"Verified {manifest['run_id']} ({manifest['status']})")
        return 0
    if args.publish:
        print(publish_run(*args.publish))
        return 0
    paths = resolve_paths(ROOT, colab="COLAB_RELEASE_TAG" in os.environ)
    run = run_validation(
        ROOT,
        paths,
        args.source,
        row_limit=args.row_limit,
        acquire=args.acquire,
        rights_reference=args.rights_reference,
    )
    print(run)
    return int(verify_run(run)["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
