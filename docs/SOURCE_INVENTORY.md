# Kiểm kê nguồn — Gate A

Ngày kiểm tra theo giờ Việt Nam **04/12/2026**. [Registry](../configs/datasets.json) ghi URL từng tệp, phiên bản, trường kích thước, checksum, phạm vi bằng chứng và blocker. Số byte từ HTTP HEAD là kích thước máy chủ khai báo. SHA-256 của NewSP do nhóm công bố. Số đỉnh/cạnh bên dưới do nguồn hoặc nhóm báo cáo.

## D01 · LiveJournal

| Bản phân phối | Tệp và bằng chứng | Quy mô được công bố |
| --- | --- | --- |
| RapidFlow (ưu tiên theo kế hoạch) | Paper §6.1, Table 3 và liên kết tác giả tới artifact HKUST. HEAD liên kết thư mục 404 từ môi trường audit, chưa có danh sách tệp | ≈4,9 triệu đỉnh, ≈42,9 triệu cạnh, 30 nhãn đỉnh, 1 nhãn cạnh |
| SNAP có hướng | `soc-LiveJournal1.txt.gz`, HEAD 200, **259.619.239 byte** nén, 1.024 byte đầu qua HTTP 206 | 4.847.571 đỉnh, 68.993.773 cạnh |
| SNAP vô hướng | `com-lj.ungraph.txt.gz`, HEAD 200, **124.262.769 byte** nén, 1.024 byte đầu qua HTTP 206 | 3.997.962 đỉnh, 34.681.189 cạnh, bản thành phần liên thông lớn nhất do SNAP cung cấp |

