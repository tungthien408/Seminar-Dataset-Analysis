"""Hand-written test inputs. No fixtures contain published dataset rows."""

import gzip
import json
import subprocess
import tarfile
import tempfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import zstandard

from seminar_eda.config import SessionPaths, parse_registry
from seminar_eda.gate_b import newsp, snap, snb
from seminar_eda.gate_b.acquire import acquire_inputs, input_specs, inspect_input
from seminar_eda.gate_b.run import publish_run, run_validation, verify_run
from seminar_eda.sources import SourceBlockedError

ROOT = Path(__file__).resolve().parents[1]


def _tar_zst(path: Path, members: dict[str, bytes]) -> None:
    with (
        path.open("wb") as raw,
        zstandard.ZstdCompressor().stream_writer(raw) as compressed,
        tarfile.open(fileobj=compressed, mode="w|") as tar,
    ):
        for name, payload in members.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(payload)
            tar.addfile(entry, BytesIO(payload))


class AdapterTests(TestCase):
    def test_snap_preserves_direction_and_reports_failures(self) -> None:
        data = b"# Nodes: 8 Edges: 6\n# FromNodeId\tToNodeId\n1\t2\n2\t1\n1\t2\n3\t3\nA\t4\n"
        directed = snap.scan_edges(BytesIO(data), 20, directed=True)
        undirected = snap.scan_edges(BytesIO(data), 20, directed=False)
        self.assertEqual(directed["scope"], "complete_file")
        self.assertEqual(directed["header_source_reported"]["vertices"], 8)
        self.assertEqual(directed["header_source_reported"]["columns"], ["FromNodeId", "ToNodeId"])
        self.assertEqual(directed["endpoint_ids_seen"], 3)
        self.assertEqual(directed["repeated_edges"], 1)
        self.assertEqual(undirected["repeated_edges"], 2)
        self.assertEqual(directed["self_loops"], 1)
        self.assertEqual(directed["malformed_records"], 1)

    def test_snap_reads_only_a_prefix_from_gzip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.gz"
            with gzip.open(path, "wb") as file:
                for _ in range(20):
                    file.write(b"10\t20\n" * 100_000)
            result, _ = snap.inspect(path, 3, directed=True)
            self.assertEqual(result["scope"], "prefix")
            self.assertEqual(result["lines_checked"], 3)
            self.assertEqual(result["repeated_edges"], 2)

    def test_snb_table_quality_and_update_order(self) -> None:
        entity = snb.inspect_table(BytesIO(b"id|name\n1|A\n2|\nBAD|B\n3|x|y\n4|\xff\n"), 10)
        self.assertEqual(entity["rows_checked"], 5)
        self.assertEqual(entity["empty_field_rows"], 1)
        self.assertEqual(entity["wrong_field_count"], 1)
        self.assertEqual(entity["invalid_id_rows"], 1)
        self.assertEqual(entity["non_utf8_rows"], 1)
        self.assertEqual(entity["role"], "entity")
        updates = snb.inspect_updates(BytesIO(b"9|0|1|A\n8|0|1|B\n7|0|8|C\n"), 10, "person")
        self.assertEqual(updates["event_time_descents"], 1)
        self.assertEqual(updates["operation_counts"], {1: 2})
        self.assertEqual(updates["invalid_prefix_rows"], 1)

    def test_snb_inventory_counts_embedded_copies_once(self) -> None:
        person = b"9|0|1|A\n"
        forum = b"10|2|5|A\n11|2|6|B\n"
        props = b"ldbc.snb.interactive.num_events:5\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            snapshot, stream = path / "snapshot.zst", path / "stream.zst"
            _tar_zst(
                snapshot,
                {
                    "v1/dynamic/person_0_0.csv": b"id|name\n1|A\n2|B\n",
                    "v1/dynamic/person_knows_person_0_0.csv": b"Person.id|Person.id\n1|2\n",
                    "v1/updateStream_0_0_person.csv": person,
                },
            )
            _tar_zst(
                stream,
                {
                    "stream/updateStream.properties": props,
                    "stream/updateStream_0_0_person.csv": person,
                    "stream/updateStream_0_0_forum.csv": forum,
                },
            )
            details, rows = snb.inspect(snapshot, stream, 1, 100_000)
        self.assertEqual(details["embedded_stream_matches"], {"updateStream_0_0_person.csv": True})
        self.assertEqual(details["update_physical_rows"], 3)
        self.assertEqual(details["update_metadata_declared_events"], 5)
        operations = [row["value"] for row in rows if row["metric"] == "operation_1"]
        self.assertEqual(operations, [1])

    def test_snb_tar_byte_cap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.zst"
            _tar_zst(path, {"fixture/dynamic/person_0_0.csv": b"id\n1\n"})
            with self.assertRaisesRegex(ValueError, "byte budget"):
                snb.inspect(path, path, 3, 256)

    def test_newsp_independent_ordered_streams_and_state_hash(self) -> None:
        g0 = b"v 1 1\nv 2 1\nv 3 2\ne 1 2 3\n"
        insert = b"e 2 3 4\n-e 3 2 4\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("netflow/data_graph/Ndata.graph", g0)
                archive.writestr("netflow/data_graph/Ninsertion.graph", insert)
                archive.writestr("netflow/data_graph/Ndeletion10.graph", "-e 2 1 3\n")
                archive.writestr("netflow/data_graph/Ndeletion20.graph", "-e 1 2 8\ne 1 3 4\n")
                archive.writestr("netflow/data_graph/Ndeletion30.graph", "v 4 2\n")
                archive.writestr("netflow/Nquery/q", g0)
            result, _ = newsp.inspect(path, 10, 100_000, {"Ndata.graph": sha256(g0).hexdigest()})
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                newsp.inspect(path, 10, 100_000, {"Ndata.graph": "0" * 64})
        streams = result["streams"]
        self.assertEqual(streams["Ninsertion.graph"]["replay_applied"], 2)
        self.assertEqual(
            streams["Ninsertion.graph"]["tracked_final_state_sha256"],
            sha256(b"2\t3\tabsent\n").hexdigest(),
        )
        self.assertEqual(streams["Ndeletion10.graph"]["replay_status"], "success")
        self.assertEqual(streams["Ndeletion20.graph"]["first_unapplied_line"], 1)
        self.assertEqual(streams["Ndeletion20.graph"]["reason"], "edge_missing_or_wrong_label")
        self.assertEqual(streams["Ndeletion30.graph"]["replay_status"], "unavailable")
        self.assertEqual(result["g0_streaming_scan"]["vertex_records"], 3)

    def test_newsp_out_of_range_and_malformed_records(self) -> None:
        for text in (b"v 4294967296 0", b"e 1 -2 0", b"-e 1 2", b"other 0", b""):
            self.assertIsNone(newsp.record(text, static=False))
        self.assertIsNone(newsp.record(b"-v 1 0", static=True))


