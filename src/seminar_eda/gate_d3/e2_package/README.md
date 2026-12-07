# E2 C1 cho Gate D3

Package ứng viên chờ Quang Thắng và Lead review. Dùng RF65 Linux x86-64, release `E2_C1_DM_B_LEGACY`. Cây Git và SHA-256 của binary, mã Python, IF-4/IF-5 và đăng ký case nằm trong `engine_manifest.json`. Gói dùng thư viện chuẩn Python và thư viện hệ thống động của RF65.

D3 xác minh pin được gửi qua kênh review, sao chép các file được ghim rồi cấp quyền chạy cho binary. `launcher.py` gọi RF65 bằng raw G₀, Q, S và k với native IF-4 binding. `check_report.py` kiểm IF-4 theo request và registration. `verifier.py` đối chiếu native stdout, receipt, báo cáo đầy đủ và IF-5 trước khi ghi observation. Hai script D3 nhận đúng một đối số theo hợp đồng của runner. Mỗi lượt cần một thư mục attempt riêng.

Trên Kaggle, đặt `SEMINAR_KAGGLE_ACCOUNT` thành tên tài khoản được khai báo cho IF-5. Local dùng giá trị `local-cpu`. Receipt dựa trên supervisor và quyền truy cập độc quyền của thư mục attempt. Quang Thắng và Lead cần duyệt bản đăng ký NetFlow cùng pin package trước khi nhập pin vào kit.
