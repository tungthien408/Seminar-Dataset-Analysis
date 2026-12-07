# Gate D3 benchmark kit

Teammate chạy qua [Kaggle Master Notebook](notebooks/Seminar_Benchmark_Master.ipynb) và [Kaggle quickstart](docs/KAGGLE_QUICKSTART.md). Gate D3 dùng Gate D2 workload ZIP đã có. Benchmark kit và engine packages được thêm qua Add Input. Chạy `DRY_RUN` để xem plan. Khi đủ bàn giao và cấu hình khóa, chọn `PILOT_D4` hoặc experiment đã phê duyệt, rồi **Save Version → Save & Run All**.

## Local commands

```bash
python scripts/run_gate_d3.py run --mode DRY_RUN --experiment EXP02 \
  --workload /path/to/gate_d2_workload.zip --output results/gate-d3/dry-run

python scripts/run_gate_d3.py aggregate /path/to/evidence/*.zip \
  --output results/gate-d3/analysis-01

python scripts/run_gate_d3.py verify results/gate-d3/gate_d3_benchmark_kit.zip
```

Thêm `--experiment EXP03`, `EXP05` hoặc `EXP09` để chọn phân tích. Nếu CPU hoặc engine package khác, báo cáo evidence theo compatibility cohort. Bảng coverage ghi nhận reused slots và evidence thiếu. Output folder phải mới. Dùng `--no-figures` nếu môi trường thiếu Matplotlib.

Để tái tạo manifests sau khi Lead chốt config, chạy `python scripts/run_gate_d3.py prepare --workload /path/to/gate_d2_workload.zip` và tạo ZIP với `python scripts/package_gate_d3.py --output /path/to/new/gate_d3_benchmark_kit.zip`. Xem [báo cáo](GATE_D3_REPORT.md) và [thiết kế](docs/EXPERIMENTAL_DESIGN.md).
