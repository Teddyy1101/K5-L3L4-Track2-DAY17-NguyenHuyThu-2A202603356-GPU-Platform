# Scale LogiX-VN Parcel Classifier lên 100 camera

## 1. Ứng dụng và giả định tải

LogiX-VN là mô hình trạm phân loại giả định. Camera gửi một ảnh crop kiện hàng kèm `camera_id`, `parcel_id` và thời điểm chụp. Gateway xác thực, chuẩn hóa crop về 64 × 64 và gửi tensor vào bộ tạo batch. ResNet-18 từ S1 trả nhãn và độ tin cậy. Bộ điều khiển băng chuyền dùng kết quả còn hạn hoặc chuyển kiện sang làn kiểm tra thủ công khi thiếu kết quả đáng tin cậy.

Quy mô tăng từ **1 lên 100 luồng camera**. Mỗi camera có thể gửi 24 ảnh/s khi băng chuyền chạy hết tải. Với một ảnh cho một request, peak vào gateway là **2.400 request/s**, gấp 100 lần mức một camera. Mô hình một ngày có 4 giờ peak ở 2.400 request/s và 20 giờ ở 240 request/s, trung bình **600 request/s**, nên peak/trung bình là **4×**. Đây là giả định công suất để sizing. Sau khi thử tải, dùng phân bố rate và tỷ lệ khung hình lặp theo từng camera để hiệu chỉnh.

SLO thiết kế là **p95 ≤ 100 ms** từ khi gateway khu vực nhận ảnh đến khi trả kết quả cho request được chấp nhận. Theo dõi riêng tỷ lệ từ chối và lỗi với mục tiêu tổng dưới **0,5%** tại tải dự kiến. Khung hình hết hạn được đánh dấu để trạm xử lý thủ công. [Giả định và SLO trong design.yaml](design.yaml)

## 2. Nút thắt và bằng chứng

- **Gateway CPU/IO.** Nhận request và chờ trả kết quả là IO. Decode và chuẩn hóa ảnh tiêu tốn CPU. Trong S2, W3 chạy với threads đạt 7,32× so với tuần tự, còn W1 Python thuần chạy 8 process chỉ đạt 2,21× trong thí nghiệm scaling. Đây là cơ sở thiết kế tách IO đồng thời khỏi xử lý ảnh và giới hạn đồng thời theo pod. Throughput gateway vẫn là giả định cần benchmark với ảnh thật. [Matrix và scaling S2](../../results/s2.json) · [Phân tích CP3](../s2/FINDINGS.md)
- **Inference GPU.** S1 đo được **2.321,41 ảnh/s**, batch 32, p95 phần gọi kernel theo batch **4,35 ms** và cold start harness **0,192866 s** trên T4. Một ảnh tương ứng một request ở thiết kế này. Sử dụng **1.500 request/s/T4** để sizing, khoảng 65% throughput lab. Phần chênh dành cho request nhỏ, batch chưa đầy, HTTP và tải thay đổi. p95 của benchmark là số đo theo batch trong harness. SLO dịch vụ bao gồm hàng đợi và các bước gateway. [Export S1](../../results/s1.json) · [Benchmark đã chọn](../../results/s1/bench_train_batch32.json)
- **Queue.** Trong mô phỏng S2, p95 chờ là **190 s với policy CPU** và **2 s với policy queue** trên cùng trace. Công việc IO làm CPU thấp khi hàng đợi tăng. Thiết kế dùng độ sâu queue và tuổi request làm tín hiệu. Hai giá trị tính bằng giây thuộc mô phỏng S2, còn ngân sách chờ của dịch vụ được đặt bằng mili giây. [Kết quả autoscale S2](../../results/s2.json)

## 3. Sizing và cold-start headroom

Mọi request được chấp nhận đều qua cả hai tầng, nên `load_share = 1` và `λ_tầng = 2.400 request/s` ở peak. Với mỗi tầng, số replica peak là `ceil(λ_tầng / (X × ρ))` và số request đồng thời trung bình theo Little là `L = λ_tầng × W`. `W` là latency trung bình giả định theo tầng.

| Tầng | `X` mỗi replica (request/s) | `ρ` | Replica min / peak | `W` (s) | `L` ở peak | Cold start giả định | `λ × T_cold` ở peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `parcel-gateway` | 600 | 0,75 | 2 / **6** | 0,020 | 48 | 2 s | 4.800 request |
| `parcel-inference` | 1.500 | 0,70 | 2 / **3** | 0,020 | 48 | 5 s | 12.000 request |