Hai header SNAP xác nhận danh sách cạnh `FromNodeId<TAB>ToNodeId` và dòng chú thích bắt đầu bằng `#`. Hai trang SNAP không công bố bản phát hành bất biến, SHA-256, kích thước bung nén hoặc giấy phép riêng cho hai tệp. File cạnh là snapshot, chưa có luồng cập nhật đi kèm. Các tệp community của bản vô hướng là dữ liệu phụ và chưa được chọn làm nhãn. Paper mô tả việc thêm nhãn đỉnh ngẫu nhiên và lấy cạnh để tạo stream LiveJournal. Seed, tập cạnh, định dạng và bytes của bản artifact còn thiếu. Nguồn [SNAP có hướng](https://snap.stanford.edu/data/soc-LiveJournal1.html), [SNAP vô hướng](https://snap.stanford.edu/data/com-LiveJournal.html), [RapidFlow §6.1](https://shixuansun.github.io/files/VLDB2022_RapidFlow_Report.pdf), [README RapidFlow](https://github.com/shixuansun/RapidFlow/tree/2ea4f4c35bcee95940a5e6c17a74a2a111afc2c1#experiment-datasets-and-baseline-methods-in-our-experiments), [artifact CSM](https://github.com/RapidsAtHKUST/ContinuousSubgraphMatching/tree/6118049cca9b10046aed5ddd045e207c71dc53a9#datasets-and-querysets).

## D02 · LDBC SNB Interactive v1

GDC liệt kê archive cho SF0.1, SF0.3 và SF1. Để kiểm kê phạm vi hẹp, registry ghi một họ serializer `CsvBasic-StringDateFormatter`, stream một partition và bộ tham số cho từng SF. Đây là mục khảo sát, chưa là lựa chọn workload. Ví dụ SF0.1 có `social_network-sf0.1-CsvBasic-StringDateFormatter.tar.zst`, `social_network-sf0.1-numpart-1.tar.zst` và `substitution_parameters-sf0.1.tar.zst`. Cả chín URL R2 trả HEAD 403 từ môi trường audit. Chưa xác minh tải GET, kích thước, checksum, giấy phép áp dụng cho đối tượng R2 hoặc phiên bản Datagen từ nội dung archive. Nguồn [danh mục GDC](https://ldbcouncil.org/benchmarks/snb/datasets/), [trang Interactive](https://ldbcouncil.org/benchmarks/snb/interactive/).

Tài liệu v1 mô tả CSV tách theo thực thể hoặc quan hệ dưới `social_network/{static,dynamic}`. `updateStream_*.csv` cung cấp thao tác chèn ở cấp workload và thư mục `substitution_parameters/` chứa tham số truy vấn. Chưa kiểm tra header từng tệp, thứ tự khi ghép stream, chiều/loại quan hệ hay cách chuyển thao tác phức hợp sang cập nhật cạnh. SF là quy mô quy ước theo đặc tả, không dùng SF để thay cho kích thước archive. Nguồn [đặc tả SNB, phụ lục D](https://ldbcouncil.org/ldbc_snb_docs/ldbc-snb-specification.pdf#page=158), [reference implementations v1](https://github.com/ldbc/ldbc_snb_interactive_v1_impls#inputs).

Danh mục SURF/CWI trước đây công bố bản Datagen v1.0.0 (DOI `10.25606/SURF.03387c29a2d372fb`), ghi **LDBC Data set license** và hiển thị **18,22 MB** cho snapshot SF0.1 cùng tên. Trang cũ chuyển hướng về cổng SURF trong lần kiểm tra trực tiếp. Chưa đối chiếu bytes giữa SURF và R2 hoặc xác minh toàn văn điều khoản tại nơi cung cấp hiện hành. Theo hướng dẫn GDC, một số bản SURF yêu cầu staging. Nguồn [bản ghi SURF/CWI](https://repository.surfsara.nl/datasets/cwi/ldbc-snb-interactive-v1-datagen-v100), [danh mục tài nguyên GDC](https://ldbcouncil.org/resources/datasets/), [hướng dẫn SURF](https://ldbcouncil.org/data-sets-surf-repository/surf/).

## D03 · NetFlow

- **Artifact RapidFlow** — Paper §6.1/Table 3 báo cáo khoảng 3,1 triệu đỉnh, 2,9 triệu cạnh, 1 nhãn đỉnh và 7 nhãn cạnh. Tác giả dẫn CAIDA 2013 làm nguồn trace. Liên kết HKUST trả HEAD 404 từ môi trường audit. Tên tệp G0, stream và Q, schema, bytes, quyền sử dụng và phép biến đổi từ trace vẫn chưa xác minh. CAIDA công bố PCAP ẩn danh và thỏa thuận sử dụng yêu cầu quyền truy cập. Điều khoản CAIDA áp dụng cho trace gốc. Quyền đối với từng gói graph dẫn xuất cần bằng chứng riêng. Nguồn [RapidFlow §6.1 và tài liệu tham khảo [6]](https://shixuansun.github.io/files/VLDB2022_RapidFlow_Report.pdf), [artifact CSM](https://github.com/RapidsAtHKUST/ContinuousSubgraphMatching/tree/6118049cca9b10046aed5ddd045e207c71dc53a9#datasets-and-querysets), [CAIDA 2013](https://www-old.caida.org/data/passive/passive_2013_dataset.xml).
- **Bản nhóm ghi nhận từ NewSP (ICDE 2024)** — `netflow.zip` có Git blob `414d90ec03795bfaa1a7e109f398a8412700549a` tại commit `c5c6eb05ce5059be0fa803d7a29d57cc26060a25`. Kích thước **41.559.499 byte** khớp giữa Git tree và HTTP HEAD 200 của URL ghim commit. Manifest nhóm ghi checksum ZIP và hai tệp `Ndata.graph`, `Ninsertion.graph`. Cùng manifest ghi 3.114.895 đỉnh, 2.849.732 cạnh, 8 nhãn cạnh và 10.000 thao tác trong stream insert. README nhóm liệt kê năm stream hỗn hợp và ngoại lệ định dạng/nhãn ở một số query. Cần đối chiếu file và checksum với bản được cấp quyền trước khi dùng. Chưa xác minh giấy phép của ZIP, provenance timestamp/thứ tự ghi nhận, kích thước tệp giải nén hoặc cách tạo stream từ trace. Sai khác về số nhãn cạnh và mô tả workload giữ hai bản phân phối ở hai mục riêng. Nguồn [NewSP tại commit](https://github.com/hnuGraph/NewSP/tree/c5c6eb05ce5059be0fa803d7a29d57cc26060a25), [manifest nhóm](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/configs/netflow_newsp_manifest.json), [README NetFlow của nhóm](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/data/netflow/README.md).

## Phương pháp kiểm lại

Đọc danh mục, mã nguồn và metadata GitHub tại commit đã ghi, rồi dùng HTTP HEAD cho đúng URL trong registry. Với SNAP, audit dùng `Range: bytes=0-1023`. HTTP 206 và giải nén gzip phần đầu xác minh header. Giữ nguyên các mã trạng thái theo thời điểm và môi trường truy cập. Khi Gate B được duyệt, ghi số byte thật và SHA-256 sau khi nhận file được phép dùng, kiểm tra thành phần archive, đối chiếu schema từng tệp và xác nhận quyền lưu.

## Cập nhật Gate B · 04/12/2026

### D01 · LiveJournal

GET liên kết artifact được RapidFlow dẫn tới trả 404 trong phiên Gate B. Nguồn SNAP công bố hồ sơ trích dẫn và link tải, chưa thấy điều khoản riêng áp dụng cho hai tệp LiveJournal đã chọn. Giữ hai biến thể SNAP ở trạng thái chờ bản được cấp quyền. Chưa thực hiện GET toàn tệp hoặc phép đo chất lượng trên raw trong Gate B. [SNAP có hướng](https://snap.stanford.edu/data/soc-LiveJournal1.html), [SNAP vô hướng](https://snap.stanford.edu/data/com-LiveJournal.html), [artifact CSM](https://github.com/RapidsAtHKUST/ContinuousSubgraphMatching#datasets-and-querysets).

### D02 · SNB Interactive v1, SF0.1

GET về ba đối tượng SF0.1 trả 200 trong lần kiểm endpoint. Gate B lấy hai archive snapshot và stream theo liên kết R2 của GDC. Cách đọc GET curl chuẩn thành công sau khi lần thử urllib mặc định trả 403. Registry khóa SHA-256 tự đo và ghi metadata checksum MD5 của từng file SURF. Byte size và MD5 đo trên hai bản R2 khớp đúng file được ghi trong bản Datagen 1.0.0 của SURF. `params.ini` của cả hai gói ghi SF0.1, một partition và nhóm CsvBasic. Snapshot dùng StringDateFormatter theo bản phân phối công bố. Không tải gói tham số truy vấn. [Danh mục GDC](https://ldbcouncil.org/benchmarks/snb/datasets/), [DataCite](https://api.datacite.org/dois/10.25606/SURF.03387c29a2d372fb), [metadata snapshot SURF](https://repository.surf.nl/api/records/emrpz-a2x43/files/social_network-sf0.1-CsvBasic-StringDateFormatter.tar.zst), [metadata stream SURF](https://repository.surf.nl/api/records/emrpz-a2x43/files/social_network-sf0.1-numpart-1.tar.zst).

Metadata DataCite nêu đúng LDBC Dataset License. Điều khoản nguồn và chính sách GDC cho phạm vi báo cáo cấu trúc yêu cầu ghi nguồn và phân biệt với kết quả benchmark chính thức. Giới hạn lấy dữ liệu tự động của triển khai là đúng hai tệp đã kiểm. [LDBC Dataset License](https://ldbcouncil.org/licensing/ldbc-data-set-license.txt), [chính sách GDC](https://ldbcouncil.org/benchmarks/fair-use-policies/).

| Raw nén | Byte | SHA-256 đo Gate B |
| --- | ---: | --- |
| Snapshot SF0.1 | 19.106.507 | `61dea06f162cda1624edfe55f458ee7f13f532847318d65596fcd7282fc3aff8` |
| Stream SF0.1, 1 partition | 6.261.392 | `6b2f00952a40119685e5428f798d823a096b577bcbb1b852c2b6f202b7521432` |

### D03 · NetFlow

Cùng liên kết artifact RapidFlow vẫn trả 404. NewSP công bố ZIP tại commit `c5c6eb05ce5059be0fa803d7a29d57cc26060a25`. Chưa tìm thấy điều khoản dành cho archive graph dẫn xuất hoặc bản raw được cấp quyền trong workspace. Mã nguồn ghim commit xác nhận thêm cạnh theo cả hai chiều và lưu khóa endpoint theo thứ tự chuẩn. Adapter dùng cách định danh này để kiểm replay, giữ bytes và thứ tự nguồn. SHA-256 của ZIP và G0/S trong registry vẫn là giá trị từ manifest nhóm đối với NewSP. Gate B chưa tính lại trên bytes thật. [Mã graph NewSP](https://github.com/hnuGraph/NewSP/blob/c5c6eb05ce5059be0fa803d7a29d57cc26060a25/NewSP/graph/graph.cpp), [manifest nhóm](https://github.com/iamqthanq/Seminar_RapidFlow/blob/a9d248183d11d0cb2baf29d49492b54c6a436614/configs/netflow_newsp_manifest.json), [điều khoản đối với trace gốc CAIDA](https://www-old.caida.org/data/passive/passive_2013_dataset.xml).

## Gate C · 06/12/2026

[Provenance theo archive](gate_c_literature/dataset_provenance.csv) dùng pin B1 và kiểm lại lúc chạy. [Truy tìm LiveJournal đã xử lý](gate_c_literature/livejournal_artifact_search.md) bổ sung NewSP và bộ CSM Experiments làm đầu mối riêng. Bản HKUST tiếp tục BLOCKED, bytes/phiên bản/điều khoản còn thiếu. [Literature evidence](gate_c_literature/literature_evidence.json) phân biệt các phép đếm của paper và phiên bản artifact, gồm NewSP Table IV báo 7 loại nhãn cạnh. Phép đo ZIP, schema, counts, hashes và phạm vi thực tế đi vào checkpoint từng run.
