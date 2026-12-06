# Research plan — Khảo sát dữ liệu cho RapidFlow-APX

**Trạng thái Gate C · 06/12/2026.** Đã có triển khai và smoke test local. Nghiệm thu Colab và quyết định dataset chính ở Gate D còn mở. Phần kế hoạch v1.0 dưới đây lưu phương án gốc.

## Phân kỳ Gate B

- **Gate B1 · Dataset Acquisition** — Lấy bốn archive đã chọn cho SNAP LiveJournal vô hướng, NewSP NetFlow và LDBC SNB Interactive v1 SF0.1. Tái sử dụng raw hợp lệ, đối chiếu toàn vẹn/checksum và lưu manifest. Các bản được nhà cung cấp công khai cho nghiên cứu có thể lấy theo phạm vi đã duyệt, kèm ghi nhận điều khoản đã tìm thấy hoặc chưa tìm thấy. Tôn trọng giới hạn truy cập đã công bố.
- **Gate B2 · Dataset Validation** — Kiểm schema, chất lượng, thống kê sơ bộ và replay sau khi được duyệt riêng. Các kiểm tra cấu trúc/CRC của lớp archive thuộc B1. B1 giữ nguyên cả hai gói SNB và ghi lại chênh lệch `num_events` từ lần audit trước. Cần đối chiếu ý nghĩa các số trong B2.

## 1. Mục tiêu và phạm vi

Khảo sát LiveJournal, LDBC SNB và NetFlow nhằm chọn dữ liệu cho thực nghiệm E1 (RapidFlow + Framework) và E2 (RapidFlow-APX). Phân biệt EDA với benchmark: giai đoạn này xác minh nguồn, mô tả cấu trúc và cập nhật, đánh giá phương pháp lấy mẫu, tính khả thi và khả năng sinh workload; chưa kết luận thuật toán nào nhanh hơn.

Câu hỏi nghiên cứu: (1) dữ liệu nào phù hợp với định nghĩa bài toán; (2) dữ liệu nhỏ có giữ được những đặc trưng quan trọng của dữ liệu tham chiếu; (3) cấu trúc, nhãn, luồng cập nhật và tiềm năng sinh nghiệm có thể ảnh hưởng đến thiết kế benchmark ra sao?

**Quyết định đã duyệt:** khảo sát cả ba nguồn trước khi chọn dataset chính; ưu tiên artifact RapidFlow khi truy cập được, đúng nguồn và tương thích; phát triển trên VS Code/Codex, thực thi EDA trên Google Colab. Không mặc định cả ba phải đưa vào benchmark.

## 2. Nguồn và phiên bản ứng viên

| ID | Nguồn ứng viên | Đặc điểm | Quyết định còn mở |
|---|---|---|---|
| D01 | LiveJournal đã xử lý trong artifact RapidFlow; SNAP soc-LiveJournal1 hoặc com-LiveJournal | Mạng xã hội tĩnh; update cần xây dựng nếu dùng SNAP | Ưu tiên artifact nếu truy cập được và đúng schema; nếu không, xác định phiên bản SNAP và phép biến đổi có lý do |
| D02 | LDBC SNB Interactive; khảo sát SF0.1/0.3/1 tùy tài nguyên và khả năng tải | Đồ thị tổng hợp nhiều loại đỉnh/cạnh, update ở cấp workload | Chọn phiên bản, projection, ánh xạ nhãn và quy tắc chuyển thao tác thành cập nhật cạnh |
| D03 | NetFlow nhóm đang dùng hoặc artifact được RapidFlow dẫn tới | Đồ thị động từ dữ liệu lưu lượng mạng | Xác minh file, checksum, nguồn, schema, thứ tự update và tính tương đương với artifact |

