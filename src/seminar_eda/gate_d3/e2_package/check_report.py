"""D3 checker entry point using the owner IF-4 checker with registered identity."""

import sys
from pathlib import Path

from d3_contract.engines import parse_if4
from interfaces.check_if4 import Checker
from request import registered_request, report_path, require


def check_report(report: Path, request: dict, package: dict, case: dict) -> dict:
    """Validate IF-4 structure and all planned steps before ledger admission."""
    checker = Checker(str(report), registered_case_id=request["case_id"]).run()
    require(not checker.errors, "IF-4 checker: " + "; ".join(checker.errors))
    steps, summary = parse_if4(
        report, request["run_id"], request["case_id"], "E2", list(case["operations"])
    )
    require(summary["status"] == "PASS", "IF-4 incomplete native report")
    require(summary["limits"] == package["effective_limits"]["if4"], "IF-4 limits mismatch")
    for step in steps:
        result = step["digest"]
        if result["count"] == 0:
            require(
                result["sum_h1"] == result["xor_h2"] == "0" * 16,
                "Invalid IF-3 empty digest",
            )
    return summary


def main() -> int:
    """Validate the D3 report against the adjacent request and pinned registration."""
    try:
        require(len(sys.argv) == 2, "Usage: check_report.py RUN_ID.run.jsonl")
        report = Path(sys.argv[1]).resolve()
        path = report.parent / "request.json"
        request, package, case, folder = registered_request(path)
        require(report == report_path(folder, request), "IF-4 report path mismatch")
        check_report(report, request, package, case)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"IF-4 complete: {report.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
