# Phân tích tối ưu S1 trên Tesla T4

## Baseline và giả thuyết trước khi thử

Các lượt dùng cùng phiên Colab T4 và ảnh đầu vào kích thước 64 × 64. Baseline dùng batch train 16, batch inference 16 và 0 worker nạp dữ liệu. Profile đo trước khi thay cấu hình cho thấy median mỗi bước chờ dữ liệu **5,92 ms**, còn pha **truyền dữ liệu và tính toán** mất **17,03 ms**. Pha thứ hai chiếm khoảng 74% tổng hai giá trị median. Hai số này định hướng thử song song hóa nạp dữ liệu và tăng batch để kiểm tra throughput. [Môi trường GPU](../../results/env.json) · [Profile baseline](../../results/s1/profile_baseline_summary.json)

| Lượt đo | Batch train / inference / workers | Train (ảnh/s) | Inference (ảnh/s) | p95 batch (ms) | Cold start (s) | Agreement | Loss cuối epoch |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [baseline](../../results/s1/bench_baseline.json) | 16 / 16 / 0 | 826 | 1.642 | 4,68 | 0,181 | 100% | 1,9017 |
| [workers2](../../results/s1/bench_workers2.json) | 16 / 16 / 2 | 795 | 1.005 | 13,46 | 0,265 | 100% | 2,0016 |
| [infer_batch32](../../results/s1/bench_infer_batch32.json) | 16 / 32 / 0 | 812 | 2.360 | 4,31 | 0,326 | 100% | 1,9068 |
| [train_batch32](../../results/s1/bench_train_batch32.json) | 32 / 32 / 0 | 1.075 | 2.321 | 4,35 | 0,193 | 100% | 1,7262 |

Throughput inference được tính từ thời gian của cả lượt đo. p95 là độ trễ phần gọi inference và đồng bộ GPU theo từng batch, đo sau khi tensor đầu vào đã được chuyển lên thiết bị. Agreement đối chiếu dự đoán với suy luận FP32 tham chiếu trên cùng checkpoint. Loss trong bảng là trung bình loss của khoảng 20% bước cuối epoch. [Cách benchmark đo các chỉ số](../../lab/s1/bench.py)

## `workers2` · Hai worker nạp dữ liệu

**Giả thuyết.** Profile baseline ghi 5,92 ms chờ batch mỗi bước. Hai worker có thể chuẩn bị batch kế tiếp trong lúc GPU xử lý batch hiện tại. Phép thử giữ nguyên cả hai batch size và chỉ tăng `NUM_WORKERS` từ 0 lên 2.

**Kết quả.** So với `baseline`, train giảm từ 826 xuống 795 ảnh/s (−3,7%) và inference giảm từ 1.642 xuống 1.005 ảnh/s (−38,8%). p95 tăng từ 4,68 lên 13,46 ms, cold start tăng từ 0,181 lên 0,265 s. Agreement vẫn 100%.

**Giải thích.** Đây là thay đổi làm hiệu năng giảm trong lượt đo. Với 2 CPU logic được báo cáo, chi phí điều phối và chuyển batch giữa các process có thể làm giảm lợi ích của nạp dữ liệu song song. Benchmark hiện có cho thấy throughput giảm và p95 tăng. Để kiểm chứng nguyên nhân cụ thể, cần thêm profile cho `workers2` và số liệu sử dụng CPU trong lượt đó. Cấu hình tiếp theo quay về 0 worker.

## `infer_batch32` · Batch inference 32

**Giả thuyết.** Batch inference 16 có thể tốn nhiều lượt gọi model cho cùng số ảnh. Tăng batch có thể tăng số ảnh xử lý trên mỗi lượt gọi và tăng throughput. Lấy `baseline` làm mốc và chỉ tăng `INFER_BATCH` từ 16 lên 32.

**Kết quả.** Inference tăng từ 1.642 lên 2.360 ảnh/s (**1,44×**) và p95 giảm từ 4,68 xuống 4,31 ms. Cold start tăng từ 0,181 lên 0,326 s. Agreement giữ 100%.

**Giải thích.** Cấu hình batch 32 cho throughput inference cao nhất trong bốn lượt đã đo. p95 mỗi batch cũng giảm trong phép thử này. Cold start tăng khoảng 0,145 s, nên lợi ích quan sát được rõ nhất ở throughput khi dịch vụ đã chạy ổn định.

## `train_batch32` · Batch train 32

**Giả thuyết.** Pha truyền dữ liệu và tính toán chiếm phần lớn thời gian một bước trong profile baseline. Tăng batch train có thể xử lý nhiều ảnh hơn trong mỗi lần truyền batch và cập nhật optimizer. Lấy `infer_batch32` làm mốc và chỉ tăng `BATCH_SIZE` từ 16 lên 32.

**Kết quả.** Train tăng từ 812 lên 1.075 ảnh/s (**1,32×** so với `infer_batch32`, **1,30×** so với `baseline`). Inference đạt 2.321 ảnh/s (**1,41×** so với `baseline**`), p95 là 4,35 ms và cold start là 0,193 s. Loss cuối epoch giảm từ 1,9068 xuống 1,7262. Agreement giữ 100%.

**Giải thích.** Kết quả phù hợp với giả thuyết tăng throughput train khi xử lý nhiều ảnh mỗi bước. Mỗi lượt inference dùng checkpoint train tương ứng, và số liệu ghi một lần chạy cho mỗi cấu hình. Chênh lệch nhỏ về inference giữa `infer_batch32` và `train_batch32` cần các lần lặp bổ sung để đánh giá độ ổn định.

## Chọn kết quả xuất và tự kiểm

Chọn `train_batch32` vì cấu hình này có throughput train cao nhất, inference đạt 2.321 ảnh/s với p95 4,35 ms và cold start 0,193 s trong lượt đo. Bản export trỏ đến `bench_train_batch32.json`, có batch 32 và `valid: true`. Cả ba lượt thử chạy hợp lệ trên GPU, đạt agreement 100% và có `loss_tail_mean` dưới giới hạn **2,1869** (`1,15 ×` loss baseline). [Kết quả export](../../results/s1.json)

Lượt tốt nhất đạt **1,44× inference** và **1,30× train**, thấp hơn các mục tiêu tự kiểm T4 hiện tại là **3,00×** và **1,80×**. Các mục tiêu này còn tạm thời theo rubric. [Ngưỡng tự kiểm](../../grader/thresholds.py) · [Rubric](../../RUBRIC.md)

Các phiên bản code khớp mã băm benchmark được lưu sau khi đo tại `701f22e` (`baseline`), `c36d5ea` (`workers2`), `85c7574` (`infer_batch32`) và `5dab675` (`train_batch32`). Bản phân tích được soạn với hỗ trợ AI dựa trên các JSON gốc.
