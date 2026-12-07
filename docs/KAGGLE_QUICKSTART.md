# Kaggle CPU quickstart

1. Add Input cho D2 workload ZIP, benchmark kit và thư mục engine đã được bàn giao. Dùng Kaggle Dataset riêng theo quyền dữ liệu của nhóm. Kiểm tra SHA-256 qua kênh bàn giao. D2 workload ZIP giữ riêng với kit.
2. Mở `notebooks/Seminar_Benchmark_Master.ipynb`. Giữ CPU. Trong ô cấu hình, điền đường dẫn bốn đầu vào. Chọn `MODE` và `EXPERIMENT_ID`. Dùng `DRY_RUN` để kiểm tra kế hoạch và blocker.
3. Để tiếp tục phiên cũ, thêm checkpoint hợp lệ bằng Add Input rồi điền `RESUME_CHECKPOINT`. Phiên mới kiểm tra lock và giữ lịch sử các lượt cũ.
4. Chọn **Save Version → Save & Run All**. Xem trạng thái phiên và tải checkpoint/evidence ZIP cùng sidecar trong **Notebook Output**. Nếu còn pending, dùng checkpoint latest hoặc checkpoint 11 h khi latest chưa được xuất.
5. Với `ANALYSIS`, trỏ `EVIDENCE_ROOT` tới ZIP/thư mục chứa evidence, chọn EXP03, EXP05 hoặc EXP09 rồi chạy lại notebook. Dùng ghi nhận coverage để xác định dữ liệu đang thiếu.

Kiểm tra phiên bản Python và Matplotlib của phiên Kaggle trong D4. Runner execution, verification, dry-run và aggregation `--no-figures` dùng thư viện chuẩn Python. Nếu cần dựng môi trường phân tích đã khóa, dùng `uv sync --locked` từ source và ghi phiên bản của môi trường thực. Notebook có trạng thái PREPARED_NOT_RUN trên Kaggle. [Tài liệu Kaggle Notebooks](https://www.kaggle.com/docs/notebooks)
