# Seminar-Dataset-Analysis

Dự án EDA đồ thị phục vụ nghiên cứu Approximate Continuous Subgraph Matching với RapidFlow + Framework và RapidFlow-APX. Gate A đến Gate C đã được nghiệm thu trong phạm vi tương ứng. Project Lead chọn NetFlow NewSP cho thực nghiệm chính và tiếp tục tìm LiveJournal đã xử lý làm dataset thứ hai. LDBC SNB Interactive tạm dừng.

- [Báo cáo tải và hướng dẫn đưa raw lên Drive](DATASET_ACQUISITION_REPORT.md)
- [Quickstart dự thảo Gate B2 trên Colab CPU](GATE_B_QUICKSTART.md) và [đề xuất graph contract](docs/GATE_B_GRAPH_CONTRACT.md)
- [Quickstart lịch sử Gate A+ trên Colab CPU](COLAB_QUICKSTART.md) và [hướng dẫn chạy local](docs/EXECUTION_GUIDE.md)
- [Kiểm kê nguồn](docs/SOURCE_INVENTORY.md) và [registry](configs/datasets.json)
- [Hợp đồng E1/E2 đã kiểm tra](docs/ALGORITHM_CONTRACT.md)
- [Từ điển dữ liệu](docs/DATA_DICTIONARY.md) và [quyết định Gate A](docs/DECISIONS.md)
- [Notebook audit](notebooks/00_source_audit.ipynb) và [báo cáo bàn giao](HANDOFF_REPORT.md)

Chạy audit metadata hoặc kiểm thử bằng Python 3.13 từ root workspace:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
python scripts/audit_sources.py
```

Audit tạo `results/source_audit/<run_id>/` theo mặc định local. Đặt `WORK_ROOT`, `DATA_ROOT`, `OUTPUT_ROOT` khi cần chuyển vị trí. Dùng `python scripts/acquire_datasets.py` để tải hoặc kiểm lại cache B1. Dùng `--verify-only` khi dùng raw đã sao chép. Notebook 01–03 thuộc Gate B2, chờ duyệt riêng.

## Gate C · Colab CPU

Mở [Gate_C_Master.ipynb](notebooks/Gate_C_Master.ipynb) và làm theo [Gate C Quickstart](GATE_C_QUICKSTART.md). Cấu hình source pin và chọn **Run all** để chạy literature, graph EDA, streams, queries, compatibility/pilot và suitability report. Dùng raw Gate B1 trên Drive. Mỗi lượt xuất checkpoint có checksum, báo cáo offline, experimental design và ZIP. [Phạm vi Gate C](GATE_C_PLAN.md), [Handoff](HANDOFF_REPORT.md).

## Gate D1 · Khả năng phát sinh nghiệm trên NetFlow

Mở [Gate_D1_Master.ipynb](notebooks/Gate_D1_Master.ipynb) và làm theo [Gate D1 Quickstart](GATE_D1_QUICKSTART.md). Runner khóa Q NewSP trước khi chạy, kiểm kê độ phủ nhãn và giữ đầy đủ G₀ cùng luồng chèn 10.000 cập nhật. Đầu ra gồm trạng thái từng Q, bảng sự kiện, HTML, Markdown, hình và ZIP có SHA-256.

## Gate D2 · Chuẩn bị workload NetFlow

D2 tạo các đồ thị con cảm sinh lồng nhau, giữ thứ tự sáu stream độc lập, khóa Q gốc và kiểm miền k theo D-R. Mở [Gate_D2_Master.ipynb](notebooks/Gate_D2_Master.ipynb) trên Colab CPU và làm theo [Gate D2 Quickstart](GATE_D2_QUICKSTART.md). Hai ZIP riêng chứa workload và evidence. Pilot E2 có giới hạn thời gian, bộ nhớ và dung lượng file. Benchmark chính thức trên Kaggle CPU thuộc giai đoạn sau.

## Gate D3 · Benchmark hạ tầng Kaggle CPU

D3 dùng lại workload và provenance của D2, khóa chín experiment và chuẩn bị runner cặp E1/E2, checkpoint, resume và tổng hợp evidence. Xem [D3 Quickstart](GATE_D3_QUICKSTART.md), [Master Notebook](notebooks/Seminar_Benchmark_Master.ipynb) và [báo cáo tích hợp](GATE_D3_REPORT.md). D4 và benchmark chính thức chờ bàn giao engine và xác minh trên Kaggle.
