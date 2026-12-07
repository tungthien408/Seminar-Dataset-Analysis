# Báo cáo Gate D3 · 07/12/2026

## Trạng thái

| Gate | Trạng thái | Phạm vi |
|---|---|---|
| D3_DESIGN_READY | READY | Chín experiment, cấu hình khóa, bộ query và stream, workload và execution plan |
| D3_INFRASTRUCTURE_READY | READY_LOCAL | Kiểm tra hạ tầng qua test doubles, kiểm tra workload thật ở cấp độ dữ liệu và dry-run notebook local |
| D3_ENGINE_INTEGRATION_READY | BLOCKED | REAL_E1_INTEGRATION_PENDING, REAL_E2_HANDOFF_PENDING, IF-2/IF-4/IF-5 production admission và evidence NetFlow |
| D4_READY | BLOCKED | Chờ engine, qualification và xác minh envelope trong Kaggle CPU |
| OFFICIAL_AUTHORIZED | PENDING | Chờ kết quả D4 và phê duyệt có provenance từ Project Lead |
| Kaggle Save Version | PREPARED_NOT_RUN | Notebook đã chuẩn bị, chưa có phiên Save Version thực |

Không thực hiện lại sampling. Không tải raw dataset, chạy engine thực, chạy official benchmark, commit hoặc push trong D3.

## Nguồn và kiểm tra

Workspace bắt đầu sạch tại `main`, HEAD và `origin/main` cùng `fe6f6ffeb5cc78f3f379c213177660492e9996b3`. D2 run `20261207T003117Z-4d3eb9eb6724` có evidence SHA-256 `ef4eeb7841334894cb86d08b1bdefe9cca4acf7b42b854da46f09e0fb40dedd0` và workload SHA-256 `a040cead803608c44c51d5cab6e82fff0d15cb7a262e9a8417d42ebb33096f8a`. Hai SHA đo trực tiếp trên ZIP. Runner kiểm inventory và SHA-256 của mọi member trong workload archive.

Manifest của run ghi HEAD `218afad272b9e9ba63154157b0792e65db7ccf9c`, dirty state `true` và source SHA-256 `0961ea2087884aaa623753cd8f2be01e602bbe1182acb9f34f555df042985f05`. Tính lại source hash từ Git blobs ở commit đã push cho đúng tập file mà Gate D2 đưa vào `source_identity()` cho kết quả trùng khớp. Phạm vi đối chiếu gồm các file Python trong `src/seminar_eda`, dataset registry, D2 runner, `pyproject.toml` và `uv.lock`. Archive pin và run identity gốc vẫn được giữ cả hai.

## Thiết kế và đầu vào thực nghiệm

- MAIN60, APX35, CORE12, PILOT8, EXACT_ONLY25 và EXTENDED có đúng 60/35/12/8/25/3 query. Số Q theo k=0/1/2/3 là 60/35/3/1. CORE12 dùng seed 42, phân tầng theo vertex/edge count, density, nhãn và connectivity. Metadata symmetry chưa có. [Danh sách, đường dẫn, checksum và lý do chọn](configs/gate_d3_manifests/query_suites.json)
- Sáu prefix 1.000 dòng từ XS kiểm replay thành công trên XS/S/M/L/XL. Có thêm 30 kiểm tra prefix 100 dòng phục vụ pilot và sáu replay native 10.000 dòng phục vụ EXP08. Tỷ lệ delete thực của Ninsertion/Ndeletion10/20/30/40/50 lần lượt là 0%, 16,4%, 20,4%, 24,1%, 26,3% và 32,0%. D2 byte order, endpoint orientation, labels, ID và original update index được giữ trong plan. [Stream manifest](configs/gate_d3_manifests/common_stream_manifest.json), [replay validation](configs/gate_d3_manifests/common_stream_validation.csv)
- EXP01/02/04 có 60/70/72 workload logic, chia sở hữu 60/58/60. Tổng 178 workload và 1.780 execution slots. APX35 thay CORE12 cho EXP01/04 cho 385 workload và 3.850 slots. EXP06/07/08 thêm lần lượt 4/25/72 workload nếu bật. EXP03/05/09 dùng ZIP evidence từ các experiment nguồn. Pilot có 32 workload, 64 slots và sáu workload ứng viên trên graph lớn. [Experimental design](docs/EXPERIMENTAL_DESIGN.md), [workload plan](configs/gate_d3_manifests/workload_plan.csv), [execution plan](configs/gate_d3_manifests/execution_plan.csv), [pilot plan](configs/gate_d3_manifests/pilot_plan.csv)

