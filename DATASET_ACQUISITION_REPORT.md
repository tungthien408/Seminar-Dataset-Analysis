# Gate B1 · Báo cáo thu thập dataset

Gate B1 chỉ lấy các archive được duyệt, kiểm toàn vẹn và ghi nguồn gốc. Hai archive LDBC SNB đã tồn tại trong cache local từ lượt trước. Chúng được kiểm lại và giữ nguyên metadata tải ban đầu.

## Kết quả thực tế

**Đủ 4/4 archive trên máy local.** Tổng dung lượng nén **191,190,167 byte** (~182,3 MiB). Kích thước dưới đây dùng dấu phẩy để nhóm hàng nghìn. [Manifest nguồn gốc, timestamp UTC và SHA-256 đầy đủ](configs/dataset_acquisition_manifest.json).

| Archive | Byte | Thu nhận | Kiểm toàn vẹn đã pass |
| --- | ---: | --- | --- |
| `data/raw/livejournal_snap_undirected/com-lj.ungraph.txt.gz` | 124,262,769 | Tải trong Gate B1 | CRC và kích thước gzip |
| `data/raw/snb_interactive_v1/social_network-sf0.1-CsvBasic-StringDateFormatter.tar.zst` | 19,106,507 | Tái sử dụng từ lượt trước | Luồng Zstandard, cấu trúc tar, SHA-256 và MD5 SURF/CWI |
| `data/raw/snb_interactive_v1/social_network-sf0.1-numpart-1.tar.zst` | 6,261,392 | Tái sử dụng từ lượt trước | Luồng Zstandard, cấu trúc tar, SHA-256 và MD5 SURF/CWI |
| `data/raw/netflow_newsp/netflow.zip` | 41,559,499 | Tải trong Gate B1 | CRC mọi thành viên ZIP và SHA-256 G0/S đã công bố |

Tệp NetFlow khớp SHA-256 ZIP do nhóm công bố. Hai gói SNB khớp SHA-256 đã đo ở lượt trước và MD5 độc lập của SURF/CWI. SNAP không có SHA-256 của nhà cung cấp trong tài liệu đã kiểm. SHA-256 tự đo mới được ghim trong registry để các lần tải sau có thể đối chiếu.

GET SNAP đầu tiên hết thời gian ở 119.422.976 byte. Đã tiếp tục từ đúng byte đó bằng HTTP Range trên cùng URL. Máy chủ trả **206** và file hoàn chỉnh qua kiểm kích thước, gzip CRC và SHA-256. Timeout mặc định của công cụ được tăng lên 900 giây để hỗ trợ các lượt tải mới. NetFlow tải hoàn chỉnh bằng GET 200.

Drive chưa được thao tác trong phiên. Tất cả archive và receipt nằm dưới thư mục `data/raw/` bị Git bỏ qua. B1 dừng sau xác minh container. Gate B2 chờ duyệt, nên phiên này chưa chạy parser/schema trên raw, EDA toàn bộ, sampling hoặc benchmark.

## Điều khoản và phạm vi sử dụng

