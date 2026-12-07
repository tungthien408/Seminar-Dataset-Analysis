"""Run one fresh, case-bound RF65 process under the D3 supervisor."""

import os
import subprocess
from pathlib import Path

from d3_contract.artifacts import digest
from request import (
    MODE,
    create_json,
    entrypoint,
    native_argv,
    registered_request,
    report_path,
    require,
)


def launch(path: Path) -> int:
    """Capture actual native stdout, stderr and exit status."""
    request, package, case, folder = registered_request(path)
    report = report_path(folder, request)
    require(not report.exists() and not report.is_symlink(), "Existing native report")
    binding = folder / "native_binding.json"
    create_json(binding, case["binding"])
    argv = native_argv(request, package, folder)
    require(os.access(argv[0], os.X_OK), "RF65 binary is not executable after staging")
    stdout = folder / "native.stdout"
    stderr = folder / "native.stderr"
    with stdout.open("xb") as out, stderr.open("xb") as err:
        result = subprocess.run(argv, stdout=out, stderr=err, check=False)
    diagnostic = stderr.read_text(errors="replace")
    # RF65 combines active DM-B and native resource conflicts in this diagnostic.
    condition = "IF4 requires active DM-B, no recovery and unlimited native work/address space"
    rejection = condition if condition in diagnostic else None
    create_json(
        folder / "execution_receipt.json",
        {
            "schema": "d3-e2-execution-receipt-v1",
            "argv": argv,
            "exit_code": result.returncode,
            "request_sha256": digest(path),
            "binary_sha256": digest(Path(argv[0])),
            "source_commit": package["source_commit"],
            "source_tree": package["source_tree"],
            "binding_sha256": digest(binding),
            "stdout_sha256": digest(stdout),
            "stderr_sha256": digest(stderr),
            "report_sha256": digest(report) if report.is_file() else None,
            "requested_mode": MODE,
            "native_mode_or_resource_rejection": rejection,
        },
    )
    if diagnostic:
        print(diagnostic, end="")
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    entrypoint(launch)