Nguồn tham chiếu:
- SNAP có hướng: https://snap.stanford.edu/data/soc-LiveJournal1.html
- SNAP vô hướng: https://snap.stanford.edu/data/com-LiveJournal.html
- SNB Interactive: https://ldbcouncil.org/benchmarks/snb/interactive/
- SNB datasets: https://ldbcouncil.org/benchmarks/snb/datasets/
- RapidFlow, PVLDB 2022, mục 6.1 và bảng 3: https://shixuansun.github.io/files/VLDB2022_RapidFlow_Report.pdf
- Artifact RapidFlow: https://github.com/shixuansun/RapidFlow
- Artifact dataset được RapidFlow dẫn tới: https://github.com/RapidsAtHKUST/ContinuousSubgraphMatching

Các số liệu trong paper/website là số liệu tham chiếu, không phải số liệu tự đo. Không tự suy ra giấy phép dataset từ giấy phép code. Không đổi nguồn hoặc phiên bản mà không ghi lại quyết định.

## 3. Khóa định nghĩa dữ liệu đầu vào

Trước khi chuyển đổi dữ liệu, kiểm tra trực tiếp parser và test của E1/E2 tại commit được ghi lại: directed/undirected, vertex/edge labels, simple/multigraph, self-loop, ID, insert/delete, thao tác vertex, định dạng G0/Q/update, quy ước nghiệm và ngưỡng k. Giả định làm việc hiện tại: khớp không cảm sinh, ánh xạ injective, thiếu tối đa k cạnh, cập nhật cạnh. Không coi đây là đặc tả đã kiểm chứng của implementation.

Tách dữ liệu gốc bất biến, dữ liệu chuẩn hóa và dữ liệu benchmark. Ghi số dòng/đỉnh/cạnh bị loại hoặc biến đổi; lưu mapping ID/label, quy tắc xử lý cạnh song song, chiều cạnh, nhãn và thứ tự update. Không gán nhãn ngẫu nhiên vào bản dữ liệu gốc. Nếu dùng nhãn tổng hợp, tạo biến thể riêng với seed và phân phối công khai.

## 4. Nội dung EDA bắt buộc

| Nhóm | Chỉ số / kiểm tra | Đầu ra |
|---|---|---|
| Provenance | URL, phiên bản, kích thước file, SHA-256, schema, quyền sử dụng | manifest.json, data dictionary |
| Chất lượng | null, lỗi parse, ID trùng, cạnh trùng, self-loop, endpoint thiếu, update không hợp lệ | validation.json, bảng trước/sau |
| Quy mô | số đỉnh/cạnh, đỉnh cô lập, bậc trung bình, mật độ, footprint lưu trữ | summary.csv |
| Bậc đỉnh | min, median, p90/p95/p99, max; in/out nếu có hướng; CCDF | degree_stats.csv, SVG |
| Liên thông | số thành phần, tỷ lệ đỉnh/cạnh thuộc thành phần lớn nhất, phân bố kích thước; WCC/SCC nếu phù hợp | components.csv |
| Cấu trúc | core number/degeneracy, clustering, triangles, chu trình ngắn nếu khả thi; phân biệt exact và estimate | structure.csv, method metadata |
| Nhãn | số loại, tần suất, độ lệch, phân bố bậc theo nhãn, bộ ba nhãn đầu-cạnh-cuối | labels.csv |
| Động | insert/delete, số update hợp lệ, endpoint degree, update lặp, thay đổi kích thước qua thời gian; inter-arrival nếu timestamp thật | updates.csv, timeline |
| Khả năng sinh workload | pilot query đa dạng, mức thiếu cạnh k, số event ENTERED/EXITED, tỷ lệ update có nghiệm | pilot.csv; không coi pilot là benchmark chính |
| Chi phí khảo sát | thời gian, peak RSS, method, status, sample size | run_metadata.json |

Mật độ và bậc phải dùng công thức tương ứng mô hình có hướng/vô hướng; chỉ so sánh chung trên cùng mô hình. Chỉ số đắt: dùng thư viện hiệu quả hoặc lấy mẫu có công bố sai số/phương pháp; không tính exact bằng mọi giá. Không thay missing bằng 0. Không vẽ toàn bộ đồ thị hàng triệu đỉnh.