class WorkflowTests(TestCase):
    def setUp(self) -> None:
        self.sources = {
            entry["id"]: entry
            for entry in parse_registry((ROOT / "configs/datasets.json").read_bytes())
        }

    def test_denied_download_never_calls_curl(self) -> None:
        with patch("seminar_eda.gate_b.acquire.subprocess.run") as curl:
            with self.assertRaises(SourceBlockedError):
                acquire_inputs(self.sources["livejournal_snap_directed"], Path("unused"))
            curl.assert_not_called()

    def test_b1_public_source_is_opt_in_and_scoped(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory)
            with patch("seminar_eda.gate_b.acquire._download") as download:
                acquire_inputs(self.sources["livejournal_snap_undirected"], raw, gate_b1=True)
                download.assert_called_once()
                self.assertEqual(download.call_args.args[1].name, "com-lj.ungraph.txt.gz")
                with self.assertRaises(SourceBlockedError):
                    acquire_inputs(self.sources["livejournal_snap_directed"], raw, gate_b1=True)

    def test_download_failure_leaves_no_raw_and_report_is_failed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = SessionPaths(root / "data", root / "work", root / "out")
            failure = subprocess.CompletedProcess(["curl"], 22, "403", "Test HTTP 403")
            with patch("seminar_eda.gate_b.acquire.subprocess.run", return_value=failure):
                run = run_validation(ROOT, paths, "snb_interactive_v1", acquire=True)
            self.assertEqual(verify_run(run)["status"], "failed")
            self.assertIn("HTTP 403", (run / "run.log").read_text())
            self.assertFalse(list((paths.data / "raw/snb_interactive_v1").iterdir()))

    def test_missing_file_and_artifact_checksums(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = SessionPaths(root / "data", root / "work", root / "out")
            run = run_validation(ROOT, paths, "netflow_newsp")
            manifest = verify_run(run)
            self.assertEqual(manifest["status"], "blocked")
            self.assertEqual(manifest["inputs"], [])
            report = json.loads((run / "validation.json").read_bytes())
            self.assertIn("netflow.zip", report["reason"])
            published = publish_run(run, root / "persistent")
            self.assertEqual(verify_run(published), manifest)
            with self.assertRaises(FileExistsError):
                publish_run(run, root / "persistent")
            (published / "summary.csv").write_text("changed")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                verify_run(published)

    def test_checksum_for_supplied_file(self) -> None:
        source = self.sources["netflow_newsp"]
        item = input_specs(source)[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / item["name"]
            path.write_bytes(b"fixture bytes")
            item = {**item, "compressed_bytes": path.stat().st_size}
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                inspect_input(path, item)
