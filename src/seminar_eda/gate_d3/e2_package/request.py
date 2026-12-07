"""Resolve a D3 request against the package's pinned NetFlow registration."""

import re
import sys
from pathlib import Path

from d3_contract.artifacts import digest, identity, read_json, write_json
from d3_contract.engines import adapter

MODE = "m2/dm-b/none/legacy"
NATIVE_POLICY = "native-full-uncapped"
FLAGS = (
    "--engine",
    "m2",
    "--anchor-mode",
    "dm-b",
    "--frontier-order",
    "legacy",
    "--candidate-validation",
    "legacy",
    "--nlf-mode",
    "none",
    "--neighbor-mode",
    "legacy",
)
KINDS = ("graph", "query", "stream")
ROOT = Path(__file__).resolve().parent


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def check_fields(actual: dict, expected: dict, context: str) -> None:
    for field, value in expected.items():
        require(
            field in actual and identity(actual[field]) == identity(value),
            f"{context} mismatch: {field}",
        )


def registered_request(path: Path) -> tuple[dict, dict, dict, Path]:
    """Check D3 identifiers, file bytes and the plan-derived registration."""
    request = read_json(path)
    folder = path.resolve().parent
    require(path.name == "request.json", "Expected D3 request.json")
    require(Path(request["report_dir"]).resolve() == folder, "Report directory mismatch")
    require(Path(request["package_root"]).resolve() == ROOT, "Package root mismatch")
    package = adapter(ROOT, request["package_manifest_sha256"], "E2")
    registration = read_json(ROOT / "netflow_registration.json")
    require(registration["schema"] == "d3-e2-netflow-registration-v1", "Registration schema")
    require(
        identity(request["resource_policy"]) == registration["resource_policy_sha256"],
        "D3 resource policy mismatch",
    )

    case = registration["cases"].get(request["workload_id"])
    require(case is not None, "Unregistered NetFlow workload_id")
    binding = case["binding"]
    operations = registration["operations"][case["stream_id"]]
    require(len(operations) == binding["updates"], "Registered stream length mismatch")
    check_fields(
        request,
        {
            "case_id": binding["case_id"],
            "k": binding["k"],
            "updates": binding["updates"],
            "namespace": binding["namespace"],
            "coordinates": case["coordinates"],
            "source_sha256": registration["raw_source_sha256"],
            "semantics": registration["semantics"],
            "digest_version": registration["digest_version"],
            "indices_sha256": case["indices_sha256"],
            "input_sha256": case["input_sha256"],
            "engine": "E2",
            "requested_mode": MODE,
        },
        "Registered request",
    )
    require(request["experiment_id"] in case["experiments"], "Unregistered experiment slot")
    rep = request["repetition"]
    require(
        type(rep) is int and 1 <= rep <= case["experiments"][request["experiment_id"]],
        "Invalid repetition",
    )
    check_fields(
        request,
        {
            "order_in_pair": 2 if rep % 2 else 1,
            "slot_id": identity([request["workload_id"], rep, "E2"]),
        },
        "D3 slot",
    )
    require(type(request["attempt"]) is int and request["attempt"] >= 1, "Invalid attempt")
    match = re.fullmatch(r"([A-Za-z0-9_]+)-[0-9]{4,}", request["run_id"])
    require(match is not None and match[1] == request["session_id"], "Run/session ID mismatch")
    # The D3 supervisor supplies exclusive staged paths for the lifetime of the attempt.
    require(set(request["input_paths"]) == set(KINDS), "Input path inventory mismatch")
    for kind in KINDS:
        source = Path(request["input_paths"][kind])
        require(
            source.is_absolute()
            and source.is_file()
            and not source.is_symlink()
            and digest(source) == case["input_sha256"][kind],
            f"Staged {kind} SHA-256 mismatch",
        )
    return request, package, {**case, "operations": operations}, folder


def report_path(folder: Path, request: dict) -> Path:
    """Return the native report path for the D3 run."""
    return folder / f"{request['run_id']}.run.jsonl"


def native_argv(request: dict, package: dict, folder: Path) -> list[str]:
    """Construct the bound RF65 invocation in the original external-ID namespace."""
    inputs = request["input_paths"]
    binding_path = folder / "native_binding.json"
    return [
        str(ROOT / package["binary"]),
        *FLAGS,
        "--resource-policy",
        "full",
        "--execution-purpose",
        "performance",
        "-d",
        inputs["graph"],
        "-q",
        inputs["query"],
        "-u",
        inputs["stream"],
        "-k",
        str(request["k"]),
        "--if4-run-id",
        request["run_id"],
        "--if4-case-id",
        request["case_id"],
        "--if4-binding",
        str(binding_path),
        "--if4-binding-sha256",
        digest(binding_path),
        "--output",
        str(report_path(folder, request)),
    ]


def create_json(path: Path, value: dict) -> None:
    """Create a record only in a fresh attempt folder."""
    require(not path.exists() and not path.is_symlink(), f"Existing artifact: {path.name}")
    write_json(path, value)


def entrypoint(action) -> None:
    """Implement D3's one-argument Python adapter convention."""
    try:
        require(len(sys.argv) == 2, f"Usage: {Path(sys.argv[0]).name} request.json")
        status = action(Path(sys.argv[1]))
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(str(error), file=sys.stderr)
        status = 2
    sys.exit(status)