## 5. Lấy mẫu và tạo quy mô dữ liệu

Mức mục tiêu dự kiến: 10k, 50k, 100k, 500k, 1M đỉnh; không bắt buộc mọi dataset đạt đủ mức. Pilot 10k và 50k trước. Chỉ chọn mức lớn hơn sau khi đo tài nguyên và chất lượng dữ liệu.

So sánh tối thiểu hai phương pháp pilot: lấy ngẫu nhiên đỉnh rồi lấy đồ thị con cảm sinh (baseline) và lấy mẫu dựa trên duyệt hàng xóm/random walk đa điểm bắt đầu có quy tắc dừng rõ ràng. Phương pháp thứ hai có thể thiên về vùng liên thông hoặc đỉnh bậc cao. Với SNB cân nhắc SF gốc thay vì cắt đồ thị; với NetFlow cân nhắc cửa sổ thời gian, giữ thứ tự và dựng đúng trạng thái G0.

Đánh giá mức giữ cấu trúc bằng bậc phân vị/CCDF, bậc trung bình, tỷ lệ thành phần lớn nhất, nhãn, clustering/core nếu khả thi và đặc điểm update. Không ép mật độ bằng nhau khi giữ bậc trung bình gần nhau trên các quy mô khác nhau. Ghi cả quy mô mục tiêu và thực tế. So sánh với graph tham chiếu đã chuẩn hóa; nếu không khảo sát được toàn bộ nguồn, ghi rõ giới hạn. Không chọn mẫu vì E2 chạy nhanh hơn.

Đề xuất pilot 3 seed (cấu hình cố định; ví dụ 42, 43, 44) trên mỗi mức/phương pháp; đây là mặc định đề xuất, không phải số lần tối ưu đã được chứng minh. Sau khi chọn phương pháp, tạo các mẫu theo seed độc lập; nested samples chỉ là một biến thể để khảo sát scale, không coi các mức nested là độc lập. Cố định mẫu và stream cho E1/E2. Phân biệt số mẫu dữ liệu, số query, số stream và số lần lặp đo cùng workload.

## 6. Luồng cập nhật

- LiveJournal tĩnh: tạo stream tổng hợp có seed, giữ riêng G0 và cạnh dành cho insert; delete chỉ lấy cạnh đang tồn tại. Khi cần tham chiếu paper, tạo biến thể theo protocol paper sau khi đọc đầy đủ. Không gọi đây là stream thực tế.
- SNB: giữ timestamp/thứ tự gốc nếu có; ghi quy tắc chuyển các thao tác phức hợp/vertex update sang cạnh hoặc phạm vi loại bỏ; không tự giả định tất cả update được E1/E2 hỗ trợ.
- NetFlow: ưu tiên stream gốc đã xác minh; nếu lọc theo cửa sổ hoặc tập đỉnh, replay từ G0 thích hợp, giữ thứ tự tương đối và kiểm tra endpoint/trạng thái cạnh. Không xáo trộn stream thật như mặc định.
- Mỗi stream phải replay được; xác minh mọi thao tác hợp lệ, hash trạng thái cuối và lưu thống kê trước/sau. Nếu benchmark cần stream kiểm soát số update và tỷ lệ insert/delete thì tạo biến thể riêng; không đồng nhất với stream gốc.

## 7. Notebook và kết quả

- 00_source_audit.ipynb — nguồn, schema, contract, kiểm tra tài nguyên.
- 01_livejournal_eda.ipynb — raw/normalized, thống kê và nhận xét.
- 02_snb_eda.ipynb — raw/normalized, projection, update.
- 03_netflow_eda.ipynb — raw/normalized, update và đối chiếu artifact.
- 04_sampling_validation.ipynb — so sánh phương pháp, quy mô, seed; không bắt buộc cùng phương pháp trên cả 3 nguồn.
- 05_dataset_comparison.ipynb — tổng hợp bằng dữ liệu đã xuất, giới hạn và đề xuất chọn dữ liệu.

