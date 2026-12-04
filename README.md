# Seminar-Dataset-Analysis

Dự án EDA đồ thị phục vụ nghiên cứu Approximate Continuous Subgraph Matching với RapidFlow + Framework và RapidFlow-APX. Workspace đang kiểm chứng **Gate A+** sau khi bàn giao Gate A. Audit bao phủ LiveJournal, LDBC SNB Interactive và NetFlow ở cấp nguồn, provenance và hợp đồng đầu vào.

- [Quickstart Gate A+ trên Colab CPU](COLAB_QUICKSTART.md) và [hướng dẫn chạy local](docs/EXECUTION_GUIDE.md)
- [Kiểm kê nguồn](docs/SOURCE_INVENTORY.md) và [registry](configs/datasets.json)
- [Hợp đồng E1/E2 đã kiểm tra](docs/ALGORITHM_CONTRACT.md)
- [Từ điển dữ liệu](docs/DATA_DICTIONARY.md) và [quyết định Gate A](docs/DECISIONS.md)
- [Notebook audit](notebooks/00_source_audit.ipynb) và [báo cáo bàn giao](HANDOFF_REPORT.md)

Chạy audit metadata hoặc kiểm thử bằng Python 3.13 từ root workspace:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
python scripts/audit_sources.py
```

Audit tạo `results/source_audit/<run_id>/` theo mặc định local. Đặt `WORK_ROOT`, `DATA_ROOT`, `OUTPUT_ROOT` khi cần chuyển vị trí. Adapter dữ liệu thực đang `BLOCKED` chờ điều kiện ghi trong registry. Notebook 01–05 ở trạng thái `NOT RUN`. Gate B cần phê duyệt nguồn và phép biến đổi trước khi đọc dữ liệu thực.
