# IMU-DAQ: Custom Linux IIO Driver for MPU6500 on Orange Pi Zero (Yocto Scarthgap)

Đồ án môn học Kỹ thuật Máy tính (CO4041) — HK261, ĐH Bách Khoa TP.HCM (HCMUT).

## Thành viên nhóm
- **Nguyễn Thanh Giang** (`2310828`) — Phần cứng, Bo mạch Orange Pi Zero & Thực nghiệm Quạt
- **Phạm Minh Đức** (`2310797`) — Embedded Linux (Yocto), Custom Kernel Driver (`mpu6500_imudaq`) & Benchmark A/B
- **Võ Đặng Thanh Bình** (`2310316`) — Khảo sát tài liệu, đối chiếu dữ liệu & Tổng hợp báo cáo LaTeX

## Cấu trúc kho mã nguồn
- `yocto/meta-imudaq/`: Layer Yocto tùy biến (`scarthgap`, Linux `6.6.85`, driver `mpu6500_imudaq` 505 LOC, `imu-collector`, `imudaq-image`).
- `yocto/conf-sample/`: Tệp cấu hình mẫu `bblayers.conf` và `local.conf`.
- `board-scripts/`: Script chạy trực tiếp trên Orange Pi Zero (`switch_driver.sh`, `imu-bench-capture.py`).
- `host-analysis/`: Kịch bản benchmark A/B, phân tích Timestamp Jitter/ECDF, `fan_monitor.py`, `fan_fft_eval.py`, 59 tệp CSV thực nghiệm và biểu đồ.
- `report/`: Mã nguồn LaTeX báo cáo hoàn chỉnh và bản PDF cuối.

*(Ảnh đĩa `.wic.gz` 142 MB và 5 video thực nghiệm `.mp4` được đính kèm tại mục **Releases** của repository.)*