Notebook theo trình tự: mục tiêu → input/config → kiểm tra → phân tích → hình/bảng → diễn giải và giới hạn → lưu kết quả. Logic dùng chung ở src/, không sao chép tùy tiện. Mọi hình từ bảng số liệu thật; xuất SVG/PNG và bảng nguồn; notebook chạy từ kernel sạch. Các kết quả lớn lưu Parquet; số liệu tổng hợp CSV/JSON. Không commit raw lớn hoặc dữ liệu bị hạn chế quyền chia sẻ.

## 8. Khả năng tái tạo và tiêu chí hoàn thành

Mỗi run ghi ID, git commit, source SHA-256, config/hash, seed, phiên bản Python/thư viện, OS, tài nguyên, phương pháp, thời gian, input/output checksum và status. Ghim môi trường bằng uv.lock; xuất requirements khóa phiên bản phù hợp runtime Colab từ cùng lock, ghi nhận phiên bản Python thực tế và kiểm tra import. Không coi một môi trường khác phiên bản Python là tương đương nếu chưa kiểm thử. Có script/command để tải hoặc cung cấp dữ liệu thủ công, validate, chạy notebook và xuất kết quả. Kiểm thử parser, mapping, sampling, stream replay bằng fixture nhỏ; chạy lại ít nhất một cấu hình pilot từ kernel sạch và đối chiếu các kết quả xác định (không đòi thời gian/RAM giống hệt). Nếu timeout/OOM/không tải được, ghi nhận thay vì tự bỏ qua hoặc bịa số.

Hoàn thành khi: (a) mỗi nguồn có manifest hoặc blocker rõ ràng; (b) EDA có bảng và hình truy vết được; (c) phương pháp mẫu được kiểm tra sai lệch, có lý do chọn; (d) pilot xác minh workload có ý nghĩa hoặc ghi rõ thiếu nghiệm; (e) báo cáo tổng hợp đề xuất dữ liệu, quy mô và giới hạn; (f) người khác có thể tái tạo bằng hướng dẫn. Chưa yêu cầu thực nghiệm hiệu năng toàn bộ E1/E2.

## 9. Liên kết benchmark sau này

TN1: kiểm chứng tập nghiệm và event theo cùng định nghĩa, có oracle độc lập trên graph nhỏ nếu khả thi; E1/E2 đồng thuận không tự chứng minh tính đúng.
TN2: thời gian, throughput, peak RAM; cùng output policy, giới hạn và workload.
TN3: G, Q, k; kiểm soát các biến còn lại và ghi số cạnh/mật độ/nhãn, không chỉ số đỉnh.
TN4: phân tích giới hạn, query đối xứng và bất đối xứng, cấu trúc thưa/dày, skew nhãn và degree. Kết luận lợi ích riêng của Approximate Dual Matching cần ablation nếu có thể; E1/E2 chỉ cho thấy chênh lệch toàn hệ thống.

E1 vs E2 là đối chiếu chính khi k > 0 nếu cùng ngữ nghĩa. RapidFlow gốc vs E2 ở k = 0 là đối chiếu exact nếu các chính sách output tương thích. Không so khớp exact với approximate rồi diễn giải speedup như so cùng bài toán.

## 10. Quyết định mở trước khi triển khai full

1. Xác nhận NetFlow file/nguồn và artifact LiveJournal có truy cập được hay không.
2. Xác nhận định nghĩa/parser và commit thực tế của E1/E2, đặc biệt nhãn, chiều cạnh, connectivity khi thiếu cạnh, update vertex và quy ước nghiệm.
3. Đo RAM, disk, CPU và thời gian khả dụng thực tế ở mỗi Colab runtime; local chỉ dùng phát triển và smoke test. Không tự tải dữ liệu lớn trước khi kiểm tra.
4. Áp dụng VISUALIZATION_GUIDELINES.md và AGENTS.md cùng gói tài liệu; ghi nhận mọi thay đổi phương pháp và trình nhóm duyệt.

