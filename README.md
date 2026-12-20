# IMU-DAQ: Custom Linux IIO Driver for MPU6500 on Orange Pi Zero (Yocto Scarthgap)

**Đồ án môn học Kỹ thuật Máy tính (`CO4041`)** — Lớp L01, Nhóm B, HK261, Trường Đại học Bách Khoa – ĐHQG TP.HCM (HCMUT).  
**Giảng viên hướng dẫn:** TS. Phan Trần Minh Khuê.

## Thành viên nhóm
- **Nguyễn Thanh Giang** (`2310828`) — Phần cứng, Bo mạch Orange Pi Zero & Thực nghiệm Quạt
- **Phạm Minh Đức** (`2310797`) — Embedded Linux (Yocto), Custom Kernel Driver (`mpu6500_imudaq`) & Benchmark A/B
- **Võ Đặng Thanh Bình** (`2310316`) — Khảo sát tài liệu, đối chiếu dữ liệu & Tổng hợp báo cáo LaTeX

## Cấu trúc kho mã nguồn
- `yocto/meta-imudaq/`: Layer Yocto tùy biến (`scarthgap`, Linux `6.6.85`, driver `mpu6500_imudaq` 505 LOC, gói ứng dụng `imu-collector`, ảnh `imudaq-image`).
- `yocto/conf-sample/`: Tệp cấu hình mẫu `bblayers.conf`, `local.conf` và kiểm kê gói bản build cuối `imudaq-image-20261211173131.manifest`.
- `board-scripts/`: Kịch bản chạy trực tiếp trên Orange Pi Zero phục vụ đối chứng A/B (`switch_driver.sh`, `imu-bench-capture.py`).
- `host-analysis/`: Kịch bản benchmark A/B (`run_ab_benchmark.sh`), phân tích Timestamp Jitter/ECDF (`qc_analyzer.py`), giám sát quạt (`fan_monitor.py`, `fan_fft_eval.py`, `thresholds.json`), 59 tệp CSV thực nghiệm, log thử bền 10 phút (`stability_10m.log`) và biểu đồ.
- `report/`: Mã nguồn LaTeX hoàn chỉnh (`main.tex`, `content/ch1..ch6.tex`, `appendix.tex`, 25 hình ảnh) và bản báo cáo PDF cuối ([DAGD1_2310316_2310797_2310828.pdf](report/DAGD1_2310316_2310797_2310828.pdf), 111 trang).

*(Ảnh đĩa khởi động `imudaq-image-orange-pi-zero.rootfs-20261211173131.wic.gz` dung lượng 142 MB và 5 video thực nghiệm `.mp4` được đính kèm tại mục **Releases** của repository.)*

## Tóm tắt kết quả nổi bật
| Hạng mục | Kết quả định lượng |
| :--- | :--- |
| **Quy mô Custom Kernel Driver** | **2 tệp / 505 LOC** (`mpu6500_imudaq.ko` = 11,588 B) — gọn hơn **7.86×** so với mainline `inv_mpu6050` (11 tệp / 3,969 LOC); bỏ lớp `iio_trigger` & bus phụ `i2c-1`, tắt cứng Gyroscope, xuất thuộc tính RW `fifo_overflow_count` trên `sysfs`. |
| **Đối chứng A/B (24 lượt)** | CPU tương đương mainline (`9.98 ± 0.27%` vs `9.84 ± 0.41%` @ 100 Hz; `19.63 ± 0.77%` vs `19.33 ± 0.74%` @ 200 Hz); tần số thực `101.71 / 203.42 Hz` (`+1.71%`, nằm trong dung sai `±2%` PLL MPU6500); ghi nhận thẳng thắn đánh đổi Timestamp Jitter `Idle` của v1 bottom-half (`3.95–4.51 ms`) và hướng nâng cấp top-half v2. |
| **Thử bền 10 phút @ 200 Hz (100% CPU)** | Thu đủ **122,065 mẫu** trong `599.96 s` (`203.45 Hz`), **`fifo_overflow_count = 0`**, hoạt động ổn định qua `211,382` xung ngắt `PA6 / IRQ 45`. |
| **Giám sát rung động quạt (35 CSV)** | Kết hợp $RMS_{3D}$ khử DC và phổ **FFT 1×** (15–25 Hz) nâng tách biệt `SLIGHT / NORMAL` từ **1.22×** lên **14.8×**; đạt **20/20 (100%)** Hold-out độc lập, **35/35 (100%)** Stratified 5-Fold CV, `0` mẫu cắt đỉnh (`max |a| = 3.804 g = 95.1%` thang `±4g`). |

## Tái lập nhanh
### 1. Chạy phân tích benchmark A/B và kiểm định quạt (Python 3 + NumPy/Matplotlib)
```bash
# Lien ket thu muc host-analysis vao ~/imu-daq-host de khop duong dan script
ln -sfn "$PWD/host-analysis" ~/imu-daq-host
python3 ~/imu-daq-host/analysis/qc_analyzer.py
python3 ~/imu-daq-host/analysis/fan_fft_eval.py
```

### 2. Biên dịch lại báo cáo PDF bằng Podman (TeX Live)
```bash
cd report
podman run --rm -v "$PWD:/workdir:Z" -w /workdir docker.io/texlive/texlive:latest \
  bash -c "pdflatex -interaction=nonstopmode main.tex && pdflatex -interaction=nonstopmode main.tex && pdflatex -interaction=nonstopmode main.tex"
```

### 3. Các phiên bản Yocto Scarthgap sử dụng để build `imudaq-image`
- `poky` (`scarthgap`): `4fb7016a07507683359ebd620f1951fd5ea44bfa` (BitBake `2.8.1`, Poky `5.0.21`)
- `meta-sunxi` (`scarthgap`): `5d0f71905afaa8a278ab44f47737e42131c4719f` (Linux `6.6.85`)
- `meta-arm` (`scarthgap`): `0a4b911d9fd63ab29c4532a907fae3282dbdcfe4`
- `meta-openembedded` (`scarthgap`): `0f00f8b9a21950640da8c5707343e5540133f86e`
