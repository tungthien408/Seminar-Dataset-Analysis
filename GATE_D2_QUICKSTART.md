# Gate D2 · Chuẩn bị workload NetFlow

## Colab CPU và Google Drive

1. Mở [Gate_D2_Master.ipynb](notebooks/Gate_D2_Master.ipynb) trên Colab, chọn CPU và Python 3.12–3.14.
2. Dùng đúng một pin nguồn. Khi dùng bản local, upload source ZIP lên Drive, điền `SOURCE_ZIP` bằng đường dẫn đầy đủ và `SOURCE_ZIP_SHA256` bằng giá trị trong sidecar. Giữ `SOURCE_COMMIT` trống. Với source từ GitHub, điền SHA Git đủ 40 ký tự của commit chứa D2 và giữ hai trường ZIP trống.
3. Giữ `DATA_ROOT=/content/drive/MyDrive/Seminar-Dataset-Analysis/gate-b1/data/raw` nếu dưới đó đã có `netflow_newsp/netflow.zip`. SHA-256 yêu cầu là `19460c5a69723ba108c484de26da79a616edff915f76de3f6bca7f6a12f4e66a`. Giữ `OUTPUT_ROOT=/content/drive/MyDrive/Seminar-Dataset-Analysis/gate-d2` và scratch `WORK_ROOT=/content/seminar-gate-d2` hoặc chọn đường dẫn tương đương. Runner dùng archive sẵn có.
4. Điền `GATE_C_INVENTORY` nếu có file `datasets/netflow/C4.json` từ evidence Gate C có inventory thật. Để trống nếu chưa có file. D2 vẫn đọc lại cả corpus và báo trạng thái đối chiếu.
5. Dùng **Run all**, cấp quyền Drive khi Colab hỏi. Notebook tạo venv bằng uv và kiểm fixture trước khi mở dữ liệu. E2 dùng CMake, C++, OpenSSL development headers và nguồn GitHub công khai ghim commit. Khi build bị chặn, phần cấu trúc vẫn xuất kèm blocker.
6. Lấy `gate_d2_evidence.zip`, `gate_d2_workload.zip`, hai tệp `.sha256` và `manifest.json` từ `OUTPUT_ROOT/<run_id>/`. Mở `WORKLOAD_PREPARATION_REPORT.html` cạnh thư mục `figures/`. Khi review chỉ cần evidence ZIP và sidecar. Kiểm cả hai ZIP bằng `sha256sum -c` từ thư mục run. Manifest bên trong mỗi ZIP kê SHA-256 của từng member.

Để tạo source ZIP tại gốc repo:

```bash
PYTHONPATH=src python scripts/package_gate_d2_source.py --output results/gate-d2-source.zip
```

Seed mặc định 42, screening XS/S với bốn phương pháp. `EXTRA_SEEDS` chạy thêm screening. Cỡ XS, S, M, L, XL là 10k, 50k, 100k, 500k, 1M đỉnh. Chỉnh cỡ, số query chính và số query pilot trong `configs/gate_d2.json`.

## Ngân sách và resume

Mặc định mỗi data stage có 240 giây; pilot tối đa 24 case, mỗi case 15 giây và 100 cập nhật. Giới hạn không gian địa chỉ 3 GiB được hạ theo RAM khả dụng. Mỗi file native tối đa 16 MiB và runner giữ dự phòng đĩa 512 MiB ngoài ngân sách stage. Đưa đủ headroom cho cache compact, mẫu, checkpoint và ZIP, đồng thời giữ `WORK_ROOT` trên đĩa runtime. `SKIP_MATCHING=True` phục vụ kiểm cấu trúc độc lập.

Khi runtime ngắt, điền `RESUME_RUN_ID` rồi chạy lại với cùng pin, config và raw. Runner tạo run ID mới, xác minh hash trước khi dùng mỗi checkpoint và thử lại phần thất bại hoặc thiếu. Chỉ mục nguồn và thứ tự cuối được dựng lại trong scratch. Q, từng candidate, graph, stream và case matching thành công có thể dùng lại. Case E2 còn cần cùng binary hash và giới hạn RAM thực tế. Mỗi tiến trình matching dùng chung mã IF-3 của RF69. IF-4 yêu cầu không gian địa chỉ không giới hạn ở pin này. Pilot xuất tuple trong giới hạn đã đặt, kiểm đúng số bước và digest count. Cách đối chiếu tuple bằng oracle độc lập được kiểm trên fixture.

## Đọc workload

| Artifact | Cách dùng |
| --- | --- |
| `sampling_method_comparison.csv`, `sampling_quality.csv` | So sánh ứng viên, cost và sai lệch so với full. Chỉ mục full là tham chiếu member của ZIP nguồn |
| `graph_manifest.json` | Graph đầu ra và danh sách ID gốc. File NPY là mảng uint32 little-endian tăng dần |
| `stream_manifest.json`, `update_retention.csv` | Sáu stream độc lập, SHA-256, replay, tỷ lệ theo nhãn/thao tác và index 1-based |
| `query_manifest.json`, `query_selection.csv`, `query_strata_coverage.csv`, `query_budget_eligibility.csv` | Q gốc khóa theo SHA-256, phân tầng, đẳng cấu và miền k |
| `workload_manifest.csv`, `workload_validation.csv` | Tổ hợp graph, stream, Q, k và trạng thái. `common_prefix_updates` giữ chung số update của một stream qua năm cỡ. Danh tính update và tỷ lệ xóa có thể khác |
| `matching_pilot.csv` | Phân biệt hoàn tất có/không có sự kiện, timeout, trần tài nguyên, lỗi và blocker. Trường sự kiện để trống khi chưa xác nhận hoàn tất |
| `manifest.json`, `checkpoints/`, `logs/` | Tái lập, kiểm hash, cấu hình, phiên bản và trạng thái tổng hợp |

Giữ ID gốc trong workload chung. Nếu wrapper nhánh E1 yêu cầu ID dày, D3 cần mapping đảo được và quy tắc đưa tuple về tọa độ Q/ID nguồn. Cột nhãn thiếu chỉ mô tả độ phủ, chưa xác định tập nghiệm. Tích hợp E1 và parity trên workload NetFlow đang mở. Bản phân phối dẫn xuất cần quyền chia sẻ phù hợp trước khi chuyển ra ngoài nhóm.

## Lệnh local

Dùng Python và môi trường đã sync từ `uv.lock` tại gốc repo:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
python scripts/check_notebooks.py --gate-d2
ruff check src/seminar_eda/gate_d2 scripts/run_gate_d2.py scripts/package_gate_d2_source.py scripts/check_notebooks.py tests/test_gate_d2.py
PYTHONPATH=src python scripts/run_gate_d2.py \
  --data-root data/raw --work-root /tmp/seminar-gate-d2-work \
  --output-root results/gate-d2
```

Có thể thêm `--apx-source` và `--rf-source` trỏ vào hai checkout sạch tại pin trong `docs/ALGORITHM_CONTRACT.md`. CLI có `--gate-c-inventory`, `--preflight-log`, `--skip-matching` và `--resume`. Biến fixture native tùy chọn dùng lại `GATE_D1_RF_BINARY`, `GATE_D1_E2_BINARY` và `GATE_D1_DSTAR_ORACLE`.
