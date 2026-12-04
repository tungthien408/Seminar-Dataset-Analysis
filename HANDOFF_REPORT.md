# Bàn giao Gate A — Seminar-Dataset-Analysis

**Ngày 04/12/2026 · Đã triển khai audit và nền dự án, đã kiểm chứng local.** Colab chưa chạy. Gate B chờ duyệt nguồn và cấu hình kiểm tra dữ liệu thực.

## Công việc đã hoàn thành

- Đọc đủ `AGENTS.md`, `RESEARCH_PLAN.md`, `VISUALIZATION_GUIDELINES.md` và `CODEX_FIRST_TASK.md`. Workspace ban đầu ở `main`, HEAD `16252ae8f45dfa4b829575ad6a732a7cc71bf2ea`, với README đã được theo dõi và bốn tài liệu yêu cầu chưa được theo dõi. Bốn tài liệu được giữ nguyên. Git vẫn ở cùng HEAD.
- Tạo notebook 00 trước phần triển khai khác. Notebook và CLI dùng chung logic kiểm tra registry, snapshot môi trường, tạo thư mục run mới và ghi checksum. Có lệnh kiểm lại checkpoint và sao chép sang đích người dùng chọn.
- Kiểm kê sáu bản phân phối thuộc D01–D03. Đọc parser, hợp đồng và test upstream RapidFlow, phần tích hợp IF-3 và native E2 tại các commit đã ghi. Ghi blocker có căn cứ cho tích hợp E1 thực và từng adapter dataset.
- Tạo fixture gắn nhãn kiểm thử, parser fixture, bậc đỉnh, mẫu đều cảm sinh và replay lỗi tường minh. Các phép toán chỉ dùng trên đồ thị nhỏ. Notebook 01–05 là khung `NOT RUN`. Chưa có bảng hoặc hình EDA, benchmark hay lựa chọn dataset chính.

## Cấu trúc hiện tại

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

## File tạo hoặc chỉnh sửa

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

## Quyết định kỹ thuật và giả định

- Gate A gồm audit và kiểm chứng nền bằng fixture. Các yêu cầu rộng hơn về EDA, pilot hai phương pháp, thống kê, hình và tái chạy pilot được giữ ở các gate tiếp theo. Fixture dùng đồ thị đơn và chọn chiều rõ ràng trong đầu vào. Chính sách đó chưa được áp dụng cho nguồn thực.
- Python 3.13 là mặc định. `pyproject.toml` chấp nhận 3.12–3.14 cho Gate A. Audit và fixture dùng thư viện chuẩn để giảm tải trên Colab. `uv.lock` khóa nhóm dev cho lint, nbformat và Jupyter. Bootstrap xuất requirements từ cùng lock và kiểm tra trong môi trường ảo riêng.
- Audit dùng `DATA_ROOT`, `WORK_ROOT`, `OUTPUT_ROOT` và tách vị trí ghi khỏi dữ liệu gốc. Checkpoint ghi Git state và hash đầu vào cấu hình. Bản sao xuất bản chỉ có manifest thành công sau khi kiểm payload ở đích. Một lần chạy lại audit tạo run ID mới. Resume cho EDA thực chưa triển khai.
- SNB `CsvBasic-StringDateFormatter` với một partition ở SF0.1/0.3/1 là lựa chọn phục vụ kiểm kê có giới hạn. Config pilot giữ 10k/50k và seed 42/43/44 ở trạng thái `proposed`. Gate A chưa dùng seed hoặc chọn projection, nhãn hay biến thể nguồn thực. [Nhật ký quyết định](docs/DECISIONS.md).

## Kiểm thử đã thực hiện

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

## Nguồn dữ liệu và hợp đồng đã xác minh

