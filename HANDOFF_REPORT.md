# Bàn giao — Seminar-Dataset-Analysis

## Gate C · Triển khai sẵn sàng để chạy trên Colab CPU

**06/12/2026.** Đã triển khai C1–C6, xác minh fixture và chạy smoke local với raw thật. Nghiệm thu cần run Colab và ZIP do reviewer kiểm tra. Cấu hình mặc định chạy C2 toàn scope đang hỗ trợ; lượt smoke tổng hợp dùng prefix SNAP và NetFlow, lượt kiểm pilot riêng đọc G₀ NetFlow đầy đủ.

### Bằng chứng Gate B2 và kiểm tra nguồn

- Project Lead nghiệm thu Gate B2 từ commit `c97a23d52a1c7cb8c1d65a23bbcf15d5e1979df4`: bốn archive xác minh, 24 test pass, ba checkpoint Drive. IDs có trong notebook B2 tại workspace và trong brief. Lượt này không mở lại checkpoint Drive.
- SNAP `20261204T134042Z-71a0167e1a06`. SNB `20261204T134303Z-c4aa4eabcfac`. NetFlow `20261204T134457Z-74034f55308b`.
- Tái tính toàn bộ SHA-256 của cả bốn archive local. Đọc thêm NewSP paper tác giả, RapidFlow, SymBi, In-Depth Study và Datagen v1.0.0. LiveJournal HKUST vẫn không mở được. Chưa xác minh byte, license, checksum của bản xử lý. CSM Experiments có catalog đường dẫn G₀/S/Q nhưng public Zenodo record chưa mở được. [Hồ sơ nguồn](docs/gate_c_literature/literature_review.md), [truy tìm LiveJournal](docs/gate_c_literature/livejournal_artifact_search.md).
- Kiểm cách nạp dữ liệu và đầu ra E2 ở checkout local sạch `a2c8bba5592f23a145b4f18ad35097825db0ea5e`, và RF upstream `2ea4f4c35bcee95940a5e6c17a74a2a111afc2c1`. Giữ nguyên repository thuật toán. [Hợp đồng](docs/ALGORITHM_CONTRACT.md).

### Thay đổi bàn giao

| File | Nội dung |
| --- | --- |
| `notebooks/Gate_C_Master.ipynb`, `scripts/run_gate_c.py`, `configs/gate_c.json` | Entry point Run all, source commit hoặc ZIP ghim hash, CPU config, preflight, unit tests, CLI |
| `src/seminar_eda/gate_c/` | QC và metrics; literal source-order stream; Q và λ; pilot; scoring; tiến độ, resume, HTML/Markdown, figures và ZIP |
| `docs/gate_c_literature/` | Năm deliverable C1, rubric định nghĩa trước, proposal E1/E2 |
| `src/seminar_eda/gate_b/newsp.py`, `tests/test_gate_c.py` | Regression whitespace cuối Q, fixture EDA/replay/sampling, resume và failure propagation |
| `pyproject.toml`, `uv.lock`, `scripts/check_notebooks.py` | Khai báo NumPy trực tiếp cùng version đã khóa, hỗ trợ lint Master |
| README, RESEARCH_PLAN, GATE_C_PLAN, GATE_C_QUICKSTART, docs quyết định/hợp đồng/từ điển | Phạm vi Gate C, nguồn, công thức, hướng dẫn review và tái chạy |

### Kết quả đo local

| Kiểm tra | Kết quả |
| --- | --- |
| `uv export --offline --locked --no-emit-project` với Python 3.14.9 và `uv pip sync --require-hashes` trong venv sạch | Lock export thành công, 47 packages được sync cho interpreter này, gồm NumPy 2.5.5, Matplotlib 3.10.8, zstandard 0.25.0 |
| `PYTHONPATH=src python -m unittest discover -s tests -v` trong venv khóa | 34 test pass, gồm 24 Gate A/B và 10 Gate C |
| `ruff check src scripts tests` và `git diff --check` | Pass |
| `PYTHONPATH=src python scripts/check_notebooks.py --gate-b` và `--gate-c` | Validate source 01–03 và Gate_C_Master, không chạy kernel Colab |
| Smoke raw local `20261206T140623Z-e60008d804b9` | Tất cả SHA archive khớp. SNAP và NetFlow C2 đọc prefix 50.000 dòng. C2/C3 SNB đọc toàn archive, C3 NetFlow đọc toàn sáu stream, C4 kiểm toàn bộ Q |
| Smoke NetFlow riêng `20261206T140623Z-8fb429aebbf9` | C2 đủ 3.114.895 bản ghi đỉnh, 2.849.732 bản ghi cạnh, 10.174 đỉnh cô lập, 8 nhãn cạnh. RapidFlow nguyên bản đọc full G₀ và xử lý đủ 100 insertion đầu cho ba Q. Tất cả count = 0 và được giữ trong hồ sơ. Wall 3,21–3,46 s, peak RSS 839.552–889.508 KiB theo từng child |
| Rerun pilot | Cùng G₀ SHA, S prefix SHA, ba Q và query digests, 100 update/case và count = 0 như run `20261206T140226Z-c01cae9a3181`. Thời gian thay đổi theo runtime |
| Package smoke | Hai run `PARTIAL` có C6 thành công. Đọc lại ZIP CRC, danh sách file và SHA-256 mọi artifact. Kiểm trực quan PNG mẫu; review tất cả figure ở Colab còn mở |