- **LiveJournal SNAP vô hướng.** Stanford SNAP công bố trực tiếp archive cùng tài liệu trích dẫn. Chưa tìm thấy giấy phép riêng cho đúng archive. Ghi nhận là bản công khai phục vụ nghiên cứu và giữ nguồn khi sử dụng trong seminar. [Trang nguồn và trích dẫn của SNAP](https://snap.stanford.edu/data/com-LiveJournal.html).
- **NetFlow NewSP.** Lấy trực tiếp archive tác giả công bố tại commit đã ghim. Chưa tìm thấy giấy phép riêng cho graph dẫn xuất. Giữ bản làm việc trong phạm vi seminar. Quy định truy cập các trace CAIDA gốc vẫn áp dụng cho các trace đó. [Repo tác giả](https://github.com/hnuGraph/NewSP), [CAIDA 2013](https://www-old.caida.org/data/passive/passive_2013_dataset.xml).
- **LDBC SNB Interactive v1 SF0.1.** Bản Datagen 1.0.0 đã đối chiếu kích thước và MD5 từ SURF/CWI. Ghi nguồn GDC và tuân thủ quy định về cách gọi kết quả. [LDBC Dataset License](https://ldbcouncil.org/licensing/ldbc-data-set-license.txt), [chính sách GDC](https://ldbcouncil.org/benchmarks/fair-use-policies/).

Từ lần kiểm Gate B trước, `updateStream.properties` khai báo `num_events = 321484`, còn hai tệp stream có 287.330 dòng vật lý. Hai số có nguồn và cách đếm riêng. Chênh lệch này chưa chứng minh dữ liệu bị thiếu. Cả hai archive SNB được giữ nguyên cho B2.

## Tải hoặc xác minh lại từ local

Từ root repo, dùng Python 3.12–3.14 và các công cụ `curl`, `gzip`, `tar`, `zstd` trên PATH. Script dùng thư viện chuẩn, không cần cài thêm dependency Python.

```bash
python scripts/acquire_datasets.py
python scripts/acquire_datasets.py --verify-only
```

Lệnh đầu dùng HTTPS GET khi tệp còn thiếu và kiểm file hiện hữu trước khi tái sử dụng. Tệp tải đi qua file tạm và được đưa vào vị trí raw bằng thao tác không ghi đè. Nếu raw hiện hữu sai kích thước/checksum, script ghi lỗi. Có thể dùng `DATA_ROOT` khác để tải lại vào thư mục mới trong khi giữ file cần điều tra. Mỗi lần chạy ghi manifest mới dưới `results/dataset_acquisition/`. Dùng `--manifest <file-json-mới>` để chọn đích. Kiểm toàn vẹn ở cấp container, qua CRC/stream và đọc cấu trúc tar, không bung archive ra disk.

## Đưa raw lên Google Drive cho phiên Colab sau

1. Tạo thư mục riêng đã được phép lưu dữ liệu, ví dụ `My Drive/Seminar-Dataset-Analysis/gate-b1/data`. Trong thư mục này, tạo `raw` và giữ đúng ba thư mục con trong manifest. Chỉ tải bốn archive và các file `.acquisition.json` đi kèm qua giao diện Google Drive. Lưu một bản manifest cùng thư mục `data` hoặc thư mục hồ sơ riêng.
2. Khi tiếp tục trên Colab CPU, đưa source repo lên VM như hướng dẫn A+. Mount Drive thủ công và sao chép thư mục raw sang VM. Đổi đường dẫn trong cell nếu đã đặt thư mục ở vị trí khác.

```python
import os
import shutil
import subprocess
import sys
from pathlib import Path

from google.colab import drive

drive.mount("/content/drive")
repo = Path("/content/Seminar-Dataset-Analysis")
drive_raw = Path("/content/drive/MyDrive/Seminar-Dataset-Analysis/gate-b1/data/raw")
vm_data = Path("/content/seminar_eda/gate_b1/data")
shutil.copytree(drive_raw, vm_data / "raw")
env = {**os.environ, "DATA_ROOT": str(vm_data),
       "WORK_ROOT": str(vm_data.parent), "OUTPUT_ROOT": str(vm_data.parent / "results")}
subprocess.run([sys.executable, str(repo / "scripts/acquire_datasets.py"), "--verify-only"],
               env=env, check=True)
```

`copytree` yêu cầu đích mới để tránh ghi đè. Nếu Colab đã có raw ở đó, chạy riêng lệnh `--verify-only` với cùng biến môi trường. Kiểm `zstd`, `gzip` và `tar` trên runtime trước khi so checksum. Dùng Drive riêng tư và chỉ chia sẻ theo điều khoản áp dụng. Không cần công khai link raw.
