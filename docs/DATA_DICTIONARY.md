# Từ điển dữ liệu — Gate A

## Registry và cấu hình

| Trường | Kiểu / nghĩa |
| --- | --- |
| `schema_version` | Số nguyên, hiện là 1 |
| `sources[].id`, `dataset` | ID bản phân phối duy nhất, nhóm D01/D02/D03 |
| `version`, `license` | Giá trị cho đúng bản phân phối, `null` khi chưa xác minh |
| `schema`, `references`, `checked_on` | Mô tả ở cấp bằng chứng, URL tham chiếu, ngày kiểm tra địa phương dạng ISO |
| `evidence_status` | `source_reported` cho paper, catalog hoặc manifest bên ngoài, `unavailable` khi thiếu nguồn |
| `source_reported_graph` | Số đỉnh, cạnh, nhãn hoặc số update do nguồn khác báo cáo. Hậu tố `_approx` giữ nghĩa xấp xỉ của paper |
| `access_status` | `head_ok`, `head_failed`, `catalogued`, `blocked` hoặc `local_unavailable`. HEAD chỉ kiểm tra metadata HTTP trong phiên audit |
| `adapter_status`, `blocker` | Trạng thái `blocked` của Gate A và lý do |
| `files[].name`, `role`, `url` | Tên và vai trò của file, URL HTTPS nếu xác minh được |
| `files[].compressed_bytes`, `expanded_bytes`, `sha256` | Số byte, SHA-256 hex của file. `null` biểu thị chưa biết. Dùng `file_evidence` để đọc nguồn giá trị |
| `files[].http_head_status` | Mã HTTP quan sát, `null` nếu chưa gửi HEAD cho đối tượng |
| `pilot.json` | Đề xuất hai phương pháp, mục tiêu đỉnh 10.000/50.000 và seed 42/43/44. Dùng trạng thái `proposed`. Chưa dùng seed nào trong audit |

## Fixture nhỏ

`tests/fixtures/directed_tiny.json` có `kind: synthetic_test_fixture`, `directed` boolean bắt buộc, `vertices` dạng `[ID nguyên, nhãn chuỗi]`, `edges` dạng `[nguồn, đích, nhãn]` và `updates` giữ thứ tự, mỗi phần tử `[insert|delete, nguồn, đích, nhãn]`. Hợp đồng fixture dùng đồ thị đơn, từ chối loop, endpoint thiếu, cạnh song song và update sai từng bước. Kích thước fixture cho phép kiểm tra bằng tay. Bậc trả về tuple `(in, out)` cho có hướng và `(degree,)` cho vô hướng. Mẫu lấy đều trên tập đỉnh rồi giữ tất cả cạnh có hai endpoint được chọn. Seed xác định kết quả trong môi trường Python đã ghi. Số liệu fixture chỉ phục vụ unit test.

## Kết quả audit

- `environment.json` ghi phiên bản Python, `python_executable` của tiến trình audit, platform, package đang cài, CPU logical, RAM host/giới hạn cgroup v2 khi lấy được và disk free dưới work/output. RAM và disk dùng byte. RAM host và giới hạn cgroup là các mốc riêng. Khóa chưa đo được có thể vắng. Checkpoint từ trước Gate A+ chưa có `python_executable`.
- `source_audit.json` ghi bản kê môi trường, registry đã xác thực và pilot proposal, không có phép đo graph.
- `run.log` ghi các bước audit và lỗi nếu có. `failure.json` ghi trạng thái, thời gian và lý do khi phát hiện lỗi sau khi tạo run.
- `manifest.json` ghi ID run, timestamp UTC, Git commit/dirty (có thể `null` nếu là bản chụp không Git), hash registry/pilot/lock, phương pháp, giây thực thi, peak RSS của tiến trình theo byte nếu có và SHA-256 của ba tệp output. `dataset_analysis_status` là `not_run`. `success` áp dụng cho checkpoint audit metadata và xuất hiện sau khi kiểm tra nội dung đầu ra. Khi lưu bền vững, lệnh publish kiểm tra lại toàn bộ file tại đích.
- Các trạng thái phép đo EDA dự kiến gồm `source_reported`, `observed_exact`, `estimated`, `not_applicable`, `unavailable`, `failed`, `skipped`. Lưu giá trị thiếu bằng `null` kèm trạng thái, lý do và đơn vị. Chỉ triển khai bảng metric và mã vẽ khi có cấu hình đã duyệt và số liệu thật.

## Gate B · Validation metadata và phạm vi đếm