- Gateway dùng khoảng 2 vCPU mỗi pod theo giả định. Mục tiêu 600 request/s mỗi replica cần được xác minh với bước decode, resize và chuẩn hóa. `ceil(2.400 / 450) = 6`. Giữ tối thiểu 2 pod để chịu được việc thay một replica ở thấp điểm.
- GPU có công suất quy hoạch 1.050 request/s mỗi replica sau headroom, nên `ceil(2.400 / 1.050) = 3`. Giữ 2 pod GPU Ready ngoài peak để còn phục vụ khi mất một pod. Ở thấp điểm, 240 request/s nằm trong công suất quy hoạch của một T4.
- Số đo cold start S1 tương ứng khoảng **463 request đến trong 0,193 s** ở peak. Dự trù **5 s** để Pod trên node đã sẵn sàng khởi tạo container, nạp model, warmup và qua readiness. `2.400 × 5 = 12.000` là số lượt đến trong khoảng đó. Với hai GPU Ready và ngân sách 2.100 request/s, phần vượt ngân sách có thể tích lũy khoảng `(2.400 − 2.100) × 5 = 1.500` ảnh nếu giữ hết. Queue bị giới hạn theo deadline nên thiết kế **làm nóng GPU trước peak và từ chối có kiểm soát** khi burst ngoài dự kiến.
- Nếu throughput GPU thực tế giảm xuống 1.100 request/s/T4, `ceil(2.400 / (1.100 × 0,70)) = 4`. Khi quota vẫn là 3, giới hạn tải theo công suất đo lại hoặc tăng quota và số node trước khi nâng tải lên 100 camera.

## 4. Kiến trúc và scale

```mermaid
flowchart LR
    C["Camera và bộ điều khiển trạm"] --> I["Ingress khu vực"]
    I --> G["Gateway CPU · decode và chuẩn hóa"]
    G --> Q["Queue inference có deadline"]
    Q --> B["Dispatcher · tối đa 32 ảnh / batch"]
    B --> S["Service nội bộ"]
    S --> P["GPU Deployment · ResNet-18"]
    P --> G
    G --> C
    Q -. "Độ sâu queue" .-> H["External Metrics API và HPA"]
    H -. "2–3 replica" .-> P
```

Gateway là Deployment từ 2 đến 6 replica. Scale theo số request đang xử lý trên mỗi pod, với điểm bắt đầu khoảng **9 request đồng thời/pod** (`450 request/s × 0,020 s`). Bộ gom batch chờ tối đa **8 ms** để gom tối đa 32 ảnh. Mỗi request có deadline riêng và được loại khỏi queue khi đã hết ngân sách chờ. Ảnh lặp được gộp theo mã kiện và cửa sổ chụp để tránh dồn công việc lên GPU.