Các ZIP local [smoke tổng hợp](results/gate-c-smoke/20261206T140623Z-e60008d804b9/gate_c_evidence.zip) và [smoke RapidFlow/NetFlow](results/gate-c-netflow-smoke/20261206T140623Z-8fb429aebbf9/gate_c_evidence.zip) nằm trong thư mục ignored. Đây là hồ sơ triển khai, không thay run Colab.

### Những điểm quyết định workload

- **NetFlow NewSP** là ứng viên chính có điều kiện. Sáu stream replay đủ **60.000** thao tác trên trạng thái cặp bị tác động từ cùng G₀ độc lập. Trong **2.700** Q, **2.670** có schema graph đơn có nhãn và **30** legacy tách riêng. **12/12** Q Gate B2 chấp nhận whitespace cuối. Q `Nquery180_8/Q_136` giữ nguyên nhãn cạnh ngoài G₀ `32513`, có hồ sơ riêng và không được chọn cho pilot. Tương hợp chữ ký nhãn không đồng nghĩa có nghiệm. Sampling chưa cần cho pilot RF dùng prefix. Bộ Q/stream ở Gate D có thể giữ thêm strata zero-event và event-bearing có quy tắc được chốt trước.
- **SNB SF0.1** dùng làm ứng viên bổ sung. Đọc đủ **287.330** dòng wire, kiểm schema từng opcode và hai checksum stream được nhúng. Metadata **321.484**. Counter trước export cutoff giải thích khả năng có chênh lệch **34.154** nhưng chưa quy toàn bộ chênh lệch cho cutoff. Merge, projection, semantics và replay transaction vẫn mở.
- **LiveJournal SNAP** dự phòng cấu trúc tĩnh. Chưa kiểm full SNAP local. Tiếp tục tìm artifact RapidFlow có provenance rõ, hoặc xin duyệt một biến thể tái tạo riêng nếu cần.
- **Benchmark E1/E2** còn BLOCKED về launcher E1, I/O release E2 phù hợp G₀ đầy đủ, so sánh per-update và quyền dùng lại từng bản dẫn xuất. Cần phê duyệt contract chung, strata, k và dataset chính trước Gate D. Không có số đo speedup.

Chạy [Master Notebook](notebooks/Gate_C_Master.ipynb) theo [Quickstart](GATE_C_QUICKSTART.md). Commit chính thức chưa chứa thay đổi Gate C. Dùng source ZIP có SHA-256 nếu chạy trước khi Project Lead quyết định commit. Resume bằng `RESUME_RUN_ID`; runner kiểm lại archive và checkpoint, giữ attempt mới và tạo ZIP mới. Không có commit hoặc push trong phiên triển khai.

---


## Gate B1 · Dataset Acquisition

Đã tải SNAP LiveJournal vô hướng và NetFlow NewSP, tái sử dụng hai archive SNB SF0.1. Bốn archive có mặt trong `data/raw/` và đã kiểm tra tính toàn vẹn. Ghi nhận hash, nguồn, phiên bản nếu có và timestamp trong [manifest](configs/dataset_acquisition_manifest.json). [Báo cáo Gate B1 và hướng dẫn đưa raw lên Drive](DATASET_ACQUISITION_REPORT.md).

Phạm vi B1 được duyệt riêng cho bốn archive. Các kiểm tra chất lượng và blocker dưới đây là hồ sơ từ phiên Gate B trước khi tách giai đoạn. Gate B2 chưa được khởi động theo phạm vi mới.

## Hồ sơ Gate B trước khi tách giai đoạn

**Ngày 04/12/2026.** Đã hoàn thành bộ triển khai và chạy smoke test local. Kiểm tra dữ liệu thật thành công cho **SNB Interactive v1 SF0.1**. LiveJournal và NetFlow có báo cáo blocker. Chưa thực thi Gate B trên Colab.

Gate A và A+ đã được nghiệm thu. Theo bằng chứng người dùng và reviewer cung cấp, Colab CPU chạy từ commit `fd13eb86fcb6eabb021889b774c33c2f32946d22`, run `20261204T102229Z-db1769000b85`, Python 3.13.18, 2 CPU logical, khoảng 11 GiB RAM khả dụng ban đầu, 107,6 GiB disk trống, swap 0. 12/12 tests pass, checksum đầu vào/đầu ra và bản lưu Drive pass, workspace lúc audit sạch. Reviewer đối chiếu độc lập ba payload của manifest và bootstrap log.

