# Gate C · Một lần Run all trên Colab

1. Mở [Gate_C_Master.ipynb](notebooks/Gate_C_Master.ipynb) bằng Google Colab. Có thể dùng **File → Upload notebook** nếu source hiện ở máy local.
2. Chọn **Runtime → Change runtime type → CPU**. Python runtime phải thuộc dải 3.12–3.14 để cài đúng lock.
3. Điền **SOURCE_COMMIT** là SHA đủ 40 ký tự của commit GitHub có Gate C. Khi dùng source chưa commit, đưa source ZIP lên Drive rồi điền **SOURCE_ZIP** và **SOURCE_ZIP_SHA256**. Để trống lựa chọn source còn lại. Giữ hoặc chỉnh `DATA_ROOT` và `OUTPUT_ROOT` theo thư mục Drive. `DATA_ROOT` trỏ trực tiếp vào thư mục **raw** có ba thư mục con từ Gate B1.
4. Chọn **Runtime → Run all**.
5. Cấp quyền Drive khi Colab hỏi. Notebook cài dependencies từ lock, kiểm fixture, xác minh raw rồi tự chạy C1–C6. RapidFlow smoke cần CMake và C++ có sẵn và kết nối tải source upstream ghim commit. Khi thiếu, hồ sơ vẫn được tạo với blocker.
6. Tìm `gate_c_evidence.zip` và `gate_c_evidence.zip.sha256` trong `OUTPUT_ROOT/<run_id>/`. Đọc `DATASET_SUITABILITY_REPORT.html` offline sau khi giải ZIP. Biểu đồ nằm trong thư mục `figures/` cạnh báo cáo.
7. Gửi ZIP và checksum cho reviewer. `PARTIAL` xác định phạm vi còn mở. Reviewer xem `manifest.json`, bảng trạng thái và hai báo cáo.

## Resume

Điền `RESUME_RUN_ID` của lượt trước và chọn **Run all**. Giữ nguyên source pin, config và raw. Notebook tạo run ID mới, kiểm lại raw, tái sử dụng C1–C4 còn hợp lệ và chạy các stage cần thiết. Files của run trước giữ nguyên. `checkpoints/*.json` ghi `reused_from_run` nếu có. Có thể dùng run chưa kịp đóng ZIP nếu checkpoint đã lưu và khớp checksum.

## Đóng gói bản local nếu GitHub chưa có Gate C

Chạy từ repo. Lệnh lấy source và docs ở cấp repo cùng các notebook source, chỉ để các file cần cho Colab. Upload ZIP thu được vào Drive và copy checksum vào vùng configuration.

```bash
python - <<'PY'
from hashlib import file_digest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

repo = Path.cwd()
out = repo / "results/gate-c-source.zip"
out.parent.mkdir(exist_ok=True)
files = [*repo.glob("*.md"), repo / "pyproject.toml", repo / "uv.lock"]
for directory in ("configs", "docs", "scripts", "src", "tests"):
    files.extend(p for p in (repo / directory).rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
files.extend(p for p in (repo / "notebooks").glob("*.ipynb")
             if p.name[0].isdigit() or p.name == "Gate_C_Master.ipynb")
with ZipFile(out, "x", ZIP_DEFLATED) as archive:
    for path in sorted(files):
        archive.write(path, path.relative_to(repo))
with out.open("rb") as stream:
    print(out, file_digest(stream, "sha256").hexdigest())
PY
```

## Chạy CLI local

```bash
PYTHONPATH=src python scripts/run_gate_c.py \
  --data-root data/raw --work-root /tmp/seminar-gate-c --output-root results/gate-c
```

Môi trường local phải cài từ lock. Có thể dùng `--rf-source` trỏ tới checkout upstream RapidFlow sạch tại commit ghi trong contract. `--config` nhận bản JSON khác. `graph_prefix_lines` là giới hạn QC SNAP và G0 NetFlow, không giới hạn C2/C3 SNB, C3 NetFlow hay C4. Giữ giá trị `null` cho run Colab mặc định. `--resume` nhận đường dẫn run cũ. Nhánh GitHub tại thời điểm bàn giao chưa chứa thay đổi Gate C; source ZIP là đường chạy trước khi Project Lead quyết định commit/push.
