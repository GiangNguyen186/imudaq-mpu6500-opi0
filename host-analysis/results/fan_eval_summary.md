# Đánh giá Rung động Quạt: Tách tập, 5-Fold CV, Kiểm tra Clipping & Phổ FFT 1×

## 1. Thống kê toàn bộ 35 tệp CSV (miền thời gian RMS_3D, Clipping ±4g & phổ FFT 1×)

| Trạng thái | Số tệp | RMS_3D [min–max] (g) | RMS_3D TB ± SD (g) | Biên độ đỉnh 1× [15–25 Hz] (g) | Tần số đỉnh 1× (Hz) | Đỉnh |a| max (g) (% FS ±4g) | Mẫu bão hòa (≥3.99g) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `OFF` | 7 | 0.0043–0.0046 | 0.0045 ± 0.0001 | 0.0003–0.0005 (TB 0.0004) | 16.40–23.88 | 1.0637 (26.6%) | 0 |
| `NORMAL` | 11 | 0.4000–0.4381 | 0.4133 ± 0.0101 | 0.0143–0.0221 (TB 0.0188) | 17.60–24.74 | 1.2258 (30.6%) | 0 |
| `SLIGHT` | 11 | 0.4941–0.5406 | 0.5061 ± 0.0131 | 0.1676–0.3635 (TB 0.2790) | 20.82–21.49 | 1.3562 (33.9%) | 0 |
| `SEVERE` | 6 | 1.4828–1.5411 | 1.5066 ± 0.0245 | 0.8002–1.3431 (TB 1.0869) | 19.50–20.09 | 3.8037 (95.1%) | 0 |

## 2. So sánh độ tách biệt giữa NORMAL và SLIGHT (Thời gian vs Tần số)
- **Miền thời gian (`RMS_3D`):** tỷ số trung bình `SLIGHT / NORMAL` = **1.22×** (tỷ số biên gần nhất `min(SLIGHT)/max(NORMAL)` = **1.13×**, khoảng cách chỉ `+0.0560 g`).
- **Miền tần số (đỉnh 1× FFT trong 15–25 Hz):** tỷ số trung bình `SLIGHT / NORMAL` = **14.8×** (tỷ số biên gần nhất `min(SLIGHT)/max(NORMAL)` = **7.6×**, từ max `0.0221 g` lên min `0.1676 g`).
- **Chuyển dịch tần số quay do tải lệch tâm:** `SLIGHT` đạt đỉnh 1× ở `21.02 Hz` (~`1261 RPM`), sang `SEVERE` giảm nhẹ còn `19.78 Hz` (~`1187 RPM`) do tăng mô-men cản khí động và trọng lượng đồng xu.

## 3. Đánh giá phân loại tách tập độc lập & Stratified 5-Fold CV
- **Tách tập Hold-out (15 tệp Hiệu chuẩn / 20 tệp Kiểm tra chưa thấy gồm 16 tệp main + 4 tệp demo):**
  - Tập hiệu chuẩn (15 tệp): `off_04.csv, off_1.csv, off_2.csv, normal_01.csv, normal_02.csv, normal_03.csv, normal_04.csv, normal_05.csv, slight_01.csv, slight_02.csv, slight_03.csv, slight_04.csv, slight_05.csv, severe_01.csv, severe_02.csv`
  - Ngưỡng `RMS_3D` từ tập hiệu chuẩn: `T0 = 0.20954 g`, `T1 = 0.46087 g`, `T2 = 1.01011 g` → Độ chính xác trên 20 tệp kiểm tra độc lập: **20/20 (100.0%)**
  - Ngưỡng `FFT 1×` từ tập hiệu chuẩn: `F0 = 0.01020 g`, `F1 = 0.15338 g`, `F2 = 0.67660 g` → Độ chính xác trên 20 tệp kiểm tra độc lập: **20/20 (100.0%)**
- **Stratified 5-Fold Cross-Validation (toàn bộ 35 tệp, tính lại ngưỡng độc lập trong từng fold):**
  - `RMS_3D`: **35/35 (100.0%)** | Confusion Matrix diag = `[7, 11, 11, 6]`
  - `FFT 1×`: **35/35 (100.0%)** | Confusion Matrix diag = `[7, 11, 11, 6]`