| Nguồn | Bằng chứng đã xác minh | Còn mở |
| --- | --- | --- |
| LiveJournal SNAP | Hai URL đúng tên, HEAD 200, header qua Range 206, hai kích thước nén 259.619.239 và 124.262.769 byte | Giấy phép dataset, bản phát hành bất biến, toàn file, checksum và biến thể được phép dùng |
| LiveJournal và NetFlow artifact RapidFlow | Paper §6.1/Table 3, README upstream và chuỗi liên kết tới SharePoint. HEAD thư mục SharePoint trả 404 trong phiên này | Tên tệp, phiên bản archive, schema, kích thước, checksum và quyền truy cập |
| LDBC SNB Interactive v1 | Catalogue và tên chín archive R2 và tài liệu schema cấp workload. Metadata SURF/CWI ghi Datagen v1.0.0 và tên giấy phép của bản SURF | HEAD R2 403 trong phiên này. Cần xác minh tải, tổng byte, checksum, phiên bản và điều khoản áp dụng đúng archive R2 |
| NetFlow bản NewSP của nhóm | Git tree và HEAD 200 xác nhận ZIP 41.559.499 byte tại commit cố định. Manifest nhóm ghi SHA-256 và các tệp G0/S/Q | Checksum chưa tính lại từ archive, quyền sử dụng, provenance thứ tự/timestamp và đối chiếu file nhóm đang có |
| RapidFlow / E1 / E2 | Parser RapidFlow upstream và bộ test RF-02. Parser, test D-R/rollback và output contract E2 đã được đọc tại commit đã ghi | Framework E1 thực, mapping tọa độ và quyền sở hữu event. E2 freeze còn ở trạng thái đề xuất, chưa chạy cặp E1/E2 |

Xác minh file được giới hạn ở HTTP HEAD và hai yêu cầu Range 1.024 byte của SNAP. Audit mã upstream cũng đọc tối đa 300.000 byte đầu của hai tệp ví dụ do RapidFlow đi kèm để đối chiếu cú pháp. Chưa tải archive hoàn chỉnh. Số graph trong báo cáo nguồn là số công bố, không phải kết quả tự đo. [Kiểm kê nguồn với URL và điều kiện](docs/SOURCE_INVENTORY.md), [hợp đồng và commit](docs/ALGORITHM_CONTRACT.md).

## Cách kiểm tra lại

1. Từ root, chạy `uv sync --locked`, `PYTHONPATH=src uv run --locked python -m unittest discover -s tests -v` và `uv run --locked ruff check .`.
2. Chạy `uv run --locked python scripts/check_notebooks.py --execute-audit`. Khi Jupyter cần quyền loopback, có thể chạy kiểm định source notebook riêng bằng lệnh bỏ cờ `--execute-audit`.
3. Chạy `python scripts/audit_sources.py --verify results/source_audit/20261204T075803Z-5e62c24307e2` để kiểm tra checkpoint bàn giao. Nếu thư mục ignored đã được dọn hoặc khi dùng checkout khác, chạy `python scripts/audit_sources.py` để tạo checkpoint mới và kiểm tra đường dẫn lệnh in ra.
4. Trên Colab CPU, tải source snapshot workspace hoặc checkout commit có nội dung Gate A, mở `00_source_audit.ipynb`, cấu hình roots, chạy bootstrap và chạy lại notebook từ đầu. Khi cần lưu bền vững, người dùng tự mount Drive, chọn đích và dùng lệnh `--publish`. Gửi lại stdout bootstrap, `manifest.json`, `environment.json` và `run.log` để đối chiếu. [Hướng dẫn từng bước](docs/EXECUTION_GUIDE.md).

## Đề xuất cho Gate B

1. Xác nhận đường truy cập artifact HKUST hoặc cung cấp bản được ủy quyền kèm danh mục/giấy phép. Đối chiếu ZIP NewSP với manifest nhóm. Xác nhận một archive SNB đúng phiên bản và điều khoản trước khi thử tải.
2. Xin commit hoặc gói E1 Framework thực, hợp đồng mapping và output, rồi đối chiếu với E2 do nhóm phê duyệt. Chốt graph contract riêng cho mỗi nguồn trước mọi phép projection hoặc tái gán nhãn.
3. Chạy bootstrap và notebook 00 trên Colab CPU rồi lưu checkpoint. Khi được duyệt Gate B, xác minh header, checksum, kích thước và quyền cho từng tệp, sau đó chạy một cấu hình nhỏ cho mỗi nguồn truy cập được. Báo cả lỗi và nguồn còn thiếu trước khi đề xuất Gate C.

Phiên này dừng ở Gate A. Thay đổi nằm trong workspace, chưa tạo commit hoặc push.
