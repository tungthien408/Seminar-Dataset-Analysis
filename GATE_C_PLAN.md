# Gate C · Khảo sát khả năng dùng dataset

Project Lead đã phê duyệt triển khai C1–C6 cùng đợt. Google Colab CPU là môi trường nghiệm thu. Gate D quyết định dataset chính và semantics benchmark.

| Stage | Câu hỏi nghiên cứu | Đầu ra |
| --- | --- | --- |
| C1 | Tác giả dùng biến thể nào, Q/S được sinh ra sao? | Hồ sơ nguồn, evidence theo claim, truy tìm LiveJournal đã xử lý |
| C2 | Quy mô, bậc, nhãn và hub ảnh hưởng lọc candidate ra sao? | Graph profiles, phân bố bậc và labels, bảng bất thường theo đúng phạm vi |
| C3 | Có thể replay S theo hợp đồng nào? | Sáu replay độc lập NetFlow; hai file wire SNB, checksum bản sao và số đếm metadata |
| C4 | Q có cấu trúc, nhãn và mức k nào? | Danh mục toàn ZIP NetFlow, legacy riêng, min-cut, đối chiếu chữ ký nhãn |
| C5 | Dữ liệu có thể cấp cho engine nào trong giới hạn runtime? | Ma trận contract, RapidFlow k=0 smoke nếu CMake/C++ khả dụng, blocker E1/E2, quyết định sampling |
| C6 | Căn cứ nào đủ để đề xuất ở Gate D? | Rubric 0–5 đã định nghĩa trước, khoảng điểm, độ phủ và sensitivity, HTML/Markdown/ZIP |

## Phạm vi dữ liệu và tài nguyên

Đọc bốn archive có SHA-256 ghim từ Gate B. Không tải dataset trong runner. SNAP vô hướng chỉ có edge list. NetFlow dùng source ordering với parser NewSP và định danh cặp vô hướng theo hợp đồng. SNB dùng ID ghép và giữ riêng loại quan hệ, hướng cột, payload và timestamps. Để phép chiếu, hợp nhất stream SNB, xử lý transaction và việc gán nhãn LiveJournal ở trạng thái đề xuất.

Gate C dùng NumPy dạng số nguyên nén cho các cặp G₀, đọc archive theo luồng và chạy worker tuần tự theo dataset/stage. Đồ thị không được dựng thành Python adjacency tổng quát. Giới hạn mặc định 4 GiB address space, tối đa 15 phút/stage và giữ dự trữ 512 MiB đĩa. Component, k-core và triangle toàn đồ thị được hoãn. Prefix theo thứ tự là QC chính xác trong phạm vi đã đọc, không ngoại suy. NetFlow pilot ưu tiên G₀ đầy đủ và 100 update đầu của S chèn với tối đa ba Q xác định theo loại/kích thước, sau khi kiểm nhãn và replay.

Một attempt có run ID mới. Có thể dùng lại checkpoint C1–C4 đủ điều kiện. Đầu ra C5/C6 được tổng hợp lại cho attempt hiện tại và ghi riêng phần đã reuse. Checkpoint lỗi hoặc thiếu không ngăn các stage độc lập. Mỗi hình có CSV, metadata, PNG 300 dpi và SVG. Báo cáo chỉ xem dataset đạt đủ điều kiện bắt buộc mới có thể ghi READY. Kế hoạch [rubric](docs/gate_c_literature/rubric.json), [hợp đồng](docs/ALGORITHM_CONTRACT.md), [quickstart](GATE_C_QUICKSTART.md).
