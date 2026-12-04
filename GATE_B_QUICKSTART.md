# Gate B2 trên Colab CPU

**Dự thảo Gate B2, chờ phê duyệt.** Để tải archive và đưa raw lên Drive trong phạm vi Gate B1, dùng [báo cáo thu thập](DATASET_ACQUISITION_REPORT.md).

Quy trình lấy archive SNB SF0.1 đã xác minh điều khoản, kiểm tra theo luồng, rồi xuất metadata và checkpoint riêng cho từng nguồn. LiveJournal và NetFlow giữ blocker nếu chưa có bản dữ liệu được cấp quyền. Bước này dừng trước chuẩn hóa, sampling và benchmark. Chọn **Python 3.13 · accelerator None/CPU** nếu runtime đó còn khả dụng. Luôn ghi phiên bản thực tế. [Runtime versions](https://research.google.com/colaboratory/runtime-version-faq.html)

## 1. Đưa source vào VM

Với workspace chưa commit Gate B, chạy lệnh này từ root repo trên máy local. ZIP chứa code, config, lock và notebook source 01–03. Notebook 00 đã chạy trên Colab được giữ ở Git làm bằng chứng và không nằm trong ZIP.

```bash
python - <<'PY'
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

paths = [
    "pyproject.toml", "uv.lock", ".python-version", "GATE_B_QUICKSTART.md",
    "configs", "src", "scripts", "tests",
    "notebooks/01_livejournal_eda.ipynb",
    "notebooks/02_snb_eda.ipynb",
    "notebooks/03_netflow_eda.ipynb",
]
args = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", *paths]
names = set(subprocess.check_output(args).decode().split("\0")) - {""}
zip_path = Path(tempfile.mkdtemp(prefix="seminar-gate-b-")) / "gate-b-source.zip"
with ZipFile(zip_path, "x", compression=ZIP_DEFLATED) as archive:
    for name in sorted(names):
        path = Path(name)
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Expected a regular source file: {name}")
        archive.write(path)
print(zip_path)
PY
```

Trong notebook điều khiển Colab mới, paste và chạy cell sau. Có thể bỏ nhánh ZIP nếu đã checkout đúng commit Gate B sạch vào `repo`. Khi dùng checkout, xác nhận SHA chứa đúng phiên bản code, lock và ba notebook trước khi chạy. Với repo private, dùng ZIP qua UI hoặc cách truy cập được cấp quyền ngoài notebook.

```python
import hashlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

repo = Path("/content/Seminar-Dataset-Analysis")
if not (repo / "GATE_B_QUICKSTART.md").is_file():
    from google.colab import files

    uploaded = files.upload()
    archive_bytes = uploaded["gate-b-source.zip"]
    if repo.exists():
        raise FileExistsError("Thư mục source đã tồn tại. Dùng runtime mới hoặc chọn thư mục mới.")
    with ZipFile(io.BytesIO(archive_bytes)) as archive:
        archive.extractall(repo)
    print("ZIP SHA-256:", hashlib.sha256(archive_bytes).hexdigest())
    del uploaded, archive_bytes
else:
    print("Source root:", repo)

if not (3, 12) <= sys.version_info[:2] < (3, 15):
    raise RuntimeError(f"Python của kernel nằm ngoài lock: {sys.version}")
work = Path("/content/seminar_eda/gate_b")
work.mkdir(parents=True, exist_ok=True)
os.environ.update(
    SEMINAR_PROJECT_ROOT=str(repo),
    WORK_ROOT=str(work),
    DATA_ROOT=str(work / "data"),
    OUTPUT_ROOT=str(work / "results"),
    MPLCONFIGDIR=str(work / "matplotlib"),
)
print("Kernel Python:", sys.executable, sys.version.split()[0])
print("CPU logical:", os.cpu_count())
print("Disk free bytes:", shutil.disk_usage(work).free)
subprocess.run(["free", "-h"], check=True)
```

## 2. Cài trong môi trường riêng và chạy unit tests

```python
uv_dir = work / "uv-tool"
uv_bin = uv_dir / "bin" / "uv"
if not uv_bin.is_file():
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-deps", "--target", str(uv_dir), "uv==0.9.18"],
        check=True,
    )
venv = work / "venv"
env = {
    **os.environ, "UV_PROJECT_ENVIRONMENT": str(venv), "UV_CACHE_DIR": str(work / "uv-cache"),
    "UV_PYTHON_DOWNLOADS": "never", "PYTHONPATH": str(repo / "src"),
}
subprocess.run([str(uv_bin), "sync", "--locked", "--python", sys.executable], cwd=repo, env=env, check=True)
gate_python = str(venv / "bin" / "python")
os.environ["SEMINAR_GATE_B_PYTHON"] = gate_python
subprocess.run([gate_python, "-m", "unittest", "discover", "-s", "tests", "-v"],
               cwd=repo, env=env, check=True)
subprocess.run([gate_python, "scripts/check_notebooks.py", "--gate-b"], cwd=repo, env=env, check=True)
```

Notebook trình bày bảng trong kernel hiện tại, CLI đọc dữ liệu và tạo hình bằng `gate_python`. `curl` của runtime xử lý HTTPS. Thư viện Python cần để đọc Zstandard, tạo hình và dùng bộ kiểm thử được giải quyết từ `uv.lock`.

## 3. Chạy một bản nhỏ cho từng nguồn

Lựa chọn mặc định tải hai archive SNB SF0.1, khoảng 25 MB. Nếu raw đã được lấy, pipeline kiểm lại hash trên disk và dùng lại. Các nguồn LiveJournal và NetFlow ưu tiên nhận báo cáo `blocked` cho artifact đang thiếu. SNAP/NewSP chỉ đọc tệp được cung cấp kèm tham chiếu quyền sử dụng. Tự đưa bản được phép dùng vào disk VM với tên và thư mục bên dưới, rồi điền một mã tham chiếu không bí mật cho mỗi bản. Bỏ trống khi chưa được cấp quyền.

| Source ID | Thư mục dưới `DATA_ROOT/raw` | Tệp |
| --- | --- | --- |
| `snb_interactive_v1` | `snb_interactive_v1` | `social_network-sf0.1-CsvBasic-StringDateFormatter.tar.zst`, `social_network-sf0.1-numpart-1.tar.zst` |
| `livejournal_snap_directed` | `livejournal_snap_directed` | `soc-LiveJournal1.txt.gz` |
| `livejournal_snap_undirected` | `livejournal_snap_undirected` | `com-lj.ungraph.txt.gz` |
| `netflow_newsp` | `netflow_newsp` | `netflow.zip` |

```python
validator = repo / "scripts" / "validate_datasets.py"
rights = {}  # Ví dụ: {"netflow_newsp": "Mã biên bản cấp quyền"}
source_ids = (
    "livejournal_rapidflow", "livejournal_snap_directed", "livejournal_snap_undirected",
    "snb_interactive_v1", "netflow_rapidflow", "netflow_newsp",
)
runs = []
for source_id in source_ids:
    options = ["--acquire"] if source_id == "snb_interactive_v1" else []
    if source_id in rights:
        options.extend(["--rights-reference", rights[source_id]])
    result = subprocess.run([gate_python, str(validator), "--source", source_id, *options],
                            text=True, capture_output=True)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.stdout.strip():
        run = Path(result.stdout.strip())
        subprocess.run([gate_python, str(validator), "--verify", str(run)], check=True)
        runs.append(run)
        print(run)
    elif result.returncode:
        print(f"{source_id}: lỗi trước khi tạo checkpoint")
```

Để chạy notebook source 01–03 trong kernel sạch, dùng cell tùy chọn sau. Nó đọc raw đã tải và tạo run ID mới. Notebook mặc định chỉ đọc file local. Khi chạy tương tác, có thể mở riêng notebook 01–03 sau khi cấu hình môi trường trong runtime tương ứng, điền `rights_references` nếu có. Bản source giữ không có output.

```python
notebook_env = {**env, **os.environ, "SEMINAR_GATE_B_PYTHON": gate_python}
subprocess.run([gate_python, "scripts/check_notebooks.py", "--execute-gate-b"],
               cwd=repo, env=notebook_env, check=True)
```

SNB mặc định kiểm tối đa 2.000 dòng dữ liệu mỗi thành viên. SNAP khi có quyền kiểm tối đa 50.000 dòng tiêu đề và cạnh theo thứ tự nguồn. NewSP mặc định kiểm 10.000 dòng mỗi G0/S, một danh sách nhỏ query và quét G0 theo luồng cho các khóa replay cần thiết. Trong Gate B, SHA-256 luôn kiểm toàn archive. Prefix QC giữ phạm vi hẹp. `summary.csv` cho biết phạm vi chính xác và các trường được nguồn công bố riêng.

## 4. Lưu checkpoint đã kiểm trên Drive

Khi muốn lưu, tự cấp quyền mount. Chọn thư mục Drive được phép lưu metadata. Lệnh dưới sao chép checkpoint từ cell 3, kể cả bản ghi blocker hoặc thất bại. Nó xác minh lại checksums sau khi sao chép và không ghi đè run hiện có.

```python
import json

from google.colab import drive

drive.mount("/content/drive")
destination = Path("/content/drive/MyDrive/Seminar-Dataset-Analysis/gate-b")
for run in runs:
    manifest = json.loads((run / "manifest.json").read_bytes())
    subprocess.run([gate_python, str(validator), "--publish", str(run), str(destination)], check=True)
    published = destination / manifest["source_id"] / run.name
    subprocess.run([gate_python, str(validator), "--verify", str(published)], check=True)
```

Khi VM ngắt, giữ metadata đã publish và tạo run ID mới. Nếu có bản raw đã được phép lưu trên Drive, sao chép thủ công đúng tệp và receipt vào thư mục `DATA_ROOT/raw/<source_id>/` trên VM mới. CLI kiểm hash mong đợi hoặc receipt trước khi đọc. Nếu chưa lưu raw SNB, dùng lại `--acquire`. Không tiếp tục từ dở dang của một parser hoặc thay thế kết quả cũ. [Google Colab và Drive](https://research.google.com/colaboratory/faq.html)

Khi bàn giao Gate B, gửi `manifest.json`, `run.log`, `environment.json`, `validation.json` và `summary.csv` cho từng nguồn. Gửi thêm metadata hình và hình nếu sinh được. Giữ raw và thông tin quyền riêng ngoài báo cáo chia sẻ.
