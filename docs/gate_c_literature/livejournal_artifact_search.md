# Gate C · Truy tìm LiveJournal đã xử lý

Kiểm tra ngày 06/12/2026 theo giờ Việt Nam. Chỉ kiểm tra catalog, tài liệu và đường dẫn công khai.

| Phương án | Family | Phiên bản / tiền xử lý | Workload và truy cập |
| --- | --- | --- | --- |
| RapidFlow → artifact In-Depth Study → HKUST SharePoint | LiveJournal | Paper mô tả 30 nhãn đỉnh, một nhãn cạnh và stream lấy mẫu từ cạnh tĩnh. Exact file/seed/mapping chưa rõ | Gate B ghi HTTP 404, Gate C kiểm lại README và public link nhưng không mở được thư mục. Đây vẫn là ứng viên ưu tiên theo provenance |
| NewSP ICDE 2024 | LiveJournal | Paper báo cáo 4.847.571 đỉnh và 42.841.237 cạnh, 30/1 nhãn. Cùng family, chưa có checksum chứng minh cùng phiên bản hoặc phép gán nhãn | Paper mô tả 10.000 insertions lấy mẫu. README trỏ bản SNAP có hướng; chưa xác thực bộ G₀/S/Q LiveJournal hoàn chỉnh từ archive repo |
| CSM Experiments của Xiangyang Gou và cộng sự | LiveJournal | README chỉ định tên G₀/S và nhóm Q `size6/dense-query.txt`; G₀ có header số đỉnh. Protocol và format riêng | Repo dẫn Zenodo record `15743819`. Đường record public không truy cập được trong lần kiểm tra. Chưa biết bytes, checksum, quyền và tính tương đương |
| SNAP com-LiveJournal | LiveJournal | Phân phối thành phần liên thông lớn nhất vô hướng của SNAP | Có edge list G₀ tĩnh đã khóa SHA-256. File này không có nhãn hoặc update/Q |
| SNAP soc-LiveJournal1 | LiveJournal | Phân phối 4.847.571 đỉnh có hướng. Hiện là tham chiếu ngoài Gate C | Không dùng làm bản thay thế đồng nhất |

Nguồn tác giả và catalog [RapidFlow §6.1](https://shixuansun.github.io/files/VLDB2022_RapidFlow_Report.pdf#page=9), [artifact CSM](https://github.com/RapidsAtHKUST/ContinuousSubgraphMatching#datasets-and-querysets), [NewSP](https://github.com/hnuGraph/NewSP), [CSM-Experiments](https://github.com/XiangyangGouUNSW/CSM-Experiments#data-and-data-organization), [Zenodo public record](https://zenodo.org/records/15743819), [SNAP vô hướng](https://snap.stanford.edu/data/com-LiveJournal.html), [SNAP có hướng](https://snap.stanford.edu/data/soc-LiveJournal1.html).

Reviewer có thể xin tác giả catalog G₀/S/Q cùng checksum và tài liệu chuyển đổi. Nếu chỉ có mô tả từ paper, có thể đề xuất biến thể tái tạo riêng sau khi xác định raw snapshot, quy tắc giữ hướng/cặp lặp, distribution/seed nhãn, cách tách cạnh và Q. Gate C giữ tên và trạng thái riêng cho mọi biến thể.
