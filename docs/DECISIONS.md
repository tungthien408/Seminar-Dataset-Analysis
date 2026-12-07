# Nhật ký quyết định — Gate A

| Điểm cần làm rõ | Cách xử lý phiên này | Trạng thái |
| --- | --- | --- |
| RESEARCH_PLAN và AGENTS mô tả cả thống kê đồ thị, replay, pilot và tái chạy, còn CODEX_FIRST_TASK giới hạn Gate A | Tạo audit 00, năm notebook khung và thao tác trên fixture nhỏ. Để lại EDA, sampling pilot hai phương pháp, charts và tái chạy pilot cho các gate tiếp theo | Phạm vi Gate A |
| AGENTS yêu cầu khóa hợp đồng parser/test, kế hoạch chỉ đưa giả định và repo thuật toán có nhiều nhánh | Đọc main để xác định phạm vi, dùng nhánh công khai QuangThang tại commit có cùng tree với RF69 để đọc parser/test E2 và kiểm tra khoảng trống tích hợp E1. Ghi riêng upstream RF, framework artifact và E1 thực | Kiểm tra tài liệu và code, E1 thực còn blocker |
| Paper báo cáo NetFlow 7 nhãn cạnh còn nhóm ghi NewSP 8 nhãn | Giữ ID nguồn riêng trong registry. Các số từ manifest nhóm được ghi là do nguồn báo cáo. Chưa chọn bản chính hay diễn giải là cùng workload | Chờ Gate B và nhóm duyệt |
| Kế hoạch liệt kê nhiều SF/serializer SNB, chưa chỉ định release/partition | Kiểm kê ba SF và một họ serializer cùng stream một partition để xác minh endpoint có giới hạn. Ghi riêng metadata SURF v1.0.0 | Giả định cho audit, chưa chọn cấu hình |
| Kế hoạch yêu cầu Python phù hợp Colab, runtime có thể đổi phiên bản | Chọn Python 3.13 làm mặc định, cho phép 3.12–3.14 trong metadata Gate A. Thư viện chuẩn cho audit và fixture, dependency notebook/lint tách nhóm dev. Mỗi run ghi Python thật. Phạm vi đã kiểm chứng nằm trong handoff | Quyết định làm nền, không khóa phiên bản của Colab |
| AGENTS yêu cầu xác minh trước khi ghi checkpoint, plan yêu cầu kiểm tra bản sao bền vững | Ghi manifest thành công sau checksum VM. Publish là thao tác riêng sau khi người dùng cung cấp đích. Đánh dấu bản sao hoàn tất bằng manifest sau khi kiểm tra checksum tại đích. Audit có thể chạy lại bằng run ID mới | Triển khai cho audit. Resume EDA để gate sau |
| Repo có bốn tài liệu chưa tracked và yêu cầu không commit/push | Hướng dẫn Colab hỗ trợ tải source snapshot hiện tại do người dùng chọn, ngoài luồng checkout commit đã có nội dung Gate A | Đã ghi hướng dẫn |
| VISUALIZATION_GUIDELINES yêu cầu dữ liệu thật cho hình và cho phép Diagram Design tùy chọn | Gate A chỉ hiển thị bảng trạng thái. Hình, theme và QA trực quan chờ dữ liệu ở gate sau | Không có hình Gate A |

Các mục cần phê duyệt ở Gate B gồm bản phân phối được phép dùng, hợp đồng projection/nhãn/ID, chuyển cập nhật và đúng phiên bản E1/E2. Các fixture trong phiên này chỉ xác nhận code nền.

## Gate B

| Quyết định | Căn cứ và phạm vi |
| --- | --- |
| Chọn SF0.1 và một partition làm lượt kiểm nhỏ | GET R2 thành công và hai archive khớp metadata byte/MD5 SURF Datagen v1.0.0. Chưa duyệt nguồn chính hoặc quy mô benchmark |
| SNAP và NewSP cần raw được cấp quyền | Tài liệu hiện có xác nhận link công khai và provenance một phần. Chưa có điều khoản sử dụng đúng tệp hoặc bản raw được nhóm cấp quyền cho lần chạy Gate B |
| Đếm chính xác trong tiền tố | Giữ thứ tự nguồn, ghi số dòng kiểm và scope theo tệp. Tiền tố là giới hạn QC, chưa chọn làm phương pháp sampling. Với SNB, đếm toàn member chỉ cho số dòng vật lý và hash đối chiếu bản sao |
| So sánh metadata stream riêng | Hai member update của snapshot trùng hash với gói stream. Khai báo `num_events` và số dòng vật lý được ghi riêng, chờ review nguyên nhân chênh lệch |
| Tiếp tục sau phiên Colab bằng cache raw đã kiểm | Cần kiểm SHA-256 trước mỗi lượt. Mỗi lượt ghi run ID mới, manifest và kết quả cũ giữ nguyên. Không khôi phục trạng thái parser đang đọc dở |
| Bảo toàn notebook Gate A+ | Hai commit Colab lưu output vào 00. Giữ nguyên 00 ở HEAD làm bằng chứng, dùng bản source tại commit `fd13eb8` để tái tạo Gate A+. Gate B chỉ lint và thực thi source 01–03 theo phạm vi riêng |

