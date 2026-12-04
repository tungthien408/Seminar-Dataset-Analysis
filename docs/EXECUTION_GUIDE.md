# Chạy Gate A và kiểm chứng Gate A+

## Kiểm tra trên máy local

Cần Git, Python 3.13 theo `.python-version` và uv (Gate A dùng 0.9.18). Từ root workspace:

```bash
uv sync --locked
uv lock --check
PYTHONPATH=src uv run --locked python -m unittest discover -s tests -v
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/check_notebooks.py --execute-audit
python scripts/audit_sources.py
```

Lệnh notebook thực thi riêng 00 trong kernel mới và giữ source notebook sạch. Nó cần loopback giữa tiến trình kiểm tra và Jupyter kernel. Nếu môi trường chặn loopback, chạy `uv run --locked python scripts/check_notebooks.py` để kiểm định schema/cú pháp, rồi chạy CLI audit riêng. Notebook 01–05 chỉ mang trạng thái `NOT RUN`.

## Kiểm chứng trên Colab CPU

Dùng [COLAB_QUICKSTART.md](../COLAB_QUICKSTART.md) để chuẩn bị source, cấu hình tài nguyên, cài từ lock, chạy tests, thực thi notebook 00 bằng kernel Colab và kiểm checksum. Bootstrap dùng venv riêng cho fixture tests. `environment.json` ghi interpreter thực thi audit để đối chiếu với `sys.executable` trong notebook.

`WORK_ROOT`, `DATA_ROOT` và `OUTPUT_ROOT` mặc định nằm dưới `/content/seminar_eda` khi dùng cấu hình Colab. Quickstart đặt ba biến tường minh để bootstrap và notebook dùng cùng cấu hình. Audit tạo kết quả trên disk VM. Sau khi người dùng cấp quyền Drive, `--publish` tạo `<drive_output>/source_audit/<run_id>/`, kiểm payload ở đích rồi mới ghi manifest. `--verify` kiểm lại checkpoint tại bất cứ vị trí nào. Nếu copy gián đoạn, giữ log và chọn đích mới hoặc chạy 00 lại với run ID mới. Kết quả Colab chưa được xác nhận ở bước smoke test local.

Gate A+ dừng ở audit metadata và fixture. Gate B chờ quyết định nguồn trước khi tải archive và chạy khảo sát cấu trúc nhỏ.
