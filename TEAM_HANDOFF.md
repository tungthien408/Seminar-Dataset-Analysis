# Bàn giao thực nghiệm Seminar

D2, D3 và E2 candidate đã có artifact. Bản bàn giao hỗ trợ chuẩn bị E1, pilot và official qua cùng Master Notebook. E1, pin đã duyệt và kết quả kiểm thử đủ tám case E2 trên Kaggle là các điều kiện tiếp theo. Lead vẫn duyệt admission chính thức sau D4.

## Cập nhật trên Kaggle

1. Upload `gate_d3_benchmark_kit.zip` và `gate_d3_benchmark_kit.zip.sha256` vào phiên bản mới của Dataset kit private. Giữ D2 workload run `20261207T003117Z-4d3eb9eb6724` và Dataset E2 hiện có. Mở [Master Notebook](notebooks/Seminar_Benchmark_Master.ipynb) bản mới và dùng **Add Input** để gắn các Dataset cần thiết.
2. Lead chạy một lần cell riêng `KAGGLE_E2_TEST_CELL.py` trong Notebook CPU tạm. Điền ba đường dẫn thực tế của kit ZIP, D2 ZIP và thư mục E2 có `engine_manifest.json`, cùng handle Kaggle. Tải evidence ZIP và SHA-256 từ Output. Để review E2, gửi lại evidence có **8/8 workload** với đủ 100 cập nhật, IF-4/IF-5 đều PASS và **30/30 negative controls** bị từ chối. `--help` xác nhận runtime khởi động. Evidence tám case còn xác nhận luồng tích hợp.
3. Trong Master, chỉnh **Configuration** rồi chọn **Save Version → Save & Run All**. Mở **Notebook Output** để xem preflight JSON, hoặc tải ZIP và sidecar của lượt chạy hay bảng phân tích. [Hướng dẫn Kaggle](docs/KAGGLE_QUICKSTART.md)

`ENGINE="BOTH"` dùng cho pilot D4 theo cặp, thực nghiệm official và phân tích cặp. `ENGINE="E1"` hoặc `"E2"` dùng với `PILOT_D4` để dry-run hoặc pilot chẩn đoán một engine đã có pin duyệt. ZIP chẩn đoán có `_single_E1_` hoặc `_single_E2_` và resume trong đúng scope. Parity và speedup được tính từ evidence cặp hợp lệ. Cell E2 tạm dùng candidate pin riêng và chạy 8 case có giới hạn, độc lập với registry.

## Thành viên phụ trách E1

1. Tạo `E1_package/` gồm `engine_manifest.json`, native executable, launcher Python, verifier Python, IF-4 checker, IF-5 ledger và toàn bộ helper runtime đã ghim. Manifest schema 1 dùng `engine="E1"`, `scope="engine-owner"`, source commit/tree, build identity, đường dẫn tương đối và SHA-256 của từng file. D3 yêu cầu `measurement_mode="if4-v2-digest"` và `timing_contract="IF4-cumulative-step"`. `effective_limits` phải khớp E2 cho lượt cặp. [Output contract](docs/COMMON_OUTPUT_CONTRACT.md)
2. Launcher nhận `python -B launcher.py request.json`, giữ IDs, k, graph, original Q và stream order, xuất `<run_id>.run.jsonl`. Verifier xuất `if5_run.jsonl` và `observation.json` khi đã đối chiếu native evidence, input identity và đủ các bước. Kiểm tuple set theo M0 trên fixture nhỏ, thử negative controls với identity và report bị cắt, rồi thử exact NetFlow XS/S. Giữ bằng chứng giải mã ordered coordinates, namespace NewSP và tập ENTERED/EXITED toàn cục. [Input contract](docs/COMMON_INPUT_CONTRACT.md), [Output contract](docs/COMMON_OUTPUT_CONTRACT.md)
3. Chạy `sha256sum E1_package/engine_manifest.json`, trao pin bằng kênh review riêng cùng package và evidence. Đối chiếu manifest và file hashes bằng loader D3 bên dưới. Owner và Lead xem xét định danh source/binary, IF-4/IF-5, M0, timing và runtime đích trước khi ghi pin chấp nhận.
4. Sau phê duyệt, điền SHA-256 vào `engines.E1.package_manifest_sha256` trong `configs/engine_registry.json`. E2 có quy trình tương tự sau review, dùng candidate manifest `38015de6fa013cc29f1c757df2197f9598b2a457dc13092b4da056ac6cee42d2`. Regenerate plan và đóng kit phiên bản mới bằng lệnh bên dưới. Gửi ZIP và sidecar để các thành viên dùng cùng phiên bản.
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
