# Đề xuất graph contract sau kiểm tra Gate B

Các phương án bên dưới để reviewer phê duyệt. Code Gate B chỉ đọc bản phân phối, kiểm chất lượng trong phạm vi ghi rõ và giữ raw nguyên trạng. `configs/pilot.json` tiếp tục là đề xuất.

## LiveJournal

- **RapidFlow** giữ ưu tiên theo kế hoạch nếu có bản được cấp quyền. Cần đối chiếu G0, nhãn và nguồn gốc của stream do paper tạo trước khi dùng. Liên kết HKUST vẫn trả 404 trong lần GET Gate B. [RapidFlow §6.1](https://shixuansun.github.io/files/VLDB2022_RapidFlow_Report.pdf), [artifact CSM](https://github.com/RapidsAtHKUST/ContinuousSubgraphMatching#datasets-and-querysets).
- **SNAP có hướng** giữ hướng và ID nguồn. Chuẩn hóa kỹ thuật đề xuất là mã dense đi kèm bảng ánh xạ không mất thông tin. Đếm loop, dòng lỗi và cặp trùng theo thứ tự đầu-cuối trước khi đề xuất giữ, loại hoặc sửa. File danh sách cạnh không cung cấp đầy đủ đỉnh cô lập, nhãn hay thời gian. [SNAP soc-LiveJournal1](https://snap.stanford.edu/data/soc-LiveJournal1.html).
- **SNAP vô hướng** là bản phân phối thành phần liên thông lớn nhất theo nguồn. Có thể dùng làm biến thể vô hướng sẵn có với quyền sử dụng được xác nhận. Chỉ chuẩn hóa thứ tự hai endpoint khi ghi khóa vô hướng của chính biến thể này. Các tệp community phụ cần quyết định riêng trước khi ánh xạ thành nhãn. [SNAP com-LiveJournal](https://snap.stanford.edu/data/com-LiveJournal.html).
- **Cần duyệt** quyền sử dụng từng tệp SNAP, chọn bản để khảo sát tiếp và quy tắc trùng/loop. Nếu nhóm cần projection từ bản có hướng, cần chính sách cho cạnh một chiều so với cạnh tương hỗ, multiplicity và đỉnh bị ảnh hưởng. Stream tổng hợp và nhãn tổng hợp cần biến thể riêng cùng seed, nằm ngoài Gate B.

## LDBC SNB Interactive v1

- **Giữ graph dị thể có thuộc tính.** Đề xuất ID ghép `(loại thực thể, ID nguồn)`. Giữ tên quan hệ, thứ tự endpoint theo bảng nguồn, bảng thuộc tính rời và dữ liệu phân loại nội tại như Place/Organisation. Các cột ngày và chuỗi giữ thông tin định dạng nguồn. Kiểm tra nullable theo từng cột sau khi đối chiếu đặc tả. [Đặc tả SNB, phụ lục dữ liệu](https://ldbcouncil.org/ldbc_snb_docs/ldbc-snb-specification.pdf#page=158).
- **Tách G0 khỏi stream thao tác.** Đề xuất lấy snapshot bulk, cùng cặp stream person/forum của một partition. Giữ file, thứ tự ở file, mốc sự kiện và mốc phụ thuộc riêng. Mốc ở đây do generator tạo. So sánh checksum để phát hiện cùng member nằm trong hai gói trước khi gọi là hai nguồn update.
- **Cần duyệt** nguyên nhân và cách xử lý chênh lệch `num_events` với số dòng. Trước khi ghép stream, cần chốt dependency, xử lý các mốc đồng hạng và kiểm replay ở cấp thao tác. Cần chính sách riêng để triển khai một insert phức hợp thành nhiều thay đổi đỉnh/cạnh, gồm tính nguyên tử, kiểu/nhãn và kiểm toàn vẹn tham chiếu. Nếu sau này cần bản graph đơn, chọn tập loại đỉnh/quan hệ và hướng cạnh bằng một proposal có ghi số dòng/thuộc tính bị thay đổi. Giữ bản dị thể bên cạnh bản projected.

## NetFlow

- **Hai bản phân phối riêng.** Ưu tiên archive RapidFlow nếu truy cập được. NewSP giữ định danh commit, ZIP SHA-256 và hash G0/S đã ghi trong manifest nhóm. Paper RapidFlow báo 7 loại nhãn cạnh, manifest nhóm báo 8 ở NewSP. Cần đối chiếu khác biệt workload ở cấp bản phân phối. [RapidFlow §6.1](https://shixuansun.github.io/files/VLDB2022_RapidFlow_Report.pdf), [NewSP](https://github.com/hnuGraph/NewSP/tree/c5c6eb05ce5059be0fa803d7a29d57cc26060a25), [manifest nhóm](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/configs/netflow_newsp_manifest.json).
- **Đề xuất kiểm đầu vào NewSP.** Giữ thứ tự hai endpoint và giá trị nhãn trong raw. Đối chiếu tính hợp lệ replay cạnh theo cặp vô hướng của parser nguồn, từ G0 độc lập cho mỗi S. Chỉ lưu các cặp S chạm vào trong phép kiểm, ghi scope của hash trạng thái. Dừng tại record đầu tiên không áp dụng được. Giữ `v/-v` là kiểu thao tác có trong đặc tả NewSP, cần chính sách riêng để replay. Trình bày thứ tự dòng theo index. [Định dạng và các tiền điều kiện NewSP](https://github.com/hnuGraph/NewSP/tree/c5c6eb05ce5059be0fa803d7a29d57cc26060a25#input-file-format).
- **Giữ các nhóm định dạng tách biệt.** Kiểm G0 `Ndata.graph` và danh mục `Nquery/` riêng. Nhóm `staticCaseStudyQuery` và tệp khác schema cần adapter hoặc quyết định xử lý riêng sau khi xác minh. Các trường hợp nhãn ngoài tập G0 cần xét theo query, ngữ nghĩa stream và thời điểm. [README NetFlow của nhóm](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/data/netflow/README.md).
- **Cần duyệt** quyền lưu/đọc bản NewSP, cách xử lý update đỉnh, cặp trùng/nhãn, thứ tự và time window. Nếu chọn window, replay xác minh từ G0 tới đầu window và lưu checksum của G0 mới sau mỗi phép biến đổi.

Kiểm tra cấu trúc có thể tiếp tục với bản dữ liệu hợp lệ ngay cả khi tích hợp E1 còn mở. Tương đương về workload và đầu ra cần được xác minh riêng trước khi so sánh thuật toán.