Workspace bắt đầu Gate B sạch tại `8031021`. Hai commit Colab sau `fd13eb8` chỉ thay đổi `notebooks/00_source_audit.ipynb`. Giữ nguyên bytes và output notebook này làm bằng chứng. Có thể lấy source 00 trước khi thực thi bằng `git show fd13eb8:notebooks/00_source_audit.ipynb`. Notebook source Gate B là 01–03, giữ output rỗng sau các lần smoke local.

### Đã triển khai

| Thay đổi | File |
| --- | --- |
| Đọc có giới hạn cho SNAP, SNB và NewSP, lưu raw bất biến, GET tường minh theo allowlist điều khoản và checksum, manifest/verify/publish | `src/seminar_eda/gate_b/`, `scripts/validate_datasets.py` |
| Cấu hình bản phân phối và quyền tiếp cận, phiên bản và hash SNB khớp SURF, khóa Zstandard và Matplotlib | `configs/datasets.json`, `pyproject.toml`, `uv.lock` |
| Notebook 01–03 nhập config, trình bày số đo từ bảng thật hoặc hiện blocker, dùng CLI chung | `notebooks/01_livejournal_eda.ipynb`, `02_snb_eda.ipynb`, `03_netflow_eda.ipynb` |
| Bộ test adapter/workflow, lệnh kiểm và thực thi riêng notebook 01–03 để bảo toàn 00 | `tests/test_gate_b.py`, `scripts/check_notebooks.py` |
| Hướng dẫn Colab CPU, đề xuất graph contract và hồ sơ audit | `GATE_B_QUICKSTART.md`, `docs/GATE_B_GRAPH_CONTRACT.md`, `docs/SOURCE_INVENTORY.md`, `docs/DATA_DICTIONARY.md`, `docs/DECISIONS.md`, `README.md`, báo cáo này |

### Bằng chứng và giới hạn

| Dataset | Đã kiểm chứng trên dữ liệu thật local | Còn lại |
| --- | --- | --- |
| LDBC SNB Interactive v1 | Hai archive R2 SF0.1 tổng 25.367.899 byte. SHA-256 toàn tệp đã đo và khóa trong registry. Kích thước và MD5 từng tệp khớp metadata SURF/CWI Datagen v1.0.0. Đọc tar theo luồng và kiểm 33 bảng. | Lượt chạy chỉ kiểm tới 2.000 dòng mỗi thành viên cho QC schema. Chưa kiểm đầy đủ payload update, toàn vẹn tham chiếu, ghép và replay liên file. |
| LiveJournal | GET artifact RapidFlow trả 404. Xác nhận các bản SNAP có hướng/vô hướng và schema theo trang chính thức cùng header đã kiểm ở Gate A. Gate B kiểm adapter bằng fixture. | Chưa tìm thấy điều khoản đúng cho hai tệp SNAP. Cần bản được cấp quyền trước khi tính hash thực tế hoặc đo loop, trùng và lỗi trên raw. |
| NetFlow | Tiếp tục xác nhận blocker HKUST. Kiểm định danh NewSP qua repo chính thức, manifest nhóm và mã graph nguồn. Kiểm adapter ZIP và replay bằng fixture. | Chưa có ZIP được cấp quyền. SHA-256 NewSP trong registry vẫn là hash do nhóm cung cấp. Chưa tính lại hash, kiểm inventory hay replay trên archive thật trong phiên Gate B. |

Run SNB local [20261204T104624Z-eb4a868b8d64](results/snb_interactive_v1/20261204T104624Z-eb4a868b8d64/manifest.json) ghi 8 bảng thực thể, 23 bảng quan hệ và 2 bảng thuộc tính. Kiểm 59.320 dòng snapshot, trong đó có 2.000 dòng chứa ít nhất một trường rỗng. Không thấy dòng sai số trường, UTF-8 lỗi hoặc ID sai định dạng trong phần đã kiểm. Kiểm tiền tố của 2.172 dòng update, gồm toàn bộ 172 dòng person và 2.000 dòng forum. Không thấy prefix sai schema, opcode ngoài nhóm hoặc mốc sự kiện giảm trong phần đã kiểm.

Hai member update nhúng trong snapshot khớp SHA-256 với hai member trong archive stream riêng. Tổng số dòng vật lý toàn bộ stream là **287.330**, còn `updateStream.properties` khai báo **321.484** sự kiện. Chưa có căn cứ gán nguyên nhân hoặc dùng một con số thay cho con số kia. Thời gian chạy local từ raw đã tải khoảng 0,76 giây, peak RSS tiến trình khoảng 83 MiB. Hình có phạm vi tiền tố và lấy giá trị trực tiếp từ bảng CSV. [Bảng số liệu](results/snb_interactive_v1/20261204T104624Z-eb4a868b8d64/summary.csv), [hình PNG](results/snb_interactive_v1/20261204T104624Z-eb4a868b8d64/snb_update_operations.png), [kiểm kê và nguồn tham chiếu](docs/SOURCE_INVENTORY.md).

