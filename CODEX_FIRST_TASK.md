# First Codex task — Gate A only

Đọc AGENTS.md, RESEARCH_PLAN.md và VISUALIZATION_GUIDELINES.md ở root. Thực hiện Gate A (audit nguồn và dựng nền dự án), chưa chạy khảo sát toàn bộ.

- Kiểm tra workspace, tạo skeleton repo, README, dependency lock và config theo đặc tả. Chuẩn bị bootstrap Colab CPU, hướng dẫn kết nối Google Drive thủ công và lưu checkpoint, không yêu cầu GPU.
- Xác minh chính xác nguồn LiveJournal, SNB Interactive, NetFlow; ưu tiên artifact RapidFlow; ghi URL, file/phiên bản, schema, giấy phép, kích thước, access status, điều chưa xác minh. Kiểm tra read-only parser/test E1/E2 nếu có quyền truy cập repo; ghi commit và contract, không suy đoán. Không tải dataset lớn.
- Viết notebook 00_source_audit.ipynb, fixture nhỏ và unit tests cho thành phần đã triển khai; các notebook khác chỉ scaffold nếu chưa có dữ liệu. Chạy smoke tests local nếu môi trường cho phép. Ghi chính xác lệnh, kết quả và blockers.
- Không tự thay đổi hướng nghiên cứu, không chọn dataset chính, không tự push, không sửa repo thuật toán, không bịa kết quả hoặc nói đã chạy Colab khi chưa chạy.
- Cuối task, báo cáo: file tạo/sửa; nguồn nào xác minh được; test thực chạy; giả định/blocker; cách mở/chạy notebook audit trên Colab; đề xuất Gate B. Dừng trước khi tải dữ liệu lớn hoặc thực hiện full EDA.
