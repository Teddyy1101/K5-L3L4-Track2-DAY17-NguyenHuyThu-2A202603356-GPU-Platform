# Stack GPU của phiên đo S1

Các số liệu dưới đây lấy từ [bản ghi môi trường Colab](../../results/env.json). `env.json` và [benchmark baseline](../../results/s1/bench_baseline.json) có cùng mã nhận diện node. Runtime nhận GPU qua PyTorch (`cuda_available: true`).

```text
NVIDIA Tesla T4 · 15.360 MiB VRAM · compute capability 7.5 (sm_75)
    ↓
Driver NVIDIA 580.82.07
    ↓
CUDA 13.0 trong bản PyTorch · cuDNN 92800 (giá trị ghi trong env.json)
    ↓
PyTorch 2.14.1+cu130 · Python 3.13.16
```

Phiên đo dùng Linux `6.6.159+` trên `x86_64`, với 2 CPU logic mà runtime báo cáo.

## Hai câu hỏi về tương thích CUDA

1. Nếu dùng wheel PyTorch build cho phiên bản CUDA mới hơn mức driver hỗ trợ, thông báo lỗi có thể là gì và lỗi nằm ở tầng nào?

   Khi CUDA runtime mà wheel sử dụng vượt mức driver hỗ trợ, bước khởi tạo CUDA có thể nhận mã `cudaErrorInsufficientDriver`. PyTorch có thể hiển thị thông báo `The NVIDIA driver on your system is too old`. Lỗi xảy ra ở chỗ **CUDA runtime làm việc với driver NVIDIA trên máy chủ**. [Mã lỗi CUDA Runtime](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html) · [Cách PyTorch báo lỗi](https://github.com/pytorch/pytorch/blob/main/c10/cuda/CUDAFunctions.cpp#L32-L55)

2. Nếu image chỉ build cho `sm_90`, điều gì xảy ra khi chạy trên Tesla T4 của phiên đo này?

   Tesla T4 có compute capability 7.5 (`sm_75`). Nếu image chỉ chứa kernel biên dịch cho `sm_90`, runtime sẽ thiếu mã kernel tương thích khi chạy phép tính trên T4. Lượt gọi kernel có thể lỗi `cudaErrorNoKernelImageForDevice`. Image cần cung cấp kernel hỗ trợ `sm_75` hoặc PTX tương thích với T4 mà driver có thể biên dịch khi chạy. [Compute capability của các GPU](https://developer.nvidia.com/cuda/gpus) · [Hướng dẫn tương thích Turing](https://docs.nvidia.com/cuda/turing-compatibility-guide/) · [Mã lỗi CUDA Runtime](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__TYPES.html)
