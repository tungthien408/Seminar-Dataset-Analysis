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
