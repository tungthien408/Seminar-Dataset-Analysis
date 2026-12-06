# Gate A+ trên Google Colab CPU

Gate D1 dùng notebook riêng và source ZIP cùng SHA-256. [Gate D1 Quickstart](GATE_D1_QUICKSTART.md)

Mục tiêu là chạy fixture và `00_source_audit.ipynb`, kiểm SHA-256, rồi lưu checkpoint và log vào Drive. Thực hiện trên **Colab hosted runtime**, chọn **Runtime → Change runtime type → Python 3**, accelerator **None/CPU**. Bắt đầu với runtime mới. Nếu đang dùng phiên khác, giữ kết quả cần thiết trước khi tạo runtime mới. [Hướng dẫn runtime Colab](https://research.google.com/colaboratory/runtime-version-faq.html)

## Chuẩn bị source

**Cách mặc định, dùng workspace hiện tại.** Từ root repo trên máy local, tạo ZIP source bằng lệnh sau. Git cung cấp danh sách file đã theo dõi còn Python lấy nội dung hiện tại trên disk. Lệnh bao gồm quickstart mới và giữ ZIP ngoài repo. Mở notebook local `notebooks/00_source_audit.ipynb` qua **File → Upload notebook** trong Colab.

```bash
python - <<'PY'
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

paths = [
    ".gitignore", ".python-version", "AGENTS.md", "CODEX_FIRST_TASK.md",
    "RESEARCH_PLAN.md", "VISUALIZATION_GUIDELINES.md", "README.md",
    "HANDOFF_REPORT.md", "pyproject.toml", "uv.lock",
    "configs", "docs", "notebooks", "scripts", "src", "tests",
]
files = subprocess.check_output(["git", "ls-files", "-z", "--", *paths]).decode().split("\0")
archive = Path(tempfile.mkdtemp(prefix="seminar-colab-")) / "seminar-source.zip"
with ZipFile(archive, "x", compression=ZIP_DEFLATED) as zipped:
    for name in sorted({name for name in files if name} | {"COLAB_QUICKSTART.md"}):
        if not Path(name).is_file() or Path(name).is_symlink():
            raise ValueError(f"Expected a regular source file: {name}")
        zipped.write(name)
print(archive)
PY
```

**Cách GitHub, dùng sau khi có commit đã duyệt chứa Gate A+.** Từ Colab mở notebook 00 của đúng commit đó. Có thể mở notebook qua GitHub hoặc tải file notebook của commit rồi dùng **Upload notebook**. Trong cell 1 đặt `SOURCE_MODE = "github"` và điền SHA đầy đủ. Nếu repo không đọc được công khai từ runtime, dùng ZIP ở trên. Giữ thông tin xác thực ngoài code và log.

Paste **cell 1–3** vào đầu bản notebook đang mở, trên code gốc đầu tiên. Paste **cell 4–6** vào cuối notebook. Giữ nguyên các cell gốc. Chạy theo thứ tự 1, 2, 3, toàn bộ các cell gốc, rồi 4, 5, 6. Chạy từng cell để dừng tại lỗi và để Colab hiện hộp thoại upload hoặc cấp quyền.

## Cell 1 — Đưa source vào VM

```python
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

SOURCE_MODE = "zip"
GITHUB_URL = "https://github.com/tungthien408/Seminar-Dataset-Analysis.git"
GITHUB_COMMIT = ""

if not (3, 12) <= sys.version_info[:2] < (3, 15):
    raise RuntimeError(f"Chọn runtime Python 3.12–3.14. Đang dùng {sys.version.split()[0]}")

repo = Path("/content/Seminar-Dataset-Analysis")
if repo.exists():
    raise FileExistsError(f"{repo} đã tồn tại. Dùng runtime mới cho lượt xác minh sạch.")

if SOURCE_MODE == "zip":
    from google.colab import files

    uploaded = files.upload()
    archive = uploaded.get("seminar-source.zip")
    if archive is None or len(uploaded) != 1:
        raise ValueError("Chọn đúng một file seminar-source.zip do lệnh local tạo.")
    source_identity = f"ZIP SHA-256 {hashlib.sha256(archive).hexdigest()}"
    with tempfile.TemporaryDirectory(dir="/content") as staging:
        zip_path = Path(staging) / "seminar-source.zip"
        zip_path.write_bytes(archive)
        repo.mkdir()
        with ZipFile(zip_path) as zipped:
            zipped.extractall(repo)
    del uploaded, archive
elif SOURCE_MODE == "github":
    if not re.fullmatch(r"[0-9a-f]{40}", GITHUB_COMMIT):
        raise ValueError("Điền SHA đầy đủ của commit Gate A+ đã được duyệt.")
    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    subprocess.run(["git", "clone", "--no-checkout", GITHUB_URL, str(repo)],
                   check=True, env=git_env)
    subprocess.run(["git", "-C", str(repo), "checkout", "--detach", GITHUB_COMMIT],
                   check=True, env=git_env)
    if subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True).strip():
        raise RuntimeError("Checkout GitHub chưa sạch.")
    source_identity = f"Git commit {GITHUB_COMMIT}"
else:
    raise ValueError("SOURCE_MODE phải là zip hoặc github.")

for relative in ("uv.lock", "scripts/bootstrap_colab.sh", "notebooks/00_source_audit.ipynb", "COLAB_QUICKSTART.md"):
    if not (repo / relative).is_file():
        raise FileNotFoundError(f"Source thiếu {relative}. Dùng bản Gate A+.")
print(repo, source_identity)
```

## Cell 2 — Cấu hình roots và đo tài nguyên trước khi cài

```python
import shutil

work = Path("/content/seminar_eda")
work.mkdir(exist_ok=True)
os.environ.update(
    SEMINAR_PROJECT_ROOT=str(repo),
    WORK_ROOT=str(work),
    DATA_ROOT=str(work / "data"),
    OUTPUT_ROOT=str(work / "results"),
)
attempt = Path(tempfile.mkdtemp(prefix="colab-verification-", dir=work))
bootstrap_log = attempt / "bootstrap.log"
cpu_count = os.process_cpu_count() if hasattr(os, "process_cpu_count") else os.cpu_count()
ram = subprocess.check_output(["free", "-h"], text=True)
preflight = (
    f"{source_identity}\n"
    f"Kernel Python: {sys.executable} ({sys.version.split()[0]})\n"
    f"CPU logical: {cpu_count}\n"
    f"Disk trống dưới WORK_ROOT (byte): {shutil.disk_usage(work).free}\n"
    f"{ram}"
)
bootstrap_log.write_text(preflight, encoding="utf-8")
print(preflight)
```

`WORK_ROOT` giữ venv và file tạm. `OUTPUT_ROOT` giữ checkpoint trên disk VM. `DATA_ROOT` là vị trí dành cho dữ liệu và có thể chưa tồn tại trong audit này. Drive được dùng ở bước sau khi đã có checkpoint kiểm chứng.

## Cell 3 — Cài công cụ và kiểm thử bằng venv riêng

```python
uv_dir = attempt / "uv-tool"
commands = [
    [sys.executable, "-m", "pip", "install", "--no-deps", "--target", str(uv_dir), "uv==0.9.18"],
    ["bash", str(repo / "scripts/bootstrap_colab.sh")],
]
bootstrap_env = {
    **os.environ,
    "PYTHON_BIN": sys.executable,
    "UV_BIN": str(uv_dir / "bin" / "uv"),
}
with bootstrap_log.open("a", encoding="utf-8") as log:
    for command in commands:
        result = subprocess.run(command, cwd=repo, env=bootstrap_env,
                                stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            break
print(bootstrap_log.read_text(encoding="utf-8"))
result.check_returncode()
```

`uv` được cài vào thư mục công cụ dưới `WORK_ROOT`. Bootstrap nhận chính `sys.executable` của kernel, tạo venv từ interpreter đó, xuất requirements từ `uv.lock` bằng `--locked --no-dev` rồi đồng bộ với `--require-hashes`. Gate A+ hiện có nhóm runtime rỗng nên thông báo requirements không có dependency là bình thường. Kết quả thành công có `Audit import OK`, `Ran 12 tests` và `OK`. Dòng `Test Python` trỏ vào `audit-venv.../bin/python`. Notebook 00 dùng interpreter trong dòng `Kernel Python` và sử dụng IPython do Colab cung cấp.

## Chạy các cell gốc của notebook 00

Chạy toàn bộ code gốc từ trên xuống, bắt đầu với cell import `os`, `sys` và `Path`. Cell audit in thư mục run, cell cuối hiển thị bảng bằng chứng và interpreter thật sự dùng. Các cell gốc tạo biến `run_path`. Thực thi 00 trong cùng runtime mới vừa chuẩn bị để giữ cấu hình cả phiên.

## Cell 4 — Kiểm checkpoint và checksum ở VM

```python
import json

audit_script = repo / "scripts/audit_sources.py"
subprocess.run([sys.executable, str(audit_script), "--verify", str(run_path)], check=True)
manifest = json.loads((run_path / "manifest.json").read_text(encoding="utf-8"))
environment = json.loads((run_path / "environment.json").read_text(encoding="utf-8"))
for relative, expected in manifest["project_input_sha256"].items():
    actual = hashlib.sha256((repo / relative).read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"Checksum đầu vào khác manifest: {relative}")
if environment["python_executable"] != sys.executable:
    raise RuntimeError("Interpreter trong audit khác kernel hiện tại.")
if manifest["dataset_analysis_status"] != "not_run":
    raise RuntimeError("Checkpoint ngoài phạm vi Gate A+.")
print("Đã khớp checksum đầu vào và interpreter:", environment["python_executable"])
print("Run ID:", manifest["run_id"])
```

`--verify` xác thực SHA-256 của `environment.json`, `source_audit.json` và `run.log` bằng manifest. Cell 4 kiểm thêm SHA-256 đầu vào của registry, config pilot và lock trong source đã nạp.

## Cell 5 — Cho phép Colab kết nối Drive

```python
from google.colab import drive

drive.mount("/content/drive")
my_drive = Path("/content/drive/MyDrive")
if not my_drive.is_dir():
    raise FileNotFoundError("Drive chưa được mount hoặc MyDrive chưa hiện.")
drive_output = my_drive / "Seminar-Dataset-Analysis" / "gate-a-plus"
```

Đọc và chấp thuận hộp thoại nếu bạn muốn cấp quyền. `drive_output` là thư mục đích đề xuất trong My Drive của bạn. Sửa biến này trước khi chạy cell 6 nếu nhóm dùng thư mục khác đã được cấp quyền. [Hướng dẫn Drive trên Colab](https://research.google.com/colaboratory/faq.html)

## Cell 6 — Lưu checkpoint và log, rồi kiểm lại trên Drive

```python
published = drive_output / "source_audit" / run_path.name
subprocess.run(
    [sys.executable, str(audit_script), "--publish", str(run_path), str(drive_output)],
    check=True,
)
bootstrap_data = bootstrap_log.read_bytes()
digest = hashlib.sha256(bootstrap_data).hexdigest()
with (published / "bootstrap.log").open("xb") as output:
    output.write(bootstrap_data)
if hashlib.sha256((published / "bootstrap.log").read_bytes()).hexdigest() != digest:
    raise ValueError("Bootstrap log trên Drive sai checksum.")
with (published / "bootstrap.log.sha256").open("x", encoding="ascii") as output:
    output.write(f"{digest}  bootstrap.log\n")
subprocess.run([sys.executable, str(audit_script), "--verify", str(published)], check=True)
print("Đã kiểm chứng checkpoint và bootstrap log tại", published)
```

`bootstrap.log` và `bootstrap.log.sha256` là hai file đi kèm checkpoint. Manifest kiểm ba file của audit, còn cell 6 kiểm log bootstrap riêng. Nếu gặp lỗi xuất bản, giữ run local và phần sao chép để chẩn đoán. Dùng đích mới hoặc chạy audit lại để có run ID mới.

**Gửi lại để review:** run ID, `manifest.json`, `environment.json`, `run.log`, `bootstrap.log` và `bootstrap.log.sha256`. Kèm thông báo cuối cell 6. Nếu lỗi, gửi traceback và `failure.json` nếu có, cùng log bootstrap nếu cell 3 đã chạy. Xem lại đường dẫn riêng trong log trước khi chia sẻ. Sau bước này dừng ở Gate A+ và chờ review trước khi xử lý dataset.
