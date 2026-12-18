# Kết quả Benchmark A/B chuẩn hóa theo chu kỳ thực đo

| Driver | Tần số | Tải | Mẫu TB | Tần số thực (Hz) | Δt TB (ms) | σ(Δt) (ms) | CPU (%) | Jitter p99* (ms) | Jitter p99 danh định (ms) | Δt max (ms) | Δt < 0 | Overflow |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `mainline` | 100 Hz | idle | 3048.7 | 101.59 | 9.843 | 0.042 | 9.84 ± 0.41 | 0.068 ± 0.002 | 0.200 | 10.000 | 0 | N/A |
| `custom` | 100 Hz | idle | 3051.3 | 101.71 | 9.832 | 1.313 | 9.98 ± 0.27 | 3.950 ± 0.055 | 3.970 | 15.619 | 0 | 0 |
| `mainline` | 100 Hz | loaded | 3046.3 | 101.70 | 9.833 | 0.019 | 50.50 ± 0.01 | 0.023 ± 0.017 | 0.191 | 10.200 | 0 | N/A |
| `custom` | 100 Hz | loaded | 3049.7 | 101.72 | 9.831 | 0.211 | 50.43 ± 0.00 | 0.608 ± 0.301 | 0.776 | 10.000 | 0 | 0 |
| `mainline` | 200 Hz | idle | 6102.3 | 202.75 | 4.932 | 0.027 | 19.33 ± 0.74 | 0.037 ± 0.002 | 0.100 | 4.981 | 0 | N/A |
| `custom` | 200 Hz | idle | 6101.3 | 203.42 | 4.916 | 1.943 | 19.63 ± 0.77 | 4.514 ± 0.107 | 4.503 | 11.185 | 29 | 0 |
| `mainline` | 200 Hz | loaded | 6102.3 | 203.44 | 4.916 | 0.006 | 50.97 ± 0.03 | 0.016 ± 0.000 | 0.100 | 5.100 | 0 | N/A |
| `custom` | 200 Hz | loaded | 6102.7 | 203.43 | 4.916 | 0.127 | 50.82 ± 0.06 | 0.302 ± 0.142 | 0.386 | 5.547 | 0 | 0 |

*Ghi chú: `Jitter p99*` được tính theo chu kỳ trung bình thực đo `p99(|Δt - mean(Δt)|)` để loại bỏ sai số hệ thống `+1.7%` của bộ dao động nội MPU6500.*

## Thử bền 10 phút dưới tải 100% CPU (Custom 200 Hz)
- Tổng mẫu: `122,065` | Thời lượng: `599.96 s` | Tần số hiệu dụng: `203.45 Hz` | `fifo_overflow_count = 0`
- Chu kỳ thực đo: `mean(Δt) = 4.9151 ms`, `std(Δt) = 0.2315 ms`, `p50(Δt) = 5.0000 ms`
- Timestamp Jitter chuẩn hóa: `p99(|Δt - mean(Δt)|) = 0.8358 ms`, `Δt_max = 8.8429 ms`, `Δt_min = -2.9987 ms`
- Số bước `Δt < 0` do nội suy lùi giữa hai lô liền kề: `13` / `122,064` (`0.0107%`)