### Kiểm thử đã chạy

| Lệnh hoặc bước kiểm | Kết quả |
| --- | --- |
| `PYTHONPATH=src /tmp/seminar-gate-b-venv/bin/python -m unittest discover -s tests -v` | 23/23 pass trên Python 3.13.11. Bao phủ fixture SNAP/SNB/NewSP, record lỗi, replay, checksum, nguồn thiếu, GET lỗi, prefix gzip và giới hạn bung tar |
| `/tmp/seminar-uv lock --check --offline --python /tmp/seminar-gate-b-venv/bin/python` với cache local | Pass, 52 mục trong lock |
| `ruff check --exclude notebooks/00_source_audit.ipynb .` và `ruff format --check --exclude notebooks/00_source_audit.ipynb .` trong venv Gate B | Pass, 25 file đúng định dạng. 00 là notebook bằng chứng ngoài phạm vi lint source |
| `python scripts/check_notebooks.py --gate-b` và `python scripts/check_notebooks.py --execute-gate-b` trong venv Gate B | Cả ba notebook chạy từ kernel local mới. 02 cho số quan sát thật trên SNB. 01 và 03 xuất trạng thái blocked. Source notebooks không có output lưu |
| `python scripts/validate_datasets.py --source snb_interactive_v1 --acquire` trong venv Gate B | Lần lấy raw dùng HTTPS GET curl. Lần chạy cuối tái dùng raw sau khi kiểm SHA-256. Kết quả CSV, JSON, SVG và PNG đã kiểm |
| CLI `--verify` cho cả sáu bản phân phối, `--publish` checkpoint SNB sang đích local mới | Một run success và năm run blocked có checksum hợp lệ. Bản sao local của SNB kiểm lại thành công |
| `git diff --check` và `git diff --exit-code -- notebooks/00_source_audit.ipynb` | Pass. Giữ nguyên notebook bằng chứng, dữ liệu/artefact raw và kết quả Git ignored |

Lần dò HTTP bằng urllib mặc định cho SNB nhận 403. GET bằng curl chuẩn đạt 200 và tải đúng bytes. Lần thử đầu của giới hạn Zstandard từ chối cửa sổ của file thật. Đã đo cửa sổ Zstandard của hai gói là 4 MiB, đặt giới hạn giải mã hữu hạn phù hợp và kiểm lại với file thật. Đã xem PNG local, đối chiếu giá trị với CSV. Kiểm tra người dùng và Drive trên Colab thuộc bước thực thi tiếp theo, kết quả Gate A+ không thay cho bước đó.

### Bước cần reviewer quyết định

- Xác nhận quyền hoặc cung cấp đường dẫn được phép cho artifact HKUST/SNAP/NewSP. Rà chênh lệch khai báo `num_events` của SNB trước khi dùng stream làm workload.
- Phê duyệt [đề xuất graph contract](docs/GATE_B_GRAPH_CONTRACT.md) trước khi projection, ghép luồng, ánh xạ nhãn hoặc sampling. Chưa chọn dataset chính.
- Thực hiện [quickstart Gate B trên Colab CPU](GATE_B_QUICKSTART.md) và gửi các checkpoint đã kiểm. Bản tái chạy từ cache raw luôn tạo run mới. Gate C cần quyết định riêng. Workspace chưa commit hoặc push thay đổi Gate B.

## Gate A+ — Kiểm chứng local đã hoàn thành

**Ngày 04/12/2026.** Gate A đã được chấp nhận ở mức bàn giao. Gate A+ đã kiểm thử tại máy local. Google Colab và Google Drive thật chờ người dùng thực thi các cell trong [COLAB_QUICKSTART.md](COLAB_QUICKSTART.md). Gate B chưa bắt đầu. Tích hợp E1 còn là việc của phần so sánh thuật toán sau này, không chặn khảo sát cấu trúc khi Gate B được duyệt.

### Git, nguồn và file an toàn

