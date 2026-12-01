# S2 · Matrix song song, sharding và autoscaling

## Dự đoán và cách đo

Matrix dùng **8 worker** theo gợi ý của `check local`. Chín dự đoán và lý do được lưu ở commit `08b197b` trước lần chạy matrix đầu tiên. Matrix cuối xác nhận `n = 8` và mã SHA của file dự đoán là `4664647cb7161c0f`. Mỗi speed-up trong bảng lấy thời gian chạy tuần tự chia cho thời gian của chế độ tương ứng, với cùng workload. [Dự đoán](predictions.yaml) · [Kiểm tra laptop](../../results/local.json) · [Matrix cuối](../../results/s2/matrix.json)

## Sửa lỗi spawn và executors

- **Lần đo đầu đạt 8/12 ô.** Cả ba ô processes báo `PicklingError` vì hàm lambda cục bộ được gửi cho process con. W3 async báo `NotImplementedError`. Demo spawn cũng lỗi vì mỗi process con import lại module và mở pool khi module chưa khởi động xong.
- **Process runner** dùng context `spawn` và hàm `_run_task` ở cấp module để gọi workload bằng tuple đối số. `ProcessPoolExecutor.map` thu kết quả theo thứ tự đầu vào. Demo chỉ mở pool dưới `if __name__ == "__main__"`. Sau khi sửa, demo trả `[0, 1, 4, 9, 16, 25, 36, 49]` và báo chạy thành công. [Executors](../../lab/s2/executors.py) · [Demo spawn](../../lab/s2/demo_spawn.py)
- **Async runner** dùng `Semaphore(8)` trong lượt matrix để giới hạn số lời gọi đang chạy. `TaskGroup` chờ cả nhóm và quản lý việc hủy khi có lỗi. Kết quả được lấy từ danh sách task theo thứ tự tạo. Đã kiểm tra giới hạn đồng thời, thứ tự kết quả, tập task rỗng và worker count bằng 0.

## Dự đoán so với số đo

Matrix cuối có kết quả ở cả **12/12 ô**. Thời gian tuần tự lần lượt là **2,179 s** cho W1, **1,665 s** cho W2 và **6,377 s** cho W3. [Kết quả matrix](../../results/s2/matrix.json)

| Workload | Chế độ | Dự đoán | Đo được | Thời gian (s) |
| --- | --- | ---: | ---: | ---: |
| W1 · Tính tuyến đường | Threads | 0,95× | 1,01× | 2,157 |
| W1 · Tính tuyến đường | Processes | 3,00× | 1,90× | 1,148 |
| W1 · Tính tuyến đường | Async | 1,00× | 0,97× | 2,255 |
| W2 · Checksum | Threads | 3,50× | 5,00× | 0,333 |
| W2 · Checksum | Processes | 2,50× | 1,76× | 0,943 |
| W2 · Checksum | Async | 1,00× | 1,01× | 1,653 |
| W3 · Gọi server cục bộ | Threads | 7,40× | 7,32× | 0,872 |
| W3 · Gọi server cục bộ | Processes | 5,50× | 4,45× | 1,432 |
| W3 · Gọi server cục bộ | Async | 7,70× | 6,87× | 0,928 |

- **W1.** Threads và async quanh 1× như dự đoán. Vòng lặp Python thuần giữ GIL khi tính, và các coroutine CPU trong harness gọi hàm đồng bộ mà không nhường lượt giữa phép tính. Processes đạt 1,90×, thấp hơn dự đoán 3,00×. Harness chạy 16 task và tính cả chi phí mở pool `spawn`, gửi task và chờ kết quả, nên chi phí cố định ảnh hưởng rõ khi dùng 8 process.
- **W2.** Threads đạt 5,00×, cao hơn dự đoán 3,50×. `hashlib` nhả GIL khi băm block lớn trong C, nên nhiều threads xử lý được cùng lúc trong lượt này. Processes đạt 1,76×, dưới dự đoán 2,50×. Mỗi process cần khởi động Python và nạp module riêng, trong khi payload gửi đến từng task chỉ là đối số nhỏ. Async gọi hàm băm đồng bộ trên event loop và đo được khoảng 1×.
- **W3.** Threads đạt 7,32×, gần dự đoán 7,40× vì các yêu cầu có thể chờ socket đồng thời. Async cũng tận dụng thời gian chờ socket và đạt 6,87×, thấp hơn dự đoán 7,70×. Chi phí điều phối coroutine và phục vụ các kết nối đồng thời có thể giải thích phần hụt. Processes đạt 4,45×, thấp hơn dự đoán 5,50×. Chi phí mở pool và chuyển task làm lợi ích của việc chồng lượt chờ IO nhỏ hơn. Chênh lệch nhỏ giữa threads và async chỉ phản ánh lượt đo này. [Workloads](../../lab/s2/workloads.py) · [Harness đo](../../lab/s2/measure.py)

## Scaling W1 và fit Amdahl

Phép đo scaling dùng **1 process** làm mốc để giữ cùng kiểu executor ở cả bốn điểm. Mốc này tính cả chi phí tạo pool, nên mốc thời gian là **2,497 s**, khác chế độ `sequential` của matrix. [Số đo scaling](../../results/s2/scale_w1_processes.json)

