# Bàn giao thực nghiệm Seminar

## Trạng thái ngày 07/12/2026

| Hạng mục | Trạng thái |
|---|---|
| E2 Package | Project Lead đã chấp nhận (`REAL_E2_HANDOFF_ACCEPTED`). Kết quả Kaggle CPU do Lead xác nhận gồm 8/8 workload, 800/800 cập nhật, IF-4 và IF-5 đều PASS, 30/30 negative control bị từ chối đúng kỳ vọng. |
| E1 Package | `REAL_E1_INTEGRATION_PENDING`, pin vẫn là `null`. |
| Pilot D4 theo cặp | Chờ E1 Package, pin E1 đã duyệt và preflight trên Kaggle CPU. |
| Official benchmark | Đang khóa. Chỉ mở khi D4 đạt và Lead duyệt `OFFICIAL_AUTHORIZED`. |

Pin E2 là SHA-256 của `engine_manifest.json` đã kiểm thử: `38015de6fa013cc29f1c757df2197f9598b2a457dc13092b4da056ac6cee42d2`. [Engine registry](configs/engine_registry.json)

Bản bàn giao nằm ở `results/team-handoff/2026-12-07-e2-accepted/`, gồm `gate_d3_benchmark_kit.zip` và `gate_d3_benchmark_kit.zip.sha256`. Kit mới có plan ID và khóa thực thi mới. Khi resume, dùng kit khớp khóa của checkpoint. [Plan manifest](configs/gate_d3_manifests/manifest.json), [Checkpoint protocol](docs/CHECKPOINT_RESUME_PROTOCOL.md)

## Cập nhật trên Kaggle

1. Đối chiếu ZIP với sidecar bằng `sha256sum -c gate_d3_benchmark_kit.zip.sha256` từ thư mục bàn giao. Upload hai tệp vào phiên bản mới của Dataset kit private.
2. Trong [Master Notebook](notebooks/Seminar_Benchmark_Master.ipynb), dùng **Add Input** để gắn Kit mới, D2 workload run `20261207T003117Z-4d3eb9eb6724` và Dataset E2 hiện có. Điền `E2_ROOT` tới thư mục chứa `engine_manifest.json` và đặt `KAGGLE_ACCOUNT`.
3. Đặt `MODE="DRY_RUN"`, `EXPERIMENT_ID="PILOT_D4"` và `ENGINE="E2"` để kiểm preflight E2. Chọn **Save Version → Save & Run All** rồi xem preflight JSON trong **Notebook Output**. [Hướng dẫn Kaggle](docs/KAGGLE_QUICKSTART.md)

`ENGINE="BOTH"` dùng cho pilot D4 theo cặp, thực nghiệm official và phân tích cặp. `ENGINE="E1"` hoặc `"E2"` dùng với `PILOT_D4` để dry-run hoặc pilot chẩn đoán một engine đã có pin duyệt. ZIP chẩn đoán có `_single_E1_` hoặc `_single_E2_` và resume trong đúng phạm vi. Parity và speedup được tính từ evidence cặp hợp lệ.

## Thành viên phụ trách E1