- Trước khi sửa, `git status --short --branch --untracked-files=all` sạch ở `main`, HEAD `abd4c98`, cùng nhánh theo dõi `origin/main` theo thông tin Git local. Gate A đã nằm trong commit này. Đã clone không dùng hardlink vào thư mục tạm, checkout đúng HEAD bằng detached checkout và kiểm tra status sạch cả trước lẫn sau khi chạy 12 unit tests.
- Rà 36 Git blob khác nhau trong lịch sử mà `git rev-list --objects --all` thấy và 36 file ứng viên trong workspace sau khi thêm quickstart. File lớn nhất là `uv.lock`, 110.473 byte. Kiểm tra theo đường dẫn, nội dung nhị phân và mẫu khóa riêng, token, URL có thông tin xác thực và đường dẫn home cá nhân không phát hiện kết quả khớp. Phạm vi kiểm tra là các Git ref local và các file hiện có thể đưa vào index. URL HKUST có mã chia sẻ công khai từ README tác giả, đã được ghi ở Gate A như một tham chiếu nguồn.
- `git check-ignore -v --no-index` xác nhận `.env`, `.env.local`, `.aws/credentials`, dữ liệu, kết quả, hình, báo cáo và venv bị loại. ZIP Quickstart lấy 36 file nguồn, không có `.git`, raw, artifact kết quả hoặc cache. File chưa theo dõi duy nhất do Gate A+ tạo là `COLAB_QUICKSTART.md`.
- ZIP lấy nội dung đang làm việc nên dùng được trước khi commit Gate A+. Clone theo GitHub cần một commit đã chứa Gate A+ và truy cập được từ Colab. Bản ZIP không có Git metadata. Quickstart ghi SHA-256 của ZIP trong `bootstrap.log`, còn checkpoint sẽ để trạng thái Git là `null`.

### Thay đổi Gate A+

| File | Nội dung |
| --- | --- |
| `COLAB_QUICKSTART.md`, `README.md`, `docs/EXECUTION_GUIDE.md` | Thêm luồng ZIP hoặc checkout, các cell Colab CPU, hướng dẫn trả kết quả và liên kết từ README |
| `.gitignore` | Thêm các biến thể `.env.*` và metadata xác thực AWS trong root, giữ ngoại lệ `.env.example` |
| `scripts/bootstrap_colab.sh` | Kiểm phiên bản và ghi đường dẫn interpreter runtime, dùng interpreter đó tạo venv riêng, cấm uv tự tải interpreter khác, xuất và đồng bộ requirements từ lock, in interpreter chạy tests |
| `notebooks/00_source_audit.ipynb`, `src/seminar_eda/audit.py`, `docs/DATA_DICTIONARY.md`, `tests/test_audit.py` | Ghi `python_executable` của tiến trình audit vào môi trường, hiển thị trong notebook và kiểm tra bằng test hiện có |
| `HANDOFF_REPORT.md` | Tách bằng chứng Gate A, smoke test Gate A+ và bước xác minh Colab cần thực hiện |

### Kết quả smoke test Gate A+

| Kiểm tra | Kết quả |
| --- | --- |
| `git clone --no-checkout --no-local`, `git checkout --detach`, `PYTHONPATH=<checkout>/src python -m unittest discover -s <checkout>/tests` | HEAD Gate A tái tạo từ Git, 12/12 pass trên Python 3.13.11 trong checkout sạch |
| `bash -n scripts/bootstrap_colab.sh`, `uv lock --check --offline --python <python-local>`, `python scripts/check_notebooks.py`, `ruff check .`, `ruff format --check .`, `git diff --check` | Pass. Sáu notebook qua kiểm tra cấu trúc và source không có output lưu sẵn |
| `WORK_ROOT=<thư-mục-tạm> UV_BIN=<uv-0.9.18> PYTHON_BIN=<python-3.13.11> UV_OFFLINE=1 bash scripts/bootstrap_colab.sh` | Import thành công, 12/12 pass trong venv riêng. Khi cấu hình `WORK_ROOT` nằm trong `DATA_ROOT`, bootstrap báo lỗi trước khi tạo thư mục |
| Lệnh ZIP ở Quickstart rồi chạy sáu cell và notebook 00 trong kernel Jupyter local mới | 12/12 pass. Đường dẫn notebook kernel khớp `python_executable`. Interpreter chạy tests ở venv riêng. SHA-256 đầu vào, checkpoint VM, checkpoint sau copy và bootstrap log đều khớp. Dùng wheel uv offline và thư mục local thay cho upload/Drive |
| Quyền Colab, lựa chọn accelerator, truy cập GitHub và ghi vào Drive thật | Chưa kiểm chứng. Người dùng thao tác ở Colab hosted runtime và chỉ định thư mục Drive được phép lưu |

Lần mô phỏng đầu phát hiện venv Jupyter local thiếu pip. Dựng một venv local mới bằng lock và thêm pip bằng `ensurepip` để kiểm thử luồng cài công cụ như Quickstart. Giữ nguyên notebook source trong lần kiểm thử. Bộ test hiện có cũng kiểm việc từ chối ghi đè checkpoint và phát hiện payload sai checksum.

### Lệnh Git để người dùng tự thực hiện

Danh sách dưới đây chỉ gồm các thay đổi Gate A+ đã rà. Chạy từ root repo sau khi xem diff. `COLAB_QUICKSTART.md` là file mới nên sẽ xuất hiện đầy đủ trong diff sau khi stage. Có thể dùng ngay luồng ZIP nếu muốn xác minh Colab trước khi commit.