| Process | Thời gian (s) | Speed-up đo `T₁/Tₙ` | Hiệu suất `S(n)/n` | Speed-up theo mô hình |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2,497 | 1,00× | 100,0% | 1,00× |
| 2 | 1,697 | 1,47× | 73,6% | 1,48× |
| 4 | 1,206 | 2,07× | 51,8% | 1,95× |
| 8 | 1,129 | 2,21× | 27,7% | 2,32× |

Với `S(n) = 1 / (s + (1 − s)/n)`, fit bình phương tối thiểu trên thời gian chuẩn hóa `Tₙ/T₁ = 1/n + s(1 − 1/n)`, dùng ba điểm `n = 2, 4, 8`. Ước lượng phần tuần tự hiệu dụng là **`s = 0,349`**, tương đương khoảng **34,9%**. Theo mô hình, speed-up tiệm cận khoảng **2,87×** nếu giữ nguyên workload và giả định phần tuần tự không đổi.

Trong phép đo thực tế, tăng từ 4 lên 8 process chỉ giảm thời gian khoảng 0,077 s và hiệu suất giảm từ 51,8% xuống 27,7%. `s` gộp ảnh hưởng của phần chạy tuần tự và chi phí quản lý process trong phép đo. Các sai lệch giữa cột đo và cột mô hình cho thấy một hệ số duy nhất chỉ mô tả gần đúng cấu hình này.

## CP4 · Sharding

Lượt quan sát starter có 3.309 kiện xử lý đúng một lần, 1.772 kiện trùng và 919 kiện mất. Imbalance là 2,84×. Khóa theo depot gom nhiều kiện cùng kho vào một shard. `hash()` của chuỗi có thể nhận giá trị khác nhau giữa các process `spawn`, nên các worker có thể bất đồng về nơi xử lý cùng một kiện.

Khóa mới dùng toàn bộ mã kiện. `BLAKE2b` trên chuỗi UTF-8 cho cùng digest giữa các process, rồi modulo số worker để chọn rank. Với 4 worker, phân bố sau sửa là **1.525 / 1.447 / 1.481 / 1.547** kiện. Cả **6.000/6.000** kiện được xử lý đúng một lần. Imbalance là `1.547 / 1.500 = 1,0313×`, đạt giới hạn 1,25×. [Code sharding](../../lab/s2/shard.py) · [Kết quả cuối](../../results/s2/shard.json)

## CP4 · Policy CPU và policy queue

Hai lượt mô phỏng dùng cùng trace seed **1802**, cùng công suất **8 tác vụ/s/worker** và cold start **0,192866 s** từ S1. Mỗi policy xử lý đủ **2.181 tác vụ**. Simulator tính chi phí bằng `worker_seconds + 0,2 × late_task_seconds`, với SLO chờ 2 s. [Cold start từ S1](../../results/s1.json) · [Simulator](../../lab/s2/sim.py)

| Chỉ số | CPU | Queue |
| --- | ---: | ---: |
| p95 thời gian chờ (s) | 190 | 2 |
| Tỷ lệ chờ quá 2 s | 95,51% | 0% |
| Hàng đợi cao nhất (tác vụ) | 1.579 | 122 |
| Worker Ready cao nhất | 1 | 10 |
| Worker-giây | 275 | 480 |
| Tác vụ-giây chờ quá SLO | 202.095 | 0 |
| Chi phí mô phỏng | 40.694 | 480 |

Khi một worker IO-bound chạy hết tải trong simulator, CPU đạt khoảng 15%, dưới mục tiêu 60% của policy CPU. Policy này giữ 1 worker ngay cả khi hàng đợi tăng. Policy queue ước lượng tải đến từ công suất Ready và tốc độ tăng hàng đợi. Nó dự báo lượng việc còn chờ sau cold start, tính worker đang khởi động vào số đã yêu cầu và chỉ tính một phần công suất của chúng cho giai đoạn dự báo. Khi hàng đợi rỗng đủ lâu và worker đã Ready, policy giảm dần số worker để tránh vừa giảm đã phải khởi động lại. [Policy](../../lab/s2/policy.py)

Policy queue dùng thêm **205 worker-giây**, đồng thời giảm **98,82% chi phí mô phỏng** do loại bỏ thời gian chờ quá SLO trong trace này. Trên 20 seed bổ sung và sáu mức cold start từ 0,193 đến 60 s, policy phục vụ đủ tác vụ và giảm chi phí so với CPU ở mọi kịch bản đã kiểm. Với cold start 40 s, p95 chờ của policy queue trên tập đó vẫn có median 32 s. Khi tải tăng nhanh và startup dài, cần giữ công suất Ready hoặc khởi động trước tải. [Kết quả CPU](../../results/s2/autoscale_cpu_sim.json) · [Kết quả queue](../../results/s2/autoscale_queue_sim.json) · [Tổng hợp S2](../../results/s2.json)

Dự đoán, thay đổi code và bản phân tích có hỗ trợ AI. Các JSON bằng chứng được tạo từ lệnh lab chạy trên laptop.
