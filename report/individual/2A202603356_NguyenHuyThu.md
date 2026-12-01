# Báo cáo cá nhân · Lab 17

## 1. Thông tin học viên

- **Họ và tên** Nguyễn Huy Thứ
- **MSSV** 2A202603356
- **Lớp** H201
- **Email** 26ai.thunh@vinuni.edu.vn
- **Repo bài nộp** [K5-L3L4-Track2-DAY17-NguyenHuyThu-2A202603356-GPU-Platform](https://github.com/Teddyy1101/K5-L3L4-Track2-DAY17-NguyenHuyThu-2A202603356-GPU-Platform)
- **Ngày học Day17** 01/12/2026
- **S1** Google Colab, Tesla T4, Python 3.13.16, PyTorch 2.14.1+cu130. Dùng benchmark GPU thật. [Môi trường S1](../../results/env.json)
- **S2** Windows 11, Python 3.14.10, 12 CPU logic được báo cáo và 8 worker được chọn cho matrix. [Môi trường S2](../../results/local.json)

## 2. Tóm tắt cách làm

Lab đi từ baseline một GPU đến đo song song trên laptop, rồi dùng throughput và cold start để thiết kế vận hành. S1 đo ResNet-18 trên T4 và thử batch size cùng worker nạp dữ liệu. S2 lưu dự đoán trước matrix, sửa `spawn` và async, đo scaling W1, rồi so hai autoscaler trên cùng trace. S3 dùng kết quả đó để sizing dịch vụ phân loại ảnh LogiX-VN cho 100 camera. Repo có bằng chứng kỹ thuật cho CP1–CP5. Bằng chứng S2 autoscale đến từ mô phỏng, còn S3 gồm thiết kế, dự toán và manifest để kiểm tính nhất quán.

## 3. Kết quả và bằng chứng

### S1 — GPU

Profile baseline đo median **5,92 ms chờ dữ liệu** và **17,03 ms truyền dữ liệu + tính toán**. Cả ba lượt tối ưu đạt agreement 100%. `workers2` làm throughput inference giảm từ 1.642 xuống 1.005 ảnh/s. Tag export `train_batch32` đạt **1.075 ảnh/s train** và **2.321,41 ảnh/s inference**, với p95 batch **4,35 ms**. [STACK](../../submission/s1/STACK.md) · [OPTIMISE](../../submission/s1/OPTIMISE.md) · [Profile baseline](../../results/s1/profile_baseline_summary.json) · [Export S1](../../results/s1.json)

Các mốc code được lưu sau khi đo và khớp mã băm ghi trong benchmark. `701f22e` lưu [baseline](../../results/s1/bench_baseline.json), `c36d5ea` lưu [workers2](../../results/s1/bench_workers2.json), `85c7574` lưu [infer_batch32](../../results/s1/bench_infer_batch32.json) và `5dab675` lưu [train_batch32](../../results/s1/bench_train_batch32.json).

### S2 — Cụm worker

- **CP3.** Commit `08b197b` lưu chín dự đoán trước matrix. Commit `898f5d6` lưu bản sửa spawn, executor và kết quả đo. Matrix đạt **12/12 ô**. W1 chạy 8 process đạt **2,21×** so với 1 process. Fit Amdahl cho phần tuần tự hiệu dụng **34,9%**. [Dự đoán](../../submission/s2/predictions.yaml) · [Demo spawn](../../lab/s2/demo_spawn.py) · [Matrix](../../results/s2/matrix.json) · [Scaling W1](../../results/s2/scale_w1_processes.json)
- **CP4.** Commit `6ebeec6` lưu shard và queue policy. Shard xử lý đúng một lần **6.000/6.000** kiện với imbalance **1,03×**. Trên cùng trace, queue policy giảm p95 chờ **190 s xuống 2 s** và chi phí mô phỏng **40.694 xuống 480**. [Shard](../../results/s2/shard.json) · [Policy CPU](../../results/s2/autoscale_cpu_sim.json) · [Policy queue](../../results/s2/autoscale_queue_sim.json) · [FINDINGS](../../submission/s2/FINDINGS.md) · [Export S2](../../results/s2.json)

### S3 — Thiết kế scale

**LogiX-VN Parcel Classifier** giả định 100 camera, peak **2.400 request/s** và SLO **p95 100 ms** từ gateway đến phản hồi. Thiết kế cần **6 replica gateway và 3 T4 ở peak**, duy trì tối thiểu 2 T4 ngoài peak. Tám mục trong `DESIGN.md` trình bày tải, nút thắt, sizing, kiến trúc, GPU, manifest, failure mode và chi phí. [Thiết kế](../../submission/s3/DESIGN.md) · [Số liệu YAML](../../submission/s3/design.yaml)

Manifest tầng inference gồm [Deployment và quota](../../submission/s3/manifests/01-gpu-deployment.yaml), [Service](../../submission/s3/manifests/02-gpu-service.yaml), [HPA](../../submission/s3/manifests/03-gpu-autoscaler.yaml) và [PodDisruptionBudget](../../submission/s3/manifests/04-gpu-pdb.yaml).

## 4. Quyết định kỹ thuật

- **Chọn `train_batch32` để export.** Lượt này tăng throughput train lên 1,30× baseline và vẫn đạt inference 1,41×. Cold start đo được 0,193 s. [So sánh các lượt S1](../../submission/s1/OPTIMISE.md)
- **Scale theo queue và giữ công suất Ready.** Hai policy mô phỏng chạy cùng tải và cold start. Queue dùng thêm 205 worker-giây để giảm thời gian chờ và khoản phạt trong hàm chi phí. Với cold start dài, cần giữ hoặc khởi động trước công suất phục vụ. [Phân tích CP4](../../submission/s2/FINDINGS.md)
- **Con số vấn đáp là 3 T4 ở peak.** Từ 2.321,41 ảnh/s đo trên T4, dùng 1.500 request/s mỗi replica làm giả định sizing, rồi áp hệ số sử dụng 0,70. `ceil(2.400 / (1.500 × 0,70)) = 3`. Nếu tải đo lại cho thấy mỗi GPU chỉ đạt 1.100 request/s, số replica theo cùng công thức tăng lên 4. [Sizing và giả định](../../submission/s3/DESIGN.md)

## 5. Khó khăn và cách xử lý

- Colab đổi runtime khiến một lượt thiếu GPU hoặc mất `data/cifar10k.npz`. Phiên T4 tiếp theo đã chạy lại bước tạo dữ liệu, baseline và các lượt thử. `config` và mã băm trong JSON dùng để đối chiếu đúng code cho từng tag. [Benchmark của phiên đã đồng bộ](../../results/s1/bench_baseline.json)
- Matrix starter chỉ chạy 8/12 ô do lambda cục bộ không pickle được với `spawn` và W3 async chưa có triển khai. Hàm cấp module, main guard và giới hạn coroutine bằng semaphore đưa matrix lên 12/12. [Phân tích CP3](../../submission/s2/FINDINGS.md)
- Shard starter có kiện thiếu và trùng vì các process dùng hash chuỗi khác nhau, đồng thời khóa theo kho làm tải lệch. Mã kiện đầy đủ và digest ổn định đưa imbalance về 1,03×. [Phân tích CP4](../../submission/s2/FINDINGS.md)

## 6. Tự đánh giá

`status` đạt **14/14** mục và `s3 check` đạt **19/19**. Lượt `grade` công khai đạt **61/67 điểm script**, gồm S1 **19/25**, S2 **30/30** và S3 **12/12**. Mức thiếu ở S1 liên quan ngưỡng speed-up GPU còn tạm thời. Đây là kết quả tự kiểm công khai. Điểm TA và kết quả trên seed ẩn do khâu chấm chính thức xác định. [Kết quả chấm thử](../../results/score_public.json) · [Rubric](../../RUBRIC.md)

ChatGPT/Codex hỗ trợ gợi ý thao tác, đối chiếu mã băm, sửa code S2, chạy benchmark Windows và viết tài liệu phân tích, thiết kế, báo cáo. Benchmark S1 do học viên chạy trên Colab. Các JSON lưu trong repo đến từ lệnh benchmark và checker. Thiết kế dùng giả định công suất, latency và giá. Các số đo S1/S2 dẫn nguồn riêng trong từng mục để có thể đối chiếu.

## 7. Tài liệu tham khảo

- Nguồn dữ liệu CIFAR-10 và phương pháp chuẩn bị ảnh cho benchmark. [Script chuẩn bị dữ liệu](../../lab/s1/prepare_data.py)
- Kiến trúc GPU, tương thích CUDA và báo lỗi khởi tạo. [NVIDIA CUDA GPU Compute Capability](https://developer.nvidia.com/cuda/gpus) · [CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html) · [PyTorch CUDAFunctions](https://github.com/pytorch/pytorch/blob/main/c10/cuda/CUDAFunctions.cpp)
- Lập lịch GPU, probe và scale theo external metric. [Kubernetes GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/) · [Probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/) · [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- Đơn giá tham chiếu NVIDIA T4 dùng trong dự toán CP5. [Compute Engine GPU pricing](https://cloud.google.com/products/compute/gpus-pricing?hl=en)