```bash
git status --short --branch --untracked-files=all
git add -- .gitignore COLAB_QUICKSTART.md HANDOFF_REPORT.md README.md \
  docs/DATA_DICTIONARY.md docs/EXECUTION_GUIDE.md \
  notebooks/00_source_audit.ipynb scripts/bootstrap_colab.sh \
  src/seminar_eda/audit.py tests/test_audit.py
git diff --cached --check
git diff --cached --stat
git diff --cached
git commit -m "Document and verify Colab Gate A+ workflow"
git rev-parse HEAD
```

Nếu chọn dùng luồng GitHub, xuất bản commit theo nhánh đã được nhóm duyệt rồi dùng SHA từ lệnh trên. Giữ `data/`, `results/` và log Drive ngoài commit. Phiên Gate A+ không stage, commit hoặc push.

## Hồ sơ Gate A trước review

**Ngày 04/12/2026 · Đã triển khai audit và nền dự án, đã kiểm chứng local.** Colab chưa chạy. Gate B chờ duyệt nguồn và cấu hình kiểm tra dữ liệu thực.

### Công việc đã hoàn thành

- Đọc đủ `AGENTS.md`, `RESEARCH_PLAN.md`, `VISUALIZATION_GUIDELINES.md` và `CODEX_FIRST_TASK.md`. Workspace ban đầu ở `main`, HEAD `16252ae8f45dfa4b829575ad6a732a7cc71bf2ea`, với README đã được theo dõi và bốn tài liệu yêu cầu chưa được theo dõi. Bốn tài liệu được giữ nguyên. HEAD giữ nguyên trong phiên Gate A.
- Tạo notebook 00 trước phần triển khai khác. Notebook và CLI dùng chung logic kiểm tra registry, snapshot môi trường, tạo thư mục run mới và ghi checksum. Có lệnh kiểm lại checkpoint và sao chép sang đích người dùng chọn.
- Kiểm kê sáu bản phân phối thuộc D01–D03. Đọc parser, hợp đồng và test upstream RapidFlow, phần tích hợp IF-3 và native E2 tại các commit đã ghi. Ghi blocker có căn cứ cho tích hợp E1 thực và từng adapter dataset.
- Tạo fixture gắn nhãn kiểm thử, parser fixture, bậc đỉnh, mẫu đều cảm sinh và replay lỗi tường minh. Các phép toán chỉ dùng trên đồ thị nhỏ. Notebook 01–05 là khung `NOT RUN`. Chưa có bảng hoặc hình EDA, benchmark hay lựa chọn dataset chính.

### Cấu trúc tại Gate A

```text
.
├── AGENTS.md, RESEARCH_PLAN.md, VISUALIZATION_GUIDELINES.md, CODEX_FIRST_TASK.md
├── README.md, HANDOFF_REPORT.md
├── .gitignore, .python-version, pyproject.toml, uv.lock
├── configs/                  registry, cấu hình pilot đề xuất
├── docs/                     audit nguồn, hợp đồng thuật toán, từ điển, quyết định, cách chạy
├── notebooks/                00 audit và 01–05 khung chưa chạy
├── scripts/                  bootstrap, CLI audit/verify/publish, kiểm tra notebook
├── src/seminar_eda/          cấu hình, source adapter, đồ thị fixture, audit, checkpoint
├── tests/                    unit test và fixture
├── data/{raw,normalized,sampled}/
├── results/source_audit/     checkpoint audit local đã kiểm checksum
├── figures/
└── reports/
```

`data/`, `results/`, `figures/` và `reports/` được Git bỏ qua. Các thư mục rỗng hoặc ignored chỉ tồn tại khi được tạo ở workspace hoặc khi chạy tác vụ tương ứng.

### File tạo hoặc chỉnh sửa

| Nhóm | File |
| --- | --- |
| Chỉnh sửa | `README.md` |
| Mới ở root | `.gitignore`, `.python-version`, `pyproject.toml`, `uv.lock`, `HANDOFF_REPORT.md` |
| Cấu hình | `configs/datasets.json`, `configs/pilot.json` |
| Notebook | `notebooks/00_source_audit.ipynb`, `01_livejournal_eda.ipynb`, `02_snb_eda.ipynb`, `03_netflow_eda.ipynb`, `04_sampling_validation.ipynb`, `05_dataset_comparison.ipynb` |
| Lệnh | `scripts/audit_sources.py`, `bootstrap_colab.sh`, `check_notebooks.py` |
| Python | `src/seminar_eda/__init__.py`, `audit.py`, `checkpoint.py`, `config.py`, `fixture_graph.py`, `sources.py` |
| Kiểm thử | `tests/fixtures/directed_tiny.json`, `tests/test_audit.py`, `tests/test_fixture_graph.py` |
| Tài liệu | `docs/ALGORITHM_CONTRACT.md`, `DATA_DICTIONARY.md`, `DECISIONS.md`, `EXECUTION_GUIDE.md`, `SOURCE_INVENTORY.md` |

### Quyết định kỹ thuật và giả định