- Registry giữ các trường audit Gate A và bổ sung `gate_b`. Các khóa Gate B gồm `adapter`, `access_status`, `inputs`, `download_allowed`, `terms_url`, `row_limit` và ngân sách byte bung khi áp dụng. Mỗi file có thể mang HTTP GET status và metadata checksum nhà cung cấp. SHA-256 của hai archive SNB là pin tái tạo đã đo.
- `manifest.json` ghi Gate, run/source ID, commit/dirty, hash mã Gate B, registry và lock, budget dòng, phiên bản, quyền, thời điểm UTC, danh sách raw đã kiểm với bytes và SHA-256, thời điểm fetch nếu có receipt, elapsed seconds và peak RSS khi đo được. `blocked` dành cho điều kiện nguồn chưa đủ. `failed` cho lỗi thực thi. `success` ghi báo cáo QC đã chạy và có thể chứa vấn đề chất lượng.
- `summary.csv` gồm `scope,metric,value,unit,status`. `observed_exact` là số đếm chính xác trong phạm vi ghi ở `scope`, kể cả prefix. `source_reported` ghi lại giá trị nguồn khai báo. `validation.json` ghi status, reason và chi tiết từng tệp. Khi chưa có dữ liệu, CSV chỉ có header.
- **SNAP** đếm dòng vật lý kiểm, cạnh hợp lệ theo schema, loop, cặp trùng, ID đỉnh xuất hiện ở đầu cuối và ID min/max. `prefix` tính cả các dòng header vào giới hạn của adapter. Số đỉnh/cạnh trong header được để riêng. Đếm trùng vô hướng kiểm cặp bất chấp thứ tự, còn bản có hướng kiểm cặp có thứ tự.
- **SNB** lưu inventory, section static/dynamic, tên bảng, cột, vai trò thực thể/quan hệ/thuộc tính theo header và quy mô kiểm trên mỗi bảng. `empty_field_rows` đếm dòng có ít nhất một trường rỗng. Đây là quan sát, chưa áp dụng quy tắc nullable. Update kiểm ba cột đầu và payload có mặt, thống kê opcode và số lần mốc sự kiện giảm trong đoạn đã kiểm. `total_physical_rows` là số dòng vật lý đo toàn member khi tính SHA-256. `declared_events` từ `updateStream.properties` có thể khác số dòng vật lý. Hash member dùng đối chiếu bản sao trong snapshot.
- **NewSP** lưu inventory theo G0/S/Q và phần khác, QC tiền tố G0/Q, kiểm syntax toàn G0 và mô phỏng replay theo thứ tự từng S. Label ratios chưa là báo cáo benchmark. Replay dừng ở record đầu tiên không thể áp dụng, kể cả vertex update chưa có hợp đồng replay. Hash trạng thái dùng khóa `u<TAB>v<TAB>label_or_absent<LF>` sắp theo đầu cuối cho các cặp được prefix của stream chạm tới.
- **Hình SNB** gồm SVG, PNG và metadata liên kết SHA-256 của `summary.csv`. Đếm mã thao tác trên phần đã kiểm, không ngoại suy và không cộng các bản stream sao chép. Cả run có thể được kiểm bằng `--verify` hoặc sao chép metadata đã kiểm bằng `--publish`.

## Gate C

| Tệp hoặc trường | Đơn vị / ý nghĩa |
| --- | --- |
| `datasets/*/C2.json` | `vertex_records` và `edge_records` là record. `endpoint_or_declared_vertices` đếm unique ID xuất hiện hoặc khai báo. `unique_endpoint_pairs` bỏ lặp theo khóa hướng của phạm vi chỉ số. `self_loop_records` đếm từng record |
| `degree` | In/out cho ordered endpoint scope, incidence hai đầu cho vô hướng. Loop vô hướng đóng góp hai incidences. Percentiles nearest-rank, median là trung vị bình thường, top 10 theo degree giảm và ID tăng khi bằng nhau |
| `density_unique_nonloop_pairs` | Tỷ lệ cặp không loop quan sát trên n(n−1) có hướng hoặc n(n−1)/2 vô hướng. SNB dùng nhiều miền quan hệ và để null |
| SNB C2 | ID nguồn 64-bit theo loại thực thể. Count theo relation table, `unresolved_endpoint_records` ghi riêng số dòng thiếu endpoint G₀. Bậc in/out theo vị trí header, không xác nhận phép chiếu directed/undirected. `source_record_unique_typed_relations` tính unique với đầy đủ loại endpoint và bảng quan hệ |
| SNB C3 | `event_ms_*` và `dependency_ms_*` là hai thời điểm do Datagen ghi, millisecond. `declared_minus_physical` là phép trừ hai phép đếm độc lập. Ops là thao tác giao dịch, `proposed_edge_counts_per_operation` là đề xuất graph dựa trên payload đã kiểm schema, không có projection output |
| NetFlow C3 | S độc lập, số thứ tự dòng bắt đầu 1. `tracked_final_state_sha256` hash trạng thái các cặp có cập nhật đã kiểm; `edge_count_trajectory` là suy ra từ count G₀ và delta thực sự replay qua watermark. Tỷ lệ insert/delete có mẫu số `e/-e` |
| NetFlow C4 | `query_id` theo đường dẫn member, `invalid_syntax_lines` theo dòng gốc. Cycle rank m−n+c, min-cut `edge_connectivity`, `e2_structural_k_max` = λ−1 cho Q hợp lệ. Cây liên thông acyclic; cyclic thưa khi 2m/n ≤3, dày khi >3. Legacy giữ header và có trạng thái unsupported |
| `compatibility/query_label_feasibility.csv` | Tần suất chữ ký hai nhãn đỉnh và nhãn cạnh phù hợp. Scope k=0; đây là điều kiện lọc cần, không đo nghiệm. Nhãn ngoài G₀ giữ nguyên trong inventory |
| `dataset_comparison/scores.json` | Điểm thành phần 0–5 hoặc null. Khoảng weighted score trên 100, độ phủ trọng số %, điều kiện bắt buộc, confidence và sensitivity |
| `checkpoints/*.json` | Trạng thái thực thi, chất lượng dữ liệu, reason, input/source/config/lock/dependency/output SHA-256, elapsed seconds và process peak RSS bytes. Peak RSS của case RapidFlow ghi KiB riêng |
| `figures/*.csv` | Giá trị dùng để vẽ, trong các cột có đơn vị hoặc tỷ lệ. Metadata ghi checksum bảng, run fingerprint và phạm vi |