1. Tạo `E1_package/` gồm `engine_manifest.json`, native executable, launcher Python, verifier Python, IF-4 checker, IF-5 ledger và toàn bộ helper runtime đã ghim. Manifest schema 1 dùng `engine="E1"`, `scope="engine-owner"`, source commit/tree, build identity, đường dẫn tương đối và SHA-256 của từng file. D3 yêu cầu `measurement_mode="if4-v2-digest"` và `timing_contract="IF4-cumulative-step"`. `effective_limits` phải khớp E2 cho lượt cặp. [Output contract](docs/COMMON_OUTPUT_CONTRACT.md)
2. Launcher nhận `python -B launcher.py request.json`, giữ IDs, k, graph, original Q và stream order, xuất `<run_id>.run.jsonl`. Verifier xuất `if5_run.jsonl` và `observation.json` khi đã đối chiếu native evidence, input identity và đủ các bước. Kiểm tuple set theo M0 trên fixture nhỏ, thử negative controls với identity và report bị cắt, rồi thử exact NetFlow XS/S. Giữ bằng chứng giải mã ordered coordinates, namespace NewSP và tập ENTERED/EXITED toàn cục. [Input contract](docs/COMMON_INPUT_CONTRACT.md), [Output contract](docs/COMMON_OUTPUT_CONTRACT.md)
3. Chạy `sha256sum E1_package/engine_manifest.json`, trao pin bằng kênh review riêng cùng package và evidence. Đối chiếu manifest và file hashes bằng loader D3 bên dưới. Owner và Lead xem xét định danh source/binary, IF-4/IF-5, M0, timing và runtime đích trước khi ghi pin chấp nhận.
4. Sau phê duyệt, ghi trạng thái chấp nhận và điền SHA-256 vào `engines.E1.package_manifest_sha256` trong `configs/engine_registry.json`. Tạo lại plan và đóng kit phiên bản mới bằng lệnh bên dưới. Gửi ZIP và sidecar để các thành viên dùng cùng phiên bản.
5. Upload nguyên cây `E1_package/` đã giải nén vào Dataset private, cấp quyền cho người chạy và dùng **Add Input**. Điền `E1_ROOT` thành thư mục Kaggle chứa manifest. Làm tương tự cho `E2_ROOT`, điền `KAGGLE_ACCOUNT`, rồi dùng `DRY_RUN` với `ENGINE="BOTH"`. CPU, RAM khả dụng, D2 ZIP, engine packages và pin phải qua preflight.

```bash
# Đối chiếu E1 tại thư mục kit đã giải nén. Dùng SHA-256 gửi qua kênh review.
PYTHONPATH=src python -B - "/path/to/E1_package" "<sha256>" <<'PY'
import sys
from pathlib import Path
from seminar_eda.gate_d3.engines import adapter, adapter_identity
print(adapter_identity(adapter(Path(sys.argv[1]), sys.argv[2], "E1")))
PY

# Sau khi pin được duyệt, chạy tại checkout dùng để xuất kit.
D2_WORKLOAD=/path/to/pinned/gate_d2_workload.zip
python -B scripts/run_gate_d3.py prepare --workload "$D2_WORKLOAD"
python -B scripts/package_gate_d3.py --output results/gate-d3/reviewed/gate_d3_benchmark_kit.zip
python -B scripts/run_gate_d3.py verify results/gate-d3/reviewed/gate_d3_benchmark_kit.zip
```

## Mở Gate D4 và official

- D4 dùng `MODE="PILOT"`, `EXPERIMENT_ID="PILOT_D4"`, `ENGINE="BOTH"` với cả hai package thật và pin đã duyệt. Giữ tám query gốc trên XS/S, k=0/1, 100 cập nhật và một cặp mỗi workload. Preflight yêu cầu RAM khả dụng 24 GiB cộng 2 GiB dự trữ, cùng các kiểm tra dữ liệu và package. Pilot cung cấp bằng chứng correctness, timing/resource và checkpoint trên Kaggle CPU. [Pilot plan](docs/GATE_D4_PILOT_PLAN.md)
- Sau khi D4 đạt, Lead chốt các experiment và tạo JSON `OFFICIAL_AUTHORIZED`. Các trường `approved_by`, `d4_status="QUALIFIED"`, `decision="OFFICIAL_AUTHORIZED"`, `experiments`, `engine_packages`, `config_sha256_without_approval`, `input_sha256` và `environment_sha256` phải khớp contract trong `runner.preflight`. Dùng `identity` của D3 cho config với `official_approval_sha256=null` và cho compatible environment của lượt đã xác minh. Lấy `input_sha256` từ plan D3. `evidence` phải gồm `real_e1_e2_if3_if4_if5`, `m0`, `resource_validation`, `kaggle_pilot`, mỗi mục có `path` tương đối tới JSON approval và `sha256` của file.
- Tính SHA-256 JSON, ghim vào `configs/gate_d3.json` tại `official_approval_sha256`, chạy lại `prepare` rồi đóng kit mới. Qua Add Input gắn approval và các file evidence đã ghim. Trong Master dùng `ENGINE="BOTH"`, đặt `OFFICIAL_APPROVAL` và chạy `DRY_RUN` cho experiment dự kiến. Chỉ chuyển `OFFICIAL` khi admission không còn blocker và đúng phạm vi được duyệt. [Phân công](docs/TEAM_EXECUTION_PLAN.md), [Measurement protocol](docs/MEASUREMENT_PROTOCOL.md)
