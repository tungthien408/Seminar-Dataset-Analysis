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
