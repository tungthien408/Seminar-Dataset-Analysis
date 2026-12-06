# Gate D1 · NetFlow NewSP trên Colab CPU

Project Lead đã chọn NetFlow NewSP làm dataset chính. Gate D1 đo mức phát sinh sự kiện nghiệm của Q gốc trên G₀ đầy đủ và 10.000 cập nhật chèn. Tiếp tục tìm LiveJournal đã xử lý cho dataset thứ hai. SNB tạm dừng ở phạm vi Gate C.

## Chạy notebook

1. Mở [Gate_D1_Master.ipynb](notebooks/Gate_D1_Master.ipynb) trong Google Colab và chọn runtime **CPU**, Python 3.12–3.14.
2. Điền một nguồn EDA. Dùng `SOURCE_ZIP` và `SOURCE_ZIP_SHA256` cho bản local chưa commit, hoặc `SOURCE_COMMIT` là SHA đầy đủ của commit GitHub chứa Gate D1.
3. Trỏ `DATA_ROOT` vào thư mục raw trên Drive có `netflow_newsp/netflow.zip` từ Gate B1. Chọn `OUTPUT_ROOT` trong Drive đã được cấp quyền. Để `WORK_ROOT` trên đĩa local của runtime.
4. Giữ `INSPECT_ONLY=False`, chọn **Run all**, rồi cấp quyền khi Colab hỏi. Notebook dùng `uv venv` như Gate C, cài theo lock, chạy fixture và xác minh source. Build native cần CMake, C++, OpenSSL development headers và quyền đọc source GitHub công khai. Nếu một engine thiếu điều kiện build, runner vẫn xuất hồ sơ các phần độc lập.
5. Tìm `gate_d1_evidence.zip`, `gate_d1_evidence.zip.sha256` và `manifest.json` trong `OUTPUT_ROOT/<run_id>/`. Giải ZIP rồi mở `MATCH_AVAILABILITY_REPORT.html` cạnh thư mục `figures/`. Bàn giao ZIP, SHA-256 và log nếu cần review blocker.

Notebook mặc định chạy 30 Q exact và chỉ chạy approximate cho Q có `λ(Q) > 1`. Mỗi case dùng nguyên bản G₀, Q và S. Thời hạn mặc định là 180 giây cho toàn bộ tiến trình. Giới hạn không gian địa chỉ mặc định 4 GiB được hạ xuống khi RAM khả dụng thấp, có ghi vào manifest. Chạy tuần tự, giới hạn mỗi file case 64 MiB. Ghi cả lỗi build, lỗi bộ nhớ/file, timeout và trường hợp hoàn tất mà không có sự kiện. Tăng giới hạn là một thay đổi cấu hình có ghi lại và tạo run mới.

`DELETION_QUERIES_PER_LABEL=0` bỏ qua D1.4. Để chạy bổ sung, đặt `1` cho một Q mỗi nhãn từ danh sách đã khóa, ưu tiên Q đủ điều kiện k=1 rồi theo thứ tự chọn. Case dùng đủ 10.000 bản ghi `Ndeletion50.graph` từ cùng G₀. RapidFlow trả aggregate chung cho luồng hỗn hợp. E2 xuất ENTERED và EXITED riêng.

## Resume và kiểm tra đầu ra

Điền `RESUME_RUN_ID` của lượt trước, giữ cùng source ZIP hoặc commit, config và raw. Runner tạo run ID mới. Một case hoàn tất được dùng lại nếu khóa Q, archive, member, config, source, binary, compiler, giới hạn bộ nhớ thực tế và các checksum còn khớp. Case timeout, lỗi và khóa thiếu được thử lại trong run mới. Checkpoint đã xuất hiện trước khi notebook ngắt có thể dùng lại dù ZIP cũ chưa đóng xong.

| File | Nội dung |
| --- | --- |
| `query_lock.json`, `query_selection.csv` | Danh sách và checksum Q khóa trước build. `k_max = λ−1`, min-cut tính trên Q vô hướng đơn |
| `update_label_coverage.csv` | Một dòng theo Q, luồng và `scope` toàn stream hoặc khoảng bản ghi. Chỉ số 1-based, hai đầu đều tính |
| `exact_match_availability.csv`, `approximate_match_availability.csv` | Hàng theo Q, k, stream. Trường số trống khi thiếu bằng chứng. `changed_updates` dùng bộ đếm được engine công bố hoặc các bước E2 commit hợp lệ |
| `paired_k0_k1.csv`, `availability_breakdown.csv` | Cặp so sánh trên tập Q hợp lệ chung với số ENTERED trên luồng chèn, và mẫu số, trạng thái, phân bố theo nhóm |
| `cases/`, `checkpoints/`, `logs/` | Lệnh, status, log native, JSON E2 và số sự kiện từng update nếu giao đầy đủ |
| `figures/`, `manifest.json`, `environment.json` | Hình SVG/PNG và CSV nguồn, cấu hình, provenance, file hash và thông tin môi trường |

Tỷ lệ Q có sự kiện dùng số Q hoàn tất làm mẫu số. Zero-match nghĩa là không có sự kiện trong stream sau khi hoàn tất. Đối chiếu E1 hoặc oracle toàn NetFlow đang BLOCKED. Binary E2 là build nghiên cứu từ source RF69 ghim commit, có hash riêng. Xem [hợp đồng](docs/ALGORITHM_CONTRACT.md#gate-d1--rapidflow-nguyên-bản-và-e2-rf69).

## Kiểm tra local

Dùng Python và các dependency trong `uv.lock`, chạy tại gốc repo.

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
python scripts/check_notebooks.py --gate-d1
ruff check src/seminar_eda/gate_d1 scripts/run_gate_d1.py scripts/check_notebooks.py tests/test_gate_d1.py
PYTHONPATH=src python scripts/run_gate_d1.py --inspect-only \
  --data-root data/raw --work-root /tmp/seminar-gate-d1 --output-root results/gate-d1
```

Fixture native tùy chọn cần ba đường dẫn tuyệt đối. `GATE_D1_RF_BINARY` trỏ tới `RapidFlow.out` tại commit upstream đã ghim. `GATE_D1_E2_BINARY` trỏ tới `rapidflow_apx_native` build từ RF69. `GATE_D1_DSTAR_ORACLE` trỏ tới `scripts/dstar_oracle.py` của RF69. Đặt ba biến rồi chạy lại unit test để bật đối chiếu native trên fixture. CLI có thể nhận `--rf-source` và `--apx-source` cho các checkout sạch đã ghim trong môi trường thực thi được phép chạy matching.

## Đóng gói source local

Chạy tại gốc repo. Upload ZIP và điền SHA-256 vào notebook.

```bash
python - <<'PY'
from hashlib import file_digest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

repo = Path.cwd()
out = repo / "results/gate-d1-source.zip"
out.parent.mkdir(exist_ok=True)
files = [*repo.glob("*.md"), repo / ".python-version", repo / "pyproject.toml", repo / "uv.lock"]
for directory in ("configs", "docs", "scripts", "src", "tests", "notebooks"):
    files.extend(p for p in (repo / directory).rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
with ZipFile(out, "x", ZIP_DEFLATED) as archive:
    for path in sorted(files):
        archive.write(path, path.relative_to(repo))
with out.open("rb") as stream:
    print(out, file_digest(stream, "sha256").hexdigest())
PY
```
