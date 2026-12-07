"""Verify the RF65 evidence and emit the original IF-5 run row for D3."""

import os
from argparse import Namespace
from pathlib import Path

from check_report import check_report
from d3_contract.artifacts import digest, read_json
from d3_contract.engines import verify_if5
from interfaces import ledger
from request import (
    MODE,
    NATIVE_POLICY,
    check_fields,
    create_json,
    entrypoint,
    native_argv,
    registered_request,
    report_path,
    require,
)


def verify_native(path: Path, request: dict, package: dict, case: dict, folder: Path) -> dict:
    """Reconcile literal launcher data with native binding, stdout and report."""
    binding = folder / "native_binding.json"
    stdout = folder / "native.stdout"
    stderr = folder / "native.stderr"
    report = report_path(folder, request)
    check_fields(case, {"binding": read_json(binding)}, "Native binding")
    receipt = read_json(folder / "execution_receipt.json")
    check_fields(
        receipt,
        {
            "schema": "d3-e2-execution-receipt-v1",
            "argv": native_argv(request, package, folder),
            "exit_code": 0,
            "request_sha256": digest(path),
            "binary_sha256": package["binary_sha256"],
            "source_commit": package["source_commit"],
            "source_tree": package["source_tree"],
            "binding_sha256": digest(binding),
            "stdout_sha256": digest(stdout),
            "stderr_sha256": digest(stderr),
            "report_sha256": digest(report),
            "requested_mode": MODE,
            "native_mode_or_resource_rejection": None,
        },
        "Execution receipt",
    )
    observed = read_json(stdout)
    expected = {
        **case["binding"],
        "binding_sha256": receipt["binding_sha256"],
        "digest_version": request["digest_version"],
        "effective_mode": MODE,
        "engine": "E2",
        "resource_policy": NATIVE_POLICY,
        "run_id": request["run_id"],
    }
    require(
        observed == expected, "Native observation mismatch (identity, digest or effective mode)"
    )
    # Strict equality also rejects e.g. true where an integer k or count is expected.
    check_fields(observed, expected, "Native observation")
    require(observed["effective_mode"] in package["effective_modes"], "Unapproved effective mode")
    return receipt


def verify(path: Path) -> int:
    """Publish the ledger and observation only after real verification."""
    request, package, case, folder = registered_request(path)
    report = report_path(folder, request)
    observation = folder / "observation.json"
    ledger_path = folder / "if5_run.jsonl"
    for artifact in (observation, ledger_path):
        require(
            not artifact.exists() and not artifact.is_symlink(),
            f"Existing verification artifact: {artifact.name}",
        )
    summary = check_report(report, request, package, case)
    receipt = verify_native(path, request, package, case, folder)
    on_kaggle = bool(os.environ.get("KAGGLE_KERNEL_RUN_TYPE")) or Path("/kaggle/input").is_dir()
    account = os.environ.get("SEMINAR_KAGGLE_ACCOUNT", "").strip() if on_kaggle else "local-cpu"
    require(bool(account), "Set SEMINAR_KAGGLE_ACCOUNT to the declared Kaggle account handle")
    args = Namespace(
        if4=report,
        check_if4=str(Path(ledger.__file__).with_name("check_if4.py")),
        run_id=request["run_id"],
        experiment=request["experiment_id"],
        session=request["session_id"],
        account=account,
        attempt=request["attempt"],
        repetition=request["repetition"],
        timestamp=None,
        case_id=request["case_id"],
        engine="E2",
        exit_code=0,
        source_commit=package["source_commit"],
        binary_sha256=package["binary_sha256"],
        workload_sha256=request["workload_id"],
        runner_status=None,
        outer_wall_ns=None,
        cpu_model=None,
        note=(
            f"D3 retry for slot {request['slot_id']}. See D3 attempt history."
            if request["attempt"] > 1
            else None
        ),
    )
    registered = {
        "case_id": request["case_id"],
        "dataset": case["binding"]["dataset"],
        "data_group": "NetFlow",
        "query_type": case["query_id"],
        "k": request["k"],
    }
    try:
        row = ledger.build_from_if4(args, registered_case=registered)
        row["result_file"] = report.name
        ledger.append_record(ledger_path, row, registered_case=registered)
    except ledger.LedgerError as error:
        raise ValueError(str(error)) from error
    verify_if5(ledger_path, summary, report, request, package)
    create_json(
        observation,
        {
            **{
                key: request[key]
                for key in (
                    "run_id",
                    "case_id",
                    "engine",
                    "workload_id",
                    "input_sha256",
                    "coordinates",
                    "namespace",
                    "semantics",
                    "k",
                    "digest_version",
                    "requested_mode",
                )
            },
            "effective_mode": MODE,
            "fallback_reason": None,
            "timing_contract": package["timing_contract"],
            "measurement_mode": package["measurement_mode"],
            "effective_limits": package["effective_limits"],
            "if4_check": "PASS",
            "if5_check": "PASS",
            "indices_sha256": case["indices_sha256"],
            "original_query_id": case["query_id"],
            "source_sha256": request["source_sha256"],
            "d2_workload_sha256": package["workload_sha256"],
            "native_binding_sha256": receipt["binding_sha256"],
            "execution_receipt_sha256": digest(folder / "execution_receipt.json"),
        },
    )
    return 0


if __name__ == "__main__":
    entrypoint(verify)