GPU cũng là Deployment. HPA nhận metric tổng số ảnh đang chờ `logix_inference_queue_depth` qua External Metrics API, mục tiêu **20 ảnh đang chờ cho mỗi replica**. Ở công suất quy hoạch 1.050 request/s tương đương khoảng 19 ms backlog mỗi replica trong mô hình đều tải. Gateway kiểm tra tuổi request trực tiếp với ngân sách queue 20 ms. HPA điều phối công suất theo chu kỳ và dùng cửa sổ ổn định giảm tải 120 s. Trước ca đã biết, nâng sàn HPA lên 3 ít nhất 60 s trước giờ cao điểm và xác nhận đủ 3 pod Ready. Quá tải ngắn được xử lý ngay ở gateway bằng giới hạn tốc độ và đường thủ công cho kiện đã hết hạn. [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) · [API HPA v2](https://kubernetes.io/docs/reference/kubernetes-api/autoscaling/horizontal-pod-autoscaler-v2/)

## 5. GPU và quota

Dùng **NVIDIA T4 dedicated**, một GPU cho mỗi replica như môi trường benchmark. Hai T4 giữ ấm ngoài peak, ba T4 phục vụ ở peak. Dành một T4 trên mỗi node để phân tán replica và tách lỗi node. Dùng GPU riêng để giữ công suất dễ dự đoán khi chốt batch và p95. GPU pool dành cho một đội vận hành LogiX-VN. `ResourceQuota` của namespace `logix` giới hạn tổng yêu cầu GPU ở mức 3. Nếu chia cụm với nhóm huấn luyện, nhóm đó dùng namespace và quota riêng, có thể dùng Kueue để điều phối các job nền theo quota. [Lập lịch GPU trong Kubernetes](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/) · [Quota tài nguyên](https://kubernetes.io/docs/concepts/policy/resource-quotas/)

## 6. Manifest của tầng inference

| File | Nội dung |
| --- | --- |
| [01-gpu-deployment.yaml](manifests/01-gpu-deployment.yaml) | Namespace, quota GPU và Deployment có startup/readiness probe |
| [02-gpu-service.yaml](manifests/02-gpu-service.yaml) | ClusterIP Service port 8080, trỏ tới các pod inference |
| [03-gpu-autoscaler.yaml](manifests/03-gpu-autoscaler.yaml) | HPA v2 theo queue depth, từ 2 đến 3 replica |
| [04-gpu-pdb.yaml](manifests/04-gpu-pdb.yaml) | PodDisruptionBudget, cho phép tối đa một gián đoạn tự nguyện cùng lúc |

Để triển khai cần có node nhãn `gpu-class=t4`, driver NVIDIA, device plugin và bộ xuất external metrics. Image trong manifest là tên minh họa cho artifact cần build với checkpoint thật. `/readyz` phải trả thành công sau khi model đã nằm trên GPU và batch warmup đã chạy thành công. Deployment khai báo `maxSurge: 0` để phù hợp quota 3 GPU. Xếp rollout ngoài ca cao điểm để một pod chưa Ready vẫn còn đủ tài nguyên cho tải thấp điểm. Bộ manifest là thiết kế cấu hình, được kiểm trong repo. [Readiness và startup probe](https://kubernetes.io/docs/concepts/workloads/pods/probes/) · [PodDisruptionBudget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)

## 7. Failure mode, phát hiện và phản ứng

| Tình huống | Phát hiện | Phản ứng |
| --- | --- | --- |
| Camera bị chói, mờ hoặc chỉnh sai vùng crop | Tỷ lệ ảnh lỗi hoặc nhãn độ tin cậy thấp vượt 5% trong 5 phút theo camera | Chuyển kiện sang kiểm tra thủ công, yêu cầu chụp lại và hiệu chỉnh camera |
| Burst đồng thời làm queue vượt ngân sách 20 ms | `queue_age_p95_ms` vượt 20 ms hoặc bộ đếm từ chối vì queue đầy tăng | Gộp ảnh lặp, áp giới hạn từ gateway, đánh dấu request quá hạn và giữ đủ ba GPU Ready cho ca peak |
| Model mới gặp lỗi CUDA hoặc warmup không hoàn tất | Sự kiện readiness lỗi và thời gian Pod start → Ready vượt 5 s | Dừng rollout, giữ replica cũ đang Ready và quay về image đã kiểm tra trên T4 |
| Mất một GPU hoặc node trong giờ cao điểm | Số replica GPU Ready dưới ba hoặc có sự kiện thiết bị không khả dụng | Điều phối qua pod Ready, hạ giới hạn tiếp nhận về công suất còn lại và chuyển kiện thiếu kết quả sang làn thủ công |

Chạy kiểm thử chấp nhận bằng ảnh thực tế ở 240, 600 và 2.400 request/s. Đo riêng throughput mỗi replica, p95 đầu cuối, tỷ lệ từ chối, tuổi queue và cold start Pod. Mô phỏng mất một GPU ở peak để kiểm tra chuyển làn thủ công và giới hạn tải.

## 8. Chi phí và phương án rẻ hơn

Đơn giá tham chiếu là **0,35 USD/GPU-giờ** cho NVIDIA T4 on-demand trong bảng giá Compute Engine. Đây là phần accelerator, với giá tham chiếu Iowa dùng cho mô hình chi phí. Chi phí CPU node, storage, mạng, metrics và vùng triển khai thực tế cần tính riêng. [Bảng giá GPU Compute Engine](https://cloud.google.com/products/compute/gpus-pricing?hl=en)

| Kịch bản | GPU-giờ/ngày | Chi phí phần GPU/ngày |
| --- | ---: | ---: |
| Luôn ở min 2 GPU | 48 | 16,80 USD |
| Duy trì peak 3 GPU suốt 24 giờ | 72 | 25,20 USD |
| Một ngày theo tải giả định: 20 giờ × 2 GPU + 4 giờ × 3 GPU | 52 | 18,20 USD |

Với **51.840.000 request/ngày** ở trung bình 600 request/s, sơ bộ chi phí accelerator là `18,20 × 1.000 / 51.840.000 ≈ 0,00035108 USD/1.000 request`. Bảng dùng số giờ tải tròn để lập dự toán.

Phương án rẻ hơn giữ **1 T4 ngoài peak** và làm nóng 3 T4 trước ca peak. Mức dùng giảm còn `20 × 1 + 4 × 3 = 32 GPU-giờ/ngày`, tương đương **11,20 USD/ngày**, tiết kiệm **7 USD/ngày** phần GPU. Đánh đổi là mất dư thừa GPU ở thấp điểm và phải chuyển sang làn thủ công trong khoảng Pod khởi động nếu T4 duy nhất gặp lỗi.