## Tách Gate B thành B1 và B2

Người dùng duyệt Gate B1 cho đúng bốn tệp có tên trong registry và đánh dấu `b1_acquisition`. Việc chưa tìm thấy giấy phép riêng không tự động chặn GET với hai bản SNAP vô hướng và NewSP công bố công khai trong phạm vi nghiên cứu đã duyệt. Giữ trạng thái điều khoản tường minh, ghi nguồn và kiểm tra hạn chế được công bố. Phạm vi này áp dụng cho CLI thu thập B1. Driver validation và điều kiện đọc dữ liệu của B2 chờ phê duyệt riêng.

## Gate C · 06/12/2026

| Quyết định | Phạm vi |
| --- | --- |
| Thực thi C1–C6 trong cùng notebook | Phê duyệt của Project Lead thay cho cổng xác nhận từng cell. Nghiệm thu cần ZIP từ Colab |
| Dùng đúng bốn archive B1/B2 đã khóa | RapidFlow LiveJournal tiếp tục ưu tiên tìm kiếm. SNAP tĩnh dùng làm dự phòng và có provenance riêng |
| Độ bậc theo bản ghi, density theo cặp không loop | Giữ record trùng và loop trong QC. SNB giữ incidence theo thứ tự cột, density tổng ghi không áp dụng. Hoãn components/k-core/triangles |
| Chấp nhận whitespace cuối query NewSP | Không sửa raw. Giữ lỗi dòng trống bên trong và dòng sai định dạng theo vị trí gốc. Legacy khác schema và các nhãn ngoài domain có hồ sơ riêng |
| SNB xác minh wire, giữ riêng stream | `num_events` đếm trước filter theo Datagen v1.0.0. Chưa chứng minh chính xác nguyên nhân từng dòng chênh lệch. Merge/projection/transaction semantics chờ duyệt |
| Pilot exact k=0 | Giữ G₀ đầy đủ, prefix S chèn và chọn Q theo cấu trúc/kích thước trước chạy. E1 tích hợp và E2 full-G₀ chưa xác minh. Chưa chốt sample graph dùng cho benchmark |
| Rubric 25/25/20/15/10/5 | Điểm thiếu bằng chứng thành khoảng. Sensitivity giữ trọng số, cố định một tiêu chí thành 3 cho mọi ứng viên, rồi so lại khoảng |
| Khóa dependency và resume | NumPy đã có trong lock qua Matplotlib, nay khai báo trực tiếp cùng phiên bản. Kiểm lại SHA raw lúc resume, giữ attempt mới và xây lại báo cáo |

## Gate D1 · 06/12/2026

| Quyết định | Phạm vi |
| --- | --- |
| NetFlow NewSP là dataset chính | Quyết định Project Lead. Tiếp tục tìm LiveJournal đã xử lý, tạm dừng SNB |
| Chọn Q trước khi chạy | Lấy 10 Q cho mỗi nhãn cạnh 0, 1, 2. Cân bằng theo cả số đỉnh, cạnh, loại cấu trúc và min-cut, dùng seed 42 để xếp trong tầng. Giữ khác biệt cấu trúc chi tiết và nhãn đỉnh khi diễn giải |
| Khảo sát hai mức k | RapidFlow nguyên bản báo số exact, E2 RF69 báo sự kiện ngưỡng approximate. Chênh lệch ENTERED chỉ tính trên cặp hoàn tất ở luồng chèn và Q thỏa k=1. Phạm vi đối chiếu E1/oracle toàn NetFlow còn mở |
| D1.4 theo điều kiện tài nguyên | Tắt mặc định, dùng Q đã khóa khi bật và replay Ndeletion50 từ G₀ nguyên bản |
| Colab CPU cho matching | Local kiểm raw, fixture và native nhỏ. Manifest phân biệt case chưa chạy, timeout, failed, ngoài miền và lượt hoàn tất với 0 sự kiện |
| Giữ notebook nghiệm thu Gate C | Test cấu trúc kiểm source của notebook đã có output nghiệm thu. Kiểm định Gate D1 tiếp tục yêu cầu notebook source không có output |

## Gate D2 · Quy tắc chuẩn bị workload

