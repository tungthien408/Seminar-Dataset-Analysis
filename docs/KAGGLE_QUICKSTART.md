# Kaggle CPU quickstart

1. Gắn Benchmark Kit ZIP và sidecar, D2 workload ZIP và các engine roots cần dùng qua **Add Input**. Giữ Dataset private theo quyền chia sẻ của nhóm. `ANALYSIS` chỉ cần kit và evidence ZIP cặp.
2. Trong [Master Notebook](../notebooks/Seminar_Benchmark_Master.ipynb), chỉnh ô **Configuration**. Điền đường dẫn mount thực tế hoặc đường dẫn file. Engine root trỏ đến thư mục có manifest đã giải nén. Đặt `KAGGLE_ACCOUNT` cho lượt E2 thật. Bắt đầu với `MODE="DRY_RUN"` và xem blocker trong output.
3. Chọn **Save Version → Save & Run All**. Tải evidence hoặc analysis ZIP và sidecar trong **Notebook Output**. Khi phiên còn pending, gắn checkpoint latest hoặc checkpoint 11 h còn hợp lệ rồi điền `RESUME_CHECKPOINT` cùng engine selection và kit khớp execution lock. Thay phiên bản runner phải đối chiếu lại compatibility. [Checkpoint protocol](CHECKPOINT_RESUME_PROTOCOL.md)

Dùng `ENGINE="BOTH"` cho pilot D4 theo cặp và official. Dùng `E1` hoặc `E2` với `PILOT_D4` để chẩn đoán một engine đã ghim. Chọn `ANALYSIS` với EXP03, EXP05, EXP09 hoặc experiment nguồn và archive cặp tương thích. Nếu thiếu Matplotlib, đặt `ANALYSIS_FIGURES=False` để giữ các bảng. Runner, preflight và harness E2 dùng thư viện chuẩn Python. [Điều kiện admission và E1 handoff](../TEAM_HANDOFF.md), [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks)