## Audit engine

Qua GitHub, `QuangThang` tại thời điểm audit trỏ đến `a9d248183d11d0cb2baf29d49492b54c6a436614` (RF69). Bản local của repo thuật toán ở nhánh feature cũ nên dùng bản GitHub đã ghim để đọc docs và mã IF-4. Kiểm tra native grammar, D-R, IF-3 digest, IF-4 v2 summary/step và các công cụ provenance/ledger. Không thay đổi repo thuật toán. [RF69 commit](https://github.com/iamqthanq/Seminar_RapidFlow/commit/a9d248183d11d0cb2baf29d49492b54c6a436614), [D-R problem contract](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/dstar_problem_contract_v1.md), [native IF-4 producer](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/tests/native/rapidflow_apx_engines/src/harness_runner.cpp)

- E1 guide có library và fixture generator. Chờ real E1 launcher, verifier, provenance và evidence M0 từ Quang Thắng. [E1 integration guide](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/if3/E1_INTEGRATION_GUIDE.md)
- E2 RF65 candidate ghi build commit `141b9e3d3b55db20b95070a88e543d3cb260baa4`, binary SHA-256 khai báo `7881fecc37b99803765a2cf875c09c4e4e1c0f66688ba3102c32dd09913bfb29` và trạng thái đề xuất freeze. Binary RF65 và handoff IF-4/5 chưa có trong đầu vào D3. Binary E2 trong record D2 thuộc một build riêng. IF-4 digest-only yêu cầu active DM-B và native limits uncapped. Fallback do orbit cap cần evidence/policy từ owner. [Freeze manifest](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/release/e2_freeze_manifest.json), [freeze decision](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/release/e2_final_freeze_decision.md), [E2 Kaggle CPU](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/release/e2_kaggle_cpu.md)
- Handoff IF-4/IF-5 hiện chứng minh provenance ở fixture. RF69 đọc được validator và các witness ở cấp source. D3 giữ giao diện, kiểm full-run hoàn tất và gọi checker/verifier được pin khi có package owner. Test doubles chỉ kiểm orchestration, không chứng minh real E1/E2 parity hoặc matching correctness. [IF-3](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/if3/IF3_CONTRACT.md), [IF-4 provenance](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/if3/IF4_PROVENANCE.md), [IF-3/4/5 release scope](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/docs/release/e2_interfaces.md)

## Hạ tầng và nghiệm thu local

Runner và CLI nằm ở `src/seminar_eda/gate_d3/` và `scripts/run_gate_d3.py`. Bốn file config, manifest đã sinh, bộ tài liệu D3, notebook, CLI đóng gói, tests và fixture adapter là các file mới. README, Decisions và script kiểm notebook được cập nhật. D3 dùng standard library cho thực thi và Matplotlib theo lock hiện có cho xuất SVG/PNG từ bảng số liệu. Bốn cặp SVG/PNG được kiểm tra bằng dữ liệu fixture, với review trực quan mẫu EXP04. Các hình fixture nằm ngoài evidence thực nghiệm.

Hạ tầng dùng cặp E1/E2 tuần tự, luân phiên thứ tự qua repetition. Dữ liệu thô và log của từng attempt đi cùng execution lock, progress, ledger và archive SHA-256. Snapshot ở mốc 11 h loại file đang ghi và giữ được khi final export thất bại. Safe stop ghi SESSION_INTERRUPTED. Resume kiểm khóa, giữ lịch sử và chạy lại cặp dở trong cùng phiên mới. Aggregation kiểm ZIP, loại bản ghi lặp, định vị reused dependencies, kiểm full-run parity và xuất các thống kê riêng theo workload, engine và mode. Cross-environment evidence được tách theo compatibility, với dependency còn thiếu được ghi rõ. [Kiến trúc](docs/BENCHMARK_ARCHITECTURE.md), [checkpoint protocol](docs/CHECKPOINT_RESUME_PROTOCOL.md), [metrics](docs/METRICS.md)

24 GiB là envelope đề xuất cho toàn bộ engine tree, cộng headroom cho runtime. Supervisor thực hiện sampled tree RSS, có thể bỏ qua spike giữa hai mẫu. Chưa có hard cgroup cap được xác nhận. Giữ native default guards, không đặt thread/timeout/work/file/tuple caps trong D3. [Resource policy](docs/RESOURCE_POLICY.md)

### Lệnh đối chiếu

- `sha256sum results/gate-d2/20261207T003117Z-4d3eb9eb6724/gate_d2_{evidence,workload}.zip` · cả hai hash khớp.
- `python scripts/run_gate_d3.py prepare --workload results/gate-d2/20261207T003117Z-4d3eb9eb6724/gate_d2_workload.zip` · replay và tạo manifests thành công. Tám file có SHA-256 trùng khớp khi materialize lần thứ hai.
- `PYTHONPATH=src:/home/thien408/Projects/Market-Multi-Agent/.venv/lib/python3.14/site-packages MPLCONFIGDIR=/tmp/seminar-d3-mpl python -m unittest discover -s tests -v` · 66 tests, 2 skipped do thiếu binary/oracle thực đã ghim. Các test D3 kiểm fixture, correctness parity/censoring, aggregation, deadline, memory và resume.
- `/home/thien408/Projects/2026-2027/.venv/bin/python scripts/check_notebooks.py --gate-d3` · kiểm schema, syntax và trạng thái output sạch. Smoke test từ kit ZIP qua ba kernel IPython in-process mới xác nhận dry-run với D2 thật, dry-run thiếu D2 và PILOT bị chặn khi thiếu engine. Transport socket của Jupyter bị sandbox giới hạn.
- `ruff check src/seminar_eda/gate_d3 scripts/run_gate_d3.py scripts/package_gate_d3.py scripts/check_notebooks.py tests/test_gate_d3.py tests/fixtures/d3_engine.py` · PASS với Ruff cài ở môi trường local. `git diff --check` · PASS.

## Bàn giao và điều kiện D4

Artifact ở `results/gate-d3/gate_d3_benchmark_kit.zip`, SHA-256 trong sidecar cùng thư mục. ZIP có internal manifest kiểm pin từng file, chỉ chứa code, config, notebook, docs và derived metadata. D2 workload archive được giữ riêng. [Quickstart](GATE_D3_QUICKSTART.md), [Master Notebook](notebooks/Seminar_Benchmark_Master.ipynb), [phân công](docs/TEAM_EXECUTION_PLAN.md)

Lead review [thiết kế](docs/EXPERIMENTAL_DESIGN.md), [engine interface](docs/COMMON_OUTPUT_CONTRACT.md), [resource policy](docs/RESOURCE_POLICY.md) và [D4 pilot plan](docs/GATE_D4_PILOT_PLAN.md). Để mở D4, cần bàn giao và ghim hai engine packages, verifier production cho NetFlow và kết quả M0 do Quang Thắng cung cấp. D4 xác minh thực tế Kaggle CPU, digest/event parity, thời gian, RAM, fallback, dung lượng output và checkpoint/resume. Dựa trên evidence đó, Lead chọn CORE12/APX35, quyết định EXP06/07/08 và chốt timeout/threading/output policy trước khi phê duyệt official.
