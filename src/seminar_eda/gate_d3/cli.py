"""Command line for preparing, running and aggregating Gate D3 evidence."""

import argparse
from pathlib import Path
import time

from .aggregate import aggregate
from .artifacts import digest, encode, verify_zip
from .plan import export_plan, make_plan, read_config
from .runner import ARCHIVE_MANIFEST, run_experiment
from .workloads import materialize

DEFAULT_KIT = Path(__file__).resolve().parents[3]


def main(argv: list[str] | None = None) -> int:
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare")
    execute = sub.add_parser("run")
    combine = sub.add_parser("aggregate")
    verify = sub.add_parser("verify")
    for command in (prep, execute):
        command.add_argument("--kit", type=Path, default=DEFAULT_KIT)
        command.add_argument("--workload", type=Path, required=command is prep)
    execute.add_argument("--mode", choices=("DRY_RUN", "PILOT", "OFFICIAL"), default="DRY_RUN")
    execute.add_argument("--experiment", default="PILOT_D4")
    execute.add_argument("--engine", choices=("E1", "E2", "BOTH"), default="BOTH")
    execute.add_argument("--e1", type=Path)
    execute.add_argument("--e2", type=Path)
    execute.add_argument("--approval", type=Path)
    execute.add_argument("--resume", type=Path)
    execute.add_argument("--session-start", type=float, default=started)
    execute.add_argument("--output", type=Path, required=True)
    combine.add_argument("archives", nargs="+", type=Path)
    combine.add_argument("--output", type=Path, required=True)
    combine.add_argument("--experiment")
    combine.add_argument("--no-figures", action="store_true")
    verify.add_argument("archive", type=Path)
    args = parser.parse_args(argv)
    if args.action in ("prepare", "run"):
        config = read_config(args.kit / "configs")
        derived = args.kit / "configs/gate_d3_manifests"
        if args.action == "prepare":
            result = materialize(args.workload, config["gate_d3"], config["experiments"], derived)
            export_plan(derived, make_plan(config, derived), config)
        else:
            plan = make_plan(config, derived)
            result = run_experiment(
                args.kit,
                config,
                plan,
                args.experiment,
                args.mode,
                args.workload,
                {k: p for k, p in (("E1", args.e1), ("E2", args.e2)) if p is not None},
                args.output,
                resume=args.resume,
                approval=args.approval,
                start=args.session_start,
                engine=args.engine,
            )
    elif args.action == "aggregate":
        result = aggregate(
            args.archives, args.output, experiment=args.experiment, figures=not args.no_figures
        )
    else:
        checked = verify_zip(args.archive, ARCHIVE_MANIFEST, "files")
        result = {
            "archive": str(args.archive),
            "sha256": digest(args.archive),
            "verified_files": len(checked["files"]),
            "kind": checked["kind"],
        }
    print(encode(result).decode())
    return 2 if result.get("status") == "BLOCKED" or result.get("validation") == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
