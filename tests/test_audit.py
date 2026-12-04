import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from seminar_eda.audit import run_audit
from seminar_eda.checkpoint import copy_checkpoint, verify_checkpoint
from seminar_eda.config import SessionPaths, parse_pilot, parse_registry, resolve_paths
from seminar_eda.sources import SourceBlockedError, adapter_for

ROOT = Path(__file__).resolve().parents[1]


class AuditTests(TestCase):
    def test_registry_and_all_real_adapters_blocked(self) -> None:
        sources = parse_registry((ROOT / "configs/datasets.json").read_bytes())
        self.assertEqual({source["dataset"] for source in sources}, {"D01", "D02", "D03"})
        for source in sources:
            with (
                self.subTest(source=source["id"]),
                self.assertRaisesRegex(SourceBlockedError, source["id"]),
            ):
                adapter_for(source).open_graph(Path("unused"))

    def test_missing_family_and_invalid_file_metadata_fail(self) -> None:
        data = json.loads((ROOT / "configs/datasets.json").read_bytes())
        data["sources"] = [source for source in data["sources"] if source["dataset"] != "D03"]
        with self.assertRaisesRegex(ValueError, "coverage"):
            parse_registry(json.dumps(data).encode())
        data["sources"][0]["files"][0]["compressed_bytes"] = True
        with self.assertRaisesRegex(ValueError, "compressed_bytes"):
            parse_registry(json.dumps(data).encode())

    def test_pilot_rejects_duplicate_seeds(self) -> None:
        config = json.loads((ROOT / "configs/pilot.json").read_bytes())
        config["seeds"] = [42, 42]
        with self.assertRaisesRegex(ValueError, "seeds"):
            parse_pilot(json.dumps(config).encode())

    def test_colab_roots_and_raw_isolation(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_paths(ROOT, colab=True).work, Path("/content/seminar_eda"))
        with patch.dict(os.environ, {"DATA_ROOT": "/tmp/raw", "OUTPUT_ROOT": "/tmp/raw/out"}):
            with self.assertRaisesRegex(ValueError, "DATA_ROOT"):
                resolve_paths(ROOT)

    def test_run_unique_and_verified_copy_refuses_overwrite_and_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = SessionPaths(root / "raw", root / "work", root / "out")
            run = run_audit(ROOT, paths)
            other_run = run_audit(ROOT, paths)
            self.assertNotEqual(run, other_run)
            manifest = verify_checkpoint(run)
            self.assertEqual(manifest["dataset_analysis_status"], "not_run")
            environment = json.loads((run / "environment.json").read_text(encoding="utf-8"))
            self.assertEqual(environment["python_executable"], sys.executable)
            published = copy_checkpoint(run, root / "persistent")
            self.assertEqual(manifest, verify_checkpoint(published))
            with self.assertRaises(FileExistsError):
                copy_checkpoint(run, root / "persistent")
            (run / "run.log").write_text("tampered", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "run.log"):
                verify_checkpoint(run)

    def test_validation_failure_leaves_status_without_success(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(ROOT / "configs", root / "configs")
            shutil.copyfile(ROOT / "uv.lock", root / "uv.lock")
            (root / "configs/datasets.json").write_text("{}", encoding="utf-8")
            paths = SessionPaths(root / "raw", root / "work", root / "out")
            with self.assertRaisesRegex(ValueError, "registry schema"):
                run_audit(root, paths)
            (run,) = (paths.output / "source_audit").iterdir()
            self.assertFalse((run / "manifest.json").exists())
            self.assertEqual(json.loads((run / "failure.json").read_text())["status"], "failed")