- Dùng NetFlow NewSP từ Gate B1. G₀ xuất dưới dạng đồ thị con cảm sinh, ID và nhãn gốc. Năm tập đỉnh dùng prefix của cùng một thứ tự. Mỗi stream được lọc theo cả hai endpoint và bắt đầu lại từ cùng G₀. Việc chọn full-retained hoặc prefix chung được hoãn đến D3.
- Screening seed 42 ở XS/S với uniform, BFS, random walk và update-aware. Mọi candidate chạy cùng giới hạn tài nguyên. Xếp hạng theo số cặp size/stream giữ ít nhất 25 update, rồi TV nhãn cạnh, TV bậc và mức giữ update. Seed phụ chỉ kiểm độ nhạy. Update-aware dùng thông tin stream để chọn đỉnh nên các chỉ số trên mẫu mang điều kiện workload.
- Tái sử dụng Q NewSP, khóa danh sách theo hash, loại lặp bằng kiểm đẳng cấu chính xác có nhãn và lấy luân phiên nhóm nhãn, tầng cấu trúc. Giữ nguyên bytes và identity của Q được chọn. Q×k hợp lệ khi `0 ≤ k < λ(Q)`. So sánh giữa các k dùng giao của các tập Q đủ điều kiện.
- Pilot dùng E2 tại RF69 đã ghim. Native IF-4 yêu cầu không gian địa chỉ không giới hạn. Runner dùng shared IF-3 với giới hạn ngoài tiến trình, prefix và dung lượng file. Evidence NetFlow ghi sự kiện engine báo cáo; đối chiếu tuple chính xác chạy trên fixture. Tích hợp E1 thật và xác nhận Colab vẫn cần evidence riêng.

## Gate D3 · 07/12/2026

- Giữ mẫu D2 và namespace NewSP. Với controlled experiments, dùng đúng 1.000 update đầu từ XS, kiểm replay trên cả năm đồ thị và ghi chỉ số nguồn. Giữ luồng native riêng cho stress. Dùng CORE12 mặc định, mở APX35 bằng config sau quyết định D4. Định nghĩa sparse theo density < 0,5 và tie-break độ phủ theo độ hiếm rồi SHA-256 seed 42. Symmetry chưa có trong metadata D2.
- Pilot chọn một stream cho mỗi Q × k bằng vị trí query trong thứ tự seed cộng k. Sáu case graph lớn thuộc plan ứng viên và tắt mặc định. Canonical owner ưu tiên EXP01, EXP02, EXP04, EXP06, EXP07, EXP08.
- Chuyển mục tiêu benchmark sang Kaggle CPU theo phê duyệt của Lead cho D3/D4. D3 dùng supervisor lấy mẫu RSS toàn process tree, ghi khoảng lấy mẫu và kiểm tra tài nguyên. D4 vẫn phải xác minh cách enforce trên Kaggle và chốt policy.
- Checkpoint chạy ở luồng xuất riêng để tiếp tục giám sát engine. Resume ưu tiên giữ cặp trong cùng phiên và giữ lịch sử cặp dở. Lượt bị gián đoạn bởi phiên giữ trạng thái riêng. Aggregation chỉ tính speedup từ hai lượt đầy đủ cùng phiên, cùng điều kiện đo và có parity. Các môi trường khác nhau có báo cáo coverage riêng.
- Intake thực yêu cầu engine package được owner xác minh, có IF-4/IF-5 verifier cho NetFlow, và pin riêng. Fixture IF-5 hiện tại chưa đủ để mở official. Quyết định cấu hình và điều kiện mở cổng lưu ở [báo cáo D3](../GATE_D3_REPORT.md).

## Gate D3 · Handoff ứng viên E2 C1

- Dùng RF65 nguyên bản từ RF69-R1, release `E2_C1_DM_B_LEGACY`. Config và freeze vẫn theo hồ sơ owner. Adapter truyền raw G₀, Q và S từ D2, dùng native IF-4 bound và kiểm hoạt động DM-B theo native receipt.
- ZIP D2 đính kèm thuộc run `20261207T003204Z-cc6bfe0276b3` và bị đối chiếu pin D3 từ chối. Dùng bản có sẵn của run `20261207T003117Z-4d3eb9eb6724`, trùng SHA-256 và inventory của D3.
- `d3-netflow-v1` mở rộng khâu đối chiếu case IF-4/5 bằng đăng ký được tạo từ plan và workload đã ghim. Byte hashes, semantic binding, tọa độ Q, thứ tự S và receipt đều tham gia kiểm tra. Đăng ký ứng viên chờ Quang Thắng và Lead duyệt để cấp pin.
- Tách hàm staging hiện có của D3 để harness E2 dùng cùng đường thực thi với runner. Phạm vi kiểm local là tám case NetFlow XS/S, mỗi case 100 update. Legacy fixtures và qualification RF65/RF69 được kiểm riêng. Qualification local dùng Linux `wait4` ghi RSS do máy thiếu GNU `/usr/bin/time`.
- Phê duyệt pin, real E1, xác minh Kaggle và đánh giá fallback nằm ở bước review và D4. Thiết kế workload, thứ tự cặp, phép đo và chính sách tài nguyên dùng cấu hình D3 đã duyệt.

## Gate D3 · Bàn giao Master Notebook và kit cho nhóm

- Master dùng một Configuration Cell với lựa chọn lưu được qua Save & Run All. Bốn mode giữ nguyên. E2 smoke trên host đích dùng cell tạm ở ngoài Master và candidate manifest pin được chỉ định.
- Pilot chẩn đoán E1 hoặc E2 dùng tập slot nguyên gốc của engine được chọn trong PILOT_D4. Runner giữ order trong cặp để tương thích IF-5. ZIP và resume lock ghi scope một engine. Aggregation cặp từ chối loại evidence này. D4 theo cặp và official giữ nguyên workload, số lần lặp, admission và policy.