## 11. Kiến trúc Colab-first

- GitHub: source, notebook không chứa dữ liệu nhạy cảm, config, lock file, docs, tests, số liệu tổng hợp được phép chia sẻ. Checkout đúng commit khi chạy; không tự push hoặc thay đổi repo thuật toán.
- Colab: CPU mặc định, workspace tạm dưới /content; đo RAM khả dụng, disk trống, Python và CPU trước mỗi run. Chạy fixture và pilot nhỏ trước; tách từng stage có checkpoint; không cam kết giới hạn tài nguyên cố định.
- Google Drive (người dùng cấp quyền): kho lưu bền vững theo project/run_id; copy archive vào VM để đọc/giải nén/xử lý local, thay vì thao tác hàng loạt file nhỏ trên Drive. Chỉ lưu dữ liệu được phép lưu; không dùng Drive để vượt quyền truy cập.
- Bootstrap: hướng dẫn clone/checkout, cài dependency đã khóa, cấu hình DATA_ROOT/OUTPUT_ROOT và xác minh nguồn. Nếu private repo, dùng xác thực an toàn do người dùng cung cấp; không ghi token vào notebook hoặc log.
- Mỗi stage ghi manifest input/output, checksum, status (pending/running/success/failed/skipped), thời gian, lý do lỗi. Chỉ đánh dấu success sau khi kiểm tra output và copy sang lưu trữ bền vững. Khi resume, xác minh config, commit và hash trước khi dùng lại artifact; không ghi đè run cũ.
- Tài nguyên: tải có kiểm tra kích thước nén/giải nén nếu có; parse theo chunk/stream, kiểu số phù hợp, dùng sparse/igraph khi khả thi; phép tính đắt được giới hạn và ghi rõ skipped/estimate. Không tạo dense adjacency N x N; không mặc định tải 3 nguồn cùng lúc.
- Chỉ báo cáo kết quả đo thật; local fixture pass không đồng nghĩa full EDA đã chạy trên Colab. Người dùng chạy notebook Colab và chuyển log/manifest cho Codex nếu không có tích hợp runtime trực tiếp.

Tham chiếu môi trường: https://research.google.com/colaboratory/faq.html

## Gate C · Phạm vi được phê duyệt 06/12/2026

[Gate C Plan](GATE_C_PLAN.md) thay cho cấu hình sampling dự kiến ở phạm vi thực thi Gate C. Thực thi C1–C6 qua [Master Notebook](notebooks/Gate_C_Master.ipynb), với raw B1 đã xác minh và B2 đã được nghiệm thu theo các run ID trong handoff. Giảm số Q và lấy prefix S trước khi thiết kế sample vertex. Các size và seed trong `configs/pilot.json` vẫn là đề xuất lịch sử. Chấm theo [rubric duyệt](docs/gate_c_literature/rubric.json), giữ khoảng cho evidence thiếu và dùng điều kiện bắt buộc cho benchmark. Dataset chính và chuyển semantics còn thuộc Gate D.

## Gate D1 · Phạm vi đã duyệt 06/12/2026

Project Lead chọn NetFlow NewSP làm dataset thực nghiệm chính. Ưu tiên reuse Q tác giả, giữ G₀ và toàn bộ Ninsertion, khảo sát mức phát sinh sự kiện với RapidFlow gốc k=0 và E2 k=1 trong miền hợp lệ. Luồng Ndeletion50 chỉ chạy bổ sung từ cùng G₀ khi có tài nguyên. Xem [Gate D1 Quickstart](GATE_D1_QUICKSTART.md).