- Gate A gồm audit và kiểm chứng nền bằng fixture. Các yêu cầu rộng hơn về EDA, pilot hai phương pháp, thống kê, hình và tái chạy pilot được giữ ở các gate tiếp theo. Fixture dùng đồ thị đơn và chọn chiều rõ ràng trong đầu vào. Chính sách đó chưa được áp dụng cho nguồn thực.
- Python 3.13 là mặc định. `pyproject.toml` chấp nhận 3.12–3.14 cho Gate A. Audit và fixture dùng thư viện chuẩn để giảm tải trên Colab. `uv.lock` khóa nhóm dev cho lint, nbformat và Jupyter. Bootstrap xuất requirements từ cùng lock và kiểm tra trong môi trường ảo riêng.
- Audit dùng `DATA_ROOT`, `WORK_ROOT`, `OUTPUT_ROOT` và tách vị trí ghi khỏi dữ liệu gốc. Checkpoint ghi Git state và hash đầu vào cấu hình. Bản sao xuất bản chỉ có manifest thành công sau khi kiểm payload ở đích. Một lần chạy lại audit tạo run ID mới. Resume cho EDA thực chưa triển khai.
- SNB `CsvBasic-StringDateFormatter` với một partition ở SF0.1/0.3/1 là lựa chọn phục vụ kiểm kê có giới hạn. Config pilot giữ 10k/50k và seed 42/43/44 ở trạng thái `proposed`. Gate A chưa dùng seed hoặc chọn projection, nhãn hay biến thể nguồn thực. [Nhật ký quyết định](docs/DECISIONS.md).

### Kiểm thử đã thực hiện

| Lệnh từ root hoặc thao tác | Kết quả thực tế |
| --- | --- |
| `/tmp/seminar-uv lock --python /usr/bin/python` | Sinh `uv.lock` bằng uv 0.9.18. Resolver đọc metadata PyPI |
| `/tmp/seminar-uv sync --locked --python 3.13` với cache, Python và venv dưới `/tmp` | CPython 3.13.11, cài 38 gói trong môi trường local |
| `/tmp/seminar-uv lock --check --offline` với cache đã tạo | Pass, resolver xác nhận 43 mục trong lock |
| `PYTHONPATH=src /tmp/seminar-eda-venv/bin/python -m unittest discover -s tests -v` | 12/12 pass trên Python 3.13.11 |
| `PYTHONPATH=src python -m unittest discover -s tests -v` | 12/12 pass trên Python hệ thống 3.14.9 |
| `/tmp/seminar-eda-venv/bin/ruff check .` và `/tmp/seminar-eda-venv/bin/ruff format --check .` | Pass lần cuối, 16 file đúng định dạng |
| `/tmp/seminar-eda-venv/bin/python scripts/check_notebooks.py` | Kiểm schema nbformat, cú pháp cell và trạng thái source của 6 notebook thành công |
| `WORK_ROOT=/tmp/seminar-gate-a-local /tmp/seminar-eda-venv/bin/python scripts/check_notebooks.py --execute-audit` | 00 chạy thành công trong kernel local mới trên Python 3.13.11. Source notebook còn sạch output. 01–05 chỉ được kiểm định |
| `bash -n scripts/bootstrap_colab.sh` và `WORK_ROOT=/tmp/seminar-gate-a-bootstrap UV_BIN=/tmp/seminar-uv PYTHON_BIN=/tmp/seminar-python/cpython-3.13.11-linux-x86_64-gnu/bin/python3.13 UV_OFFLINE=1 UV_CACHE_DIR=/tmp/seminar-uv-cache bash scripts/bootstrap_colab.sh` | Shell syntax pass. Bootstrap local xuất requirements, tạo venv, import thành công, 12/12 test pass |
| `WORK_ROOT=/tmp/seminar-gate-a-cli /tmp/seminar-eda-venv/bin/python scripts/audit_sources.py`, sau đó `--verify` và `--publish` vào đích local mới | CLI run `20261204T075838Z-fb8166ec14bd` và bản sao pass checksum. Registry, pilot proposal và các hash đầu vào khớp với notebook |
| `git diff --check` | Pass cho diff của các file đã được Git theo dõi |

Lần lint đầu bắt hai import sau bước thiết lập `sys.path` trong notebook. Đã giới hạn miễn trừ E402 ở đúng hai dòng. Lần chạy Jupyter đầu bị sandbox chặn socket loopback. Lần chạy với quyền loopback đã pass. Bootstrap ban đầu gặp PEP 668 khi gọi pip vào interpreter được uv quản lý. Sau khi chuyển sang venv riêng, lần chạy lại đã pass. Shell trong sandbox mặc định cũng không phân giải DNS cho GitHub/PyPI. Các truy vấn metadata công khai và cài dependency sau đó hoàn thành qua quyền đã được cấp.

Checkpoint notebook đã kiểm chứng tại [manifest local](results/source_audit/20261204T075803Z-5e62c24307e2/manifest.json). Manifest ghi `success` cho audit metadata, `not_run` cho phân tích dataset, và trạng thái workspace `dirty: true`. Không có kết quả test E1/E2 hoặc Colab trong phiên này.

