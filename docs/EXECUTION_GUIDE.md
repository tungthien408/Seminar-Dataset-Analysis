# Chạy Gate A trên máy local và Google Colab CPU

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

## Chuẩn bị Colab

1. Chọn runtime Python và accelerator **None/CPU**. Kiểm tra `sys.version` trong kernel. Python 3.13 là mặc định của dự án, các runtime Python 3.12–3.14 được bootstrap chấp nhận. Các phiên bản khác cần xác minh trước khi dùng. Runtime thực tế được ghi trong `environment.json`. [Runtime versions](https://research.google.com/colaboratory/runtime-version-faq.html).
2. Đưa mã vào VM. Với nội dung Gate A đang ở workspace, tạo một ZIP chỉ chứa README, tài liệu dự án, `.python-version`, `pyproject.toml`, `uv.lock`, `configs/`, `src/`, `scripts/`, `tests/` và `notebooks/`, rồi tải ZIP lên Colab và giải nén dưới `/content`. Với bản đã có commit theo quy trình của nhóm, dùng `git clone <URL-đã-xác-nhận> <thư-mục>` rồi `git -C <thư-mục> checkout --detach <SHA-đã-xác-nhận>`. Chọn commit chứa `00_source_audit.ipynb` và lock. Nếu checkout yêu cầu quyền, dùng phương thức kết nối riêng đã được cấp, giữ thông tin xác thực ngoài notebook/log.
3. Mở `notebooks/00_source_audit.ipynb` qua **File → Upload notebook** hoặc mở bản đã được duyệt từ GitHub. Trong notebook đang dùng, cấu hình vị trí source trước khi chạy từ đầu. Thay đường dẫn `/content/Seminar-Dataset-Analysis` bằng vị trí thực tế của snapshot hoặc checkout.

```python
import os
import subprocess
import sys
from pathlib import Path

repo = Path("/content/Seminar-Dataset-Analysis")
assert (repo / "uv.lock").is_file()
os.environ["SEMINAR_PROJECT_ROOT"] = str(repo)
os.environ["WORK_ROOT"] = "/content/seminar_eda"
os.environ["DATA_ROOT"] = "/content/seminar_eda/data"
os.environ["OUTPUT_ROOT"] = "/content/seminar_eda/results"

subprocess.run([sys.executable, "-m", "pip", "install", "uv==0.9.18"], check=True)
subprocess.run(
    ["bash", str(repo / "scripts/bootstrap_colab.sh")],
    env={**os.environ, "PYTHON_BIN": sys.executable},
    check=True,
)
```

Sau khi cấu hình, chạy notebook từ đầu. Nếu muốn lưu cách chạy tương tác cho lần sau, giữ cell cấu hình trong bản làm việc riêng trên Colab. Bootstrap xuất `requirements-audit.txt` từ `uv.lock` với `--locked --no-dev`, rồi đồng bộ môi trường ảo riêng bằng `--require-hashes`. Gate A dùng thư viện chuẩn trong kernel Colab. Notebook hiển thị qua IPython sẵn có. Console hiển thị phiên bản Python, kiểm tra import và fixture tests. Audit 00 ghi RAM, disk, CPU và Python cùng registry vào checkpoint.

## Lưu checkpoint bằng Drive do người dùng chọn

Chạy audit trên disk VM trước. Khi muốn lưu, tự Mount Drive trong tab **Files** hoặc chạy `google.colab.drive.mount('/content/drive')` ở cell riêng và làm theo luồng xác thực của Colab. Chỉ định thư mục được phép lưu metadata. Giữ `OUTPUT_ROOT` ở disk VM trong lúc chạy. [Google Colab FAQ](https://research.google.com/colaboratory/faq.html).

```python
drive_output = Path("/content/drive/MyDrive") / "thu-muc-do-ban-chon"
assert drive_output.is_dir()
subprocess.run(
    [sys.executable, str(repo / "scripts/audit_sources.py"),
     "--publish", str(run_path), str(drive_output)],
    check=True,
)
```

Thư mục đích `<drive_output>/source_audit/<run_id>/` phải mới. Copy payload xong mới kiểm SHA-256 và ghi manifest. Sau đó có thể kiểm lại bằng `python scripts/audit_sources.py --verify <run-dir>`. Nếu phiên bị ngắt giữa chừng, giữ log/tệp lỗi và chạy lại với run ID mới. Tính năng resume cho EDA thực cần xác minh commit, config và checksum qua các gate sau.

Khi báo kết quả Colab, gửi stdout bootstrap/test, `manifest.json`, `environment.json` và `run.log` của 00. Nếu lỗi, gửi thêm traceback và `failure.json` nếu được tạo. Xem xét đường dẫn riêng trước khi chia sẻ log. Gate A dừng ở metadata. Gate B cần phê duyệt trước khi tải dữ liệu, xác nhận kích thước nén + bung nén + trung gian và chạy trên CPU ở cấu hình nhỏ.
