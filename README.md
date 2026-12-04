# Seminar-Dataset-Analysis

Dự án EDA đồ thị phục vụ nghiên cứu Approximate Continuous Subgraph Matching với RapidFlow + Framework và RapidFlow-APX. Gate A và Gate A+ đã được nghiệm thu. Workspace đang ở **Gate B1**, thu thập và xác minh tính toàn vẹn archive. Audit bao phủ LiveJournal, LDBC SNB Interactive và NetFlow ở cấp nguồn, provenance và hợp đồng đầu vào.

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