### Nguồn dữ liệu và hợp đồng đã xác minh

| Nguồn | Bằng chứng đã xác minh | Còn mở |
| --- | --- | --- |
| LiveJournal SNAP | Hai URL đúng tên, HEAD 200, header qua Range 206, hai kích thước nén 259.619.239 và 124.262.769 byte | Giấy phép dataset, bản phát hành bất biến, toàn file, checksum và biến thể được phép dùng |
| LiveJournal và NetFlow artifact RapidFlow | Paper §6.1/Table 3, README upstream và chuỗi liên kết tới SharePoint. HEAD thư mục SharePoint trả 404 trong phiên này | Tên tệp, phiên bản archive, schema, kích thước, checksum và quyền truy cập |
| LDBC SNB Interactive v1 | Catalogue và tên chín archive R2 và tài liệu schema cấp workload. Metadata SURF/CWI ghi Datagen v1.0.0 và tên giấy phép của bản SURF | HEAD R2 403 trong phiên này. Cần xác minh tải, tổng byte, checksum, phiên bản và điều khoản áp dụng đúng archive R2 |
| NetFlow bản NewSP của nhóm | Git tree và HEAD 200 xác nhận ZIP 41.559.499 byte tại commit cố định. Manifest nhóm ghi SHA-256 và các tệp G0/S/Q | Checksum chưa tính lại từ archive, quyền sử dụng, provenance thứ tự/timestamp và đối chiếu file nhóm đang có |
| RapidFlow / E1 / E2 | Parser RapidFlow upstream và bộ test RF-02. Parser, test D-R/rollback và output contract E2 đã được đọc tại commit đã ghi | Framework E1 thực, mapping tọa độ và quyền sở hữu event. E2 freeze còn ở trạng thái đề xuất, chưa chạy cặp E1/E2 |

Xác minh file được giới hạn ở HTTP HEAD và hai yêu cầu Range 1.024 byte của SNAP. Audit mã upstream cũng đọc tối đa 300.000 byte đầu của hai tệp ví dụ do RapidFlow đi kèm để đối chiếu cú pháp. Chưa tải archive hoàn chỉnh. Số graph trong báo cáo nguồn là số công bố, không phải kết quả tự đo. [Kiểm kê nguồn với URL và điều kiện](docs/SOURCE_INVENTORY.md), [hợp đồng và commit](docs/ALGORITHM_CONTRACT.md).

### Cách kiểm tra lại

1. Từ root, chạy `uv sync --locked`, `PYTHONPATH=src uv run --locked python -m unittest discover -s tests -v` và `uv run --locked ruff check .`.
2. Chạy `uv run --locked python scripts/check_notebooks.py --execute-audit`. Khi Jupyter cần quyền loopback, có thể chạy kiểm định source notebook riêng bằng lệnh bỏ cờ `--execute-audit`.
3. Chạy `python scripts/audit_sources.py --verify results/source_audit/20261204T075803Z-5e62c24307e2` để kiểm tra checkpoint bàn giao. Nếu thư mục ignored đã được dọn hoặc khi dùng checkout khác, chạy `python scripts/audit_sources.py` để tạo checkpoint mới và kiểm tra đường dẫn lệnh in ra.
4. Trên Colab CPU, tải source snapshot workspace hoặc checkout commit có nội dung Gate A, mở `00_source_audit.ipynb`, cấu hình roots, chạy bootstrap và chạy lại notebook từ đầu. Khi cần lưu bền vững, người dùng tự mount Drive, chọn đích và dùng lệnh `--publish`. Gửi lại stdout bootstrap, `manifest.json`, `environment.json` và `run.log` để đối chiếu. [Hướng dẫn từng bước](docs/EXECUTION_GUIDE.md).

### Đề xuất cho Gate B

1. Xác nhận đường truy cập artifact HKUST hoặc cung cấp bản được ủy quyền kèm danh mục/giấy phép. Đối chiếu ZIP NewSP với manifest nhóm. Xác nhận một archive SNB đúng phiên bản và điều khoản trước khi thử tải.
2. Chốt hợp đồng đồ thị riêng cho mỗi nguồn trước mọi phép projection hoặc tái gán nhãn. Việc lấy gói E1 Framework, hợp đồng mapping và output phục vụ đối chiếu thuật toán ở giai đoạn sau.
3. Chạy bootstrap và notebook 00 trên Colab CPU rồi lưu checkpoint. Khi được duyệt Gate B, xác minh header, checksum, kích thước và quyền cho từng tệp, sau đó chạy một cấu hình nhỏ cho mỗi nguồn truy cập được. Báo cả lỗi và nguồn còn thiếu trước khi đề xuất Gate C.

Phiên triển khai ban đầu dừng ở Gate A. Trạng thái Git và kiểm chứng sau review nằm trong phần Gate A+ ở trên.
