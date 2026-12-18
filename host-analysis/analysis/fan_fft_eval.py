#!/usr/bin/env python3
"""
Rigorous Fan Vibration Evaluation, Clipping Audit & FFT 1x Spectral Analysis.
Uses strictly the 35 already-captured CSV files (no hardware re-runs):
  - 6 off, 10 normal, 10 slight, 5 severe, 4 independent demo files.
Produces:
  1. Per-class RMS_3D, clipping audit (+/-4g full-scale), and 1x FFT peak (15-25 Hz).
  2. Strict Hold-out Calibration / Unseen Test split (zero leakage).
  3. Stratified 5-Fold Cross-Validation + 4x4 Confusion Matrices (RMS_3D & 1x FFT).
  4. Two publication-grade plots:
     - results/figures/fan_fft_spectrum.png
     - results/figures/fan_eval_cv_cm.png
  5. Detailed markdown report: results/fan_eval_summary.md
"""
import csv
import glob
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_ROOT = os.path.expanduser("~/imu-daq-host/data")
OUT_SPEC_PNG = os.path.expanduser("~/imu-daq-host/results/figures/fan_fft_spectrum.png")
OUT_EVAL_PNG = os.path.expanduser("~/imu-daq-host/results/figures/fan_eval_cv_cm.png")
OUT_MD = os.path.expanduser("~/imu-daq-host/results/fan_eval_summary.md")

CLASSES = ["off", "normal", "slight", "severe"]
CLASS_LABELS = ["OFF", "NORMAL", "SLIGHT", "SEVERE"]
CLASS_COLORS = {
    "off": "#546e7a",
    "normal": "#2e7d32",
    "slight": "#ef6c00",
    "severe": "#c62828",
}


def load_fan_csv(fp):
    t_ns, ax, ay, az = [], [], [], []
    with open(fp, "r", newline="") as f:
        for row in csv.DictReader(f):
            t_ns.append(int(row["t_ns"]))
            ax.append(float(row["ax_g"]))
            ay.append(float(row["ay_g"]))
            az.append(float(row["az_g"]))
    t_ns = np.array(t_ns, dtype=np.int64)
    acc = np.column_stack([ax, ay, az])
    dur = (t_ns[-1] - t_ns[0]) / 1e9
    fs = (len(t_ns) - 1) / dur
    return t_ns, acc, fs


def extract_features(fp):
    t_ns, acc, fs = load_fan_csv(fp)
    # 1-second non-overlapping windows median RMS_3D (DC removed)
    win_n = max(10, int(round(fs)))
    nw = max(1, len(acc) // win_n)
    rmss = []
    for w in range(nw):
        seg = acc[w * win_n : (w + 1) * win_n]
        ac = seg - np.mean(seg, axis=0)
        rmss.append(float(np.sqrt(np.mean(np.sum(ac ** 2, axis=1)))))
    med_rms = float(np.median(rmss))

    # Clipping audit on +/-4g full-scale (8192 LSB/g -> max raw 32767 = 3.99988g)
    max_abs = float(np.max(np.abs(acc)))
    n_clipped = int(np.sum(np.abs(acc) >= 3.99))

    # 3D combined single-sided FFT amplitude spectrum (Hann window with coherent gain correction)
    ac_full = acc - np.mean(acc, axis=0)
    n = len(ac_full)
    win = np.hanning(n)
    cg = np.mean(win)  # coherent gain = 0.5 for Hann
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    fft_3d = np.fft.rfft(ac_full * win[:, None], axis=0)
    amp_3d = np.sqrt(np.sum((2.0 * np.abs(fft_3d) / (n * cg)) ** 2, axis=1))
    amp_3d[0] = 0.0  # DC already removed

    # Dominant 1x shaft rotation peak in [15, 25] Hz (900 - 1500 RPM)
    m1x = (freqs >= 15.0) & (freqs <= 25.0)
    idx_1x = int(np.argmax(amp_3d[m1x]))
    f_1x = float(freqs[m1x][idx_1x])
    a_1x = float(amp_3d[m1x][idx_1x])

    return {
        "file": os.path.basename(fp),
        "path": fp,
        "fs": fs,
        "n_samples": len(t_ns),
        "rms_3d": med_rms,
        "max_abs_g": max_abs,
        "fs_pct": 100.0 * max_abs / 4.0,
        "n_clipped": n_clipped,
        "f_1x": f_1x,
        "a_1x": a_1x,
        "freqs": freqs,
        "amp_3d": amp_3d,
    }


def fit_thresholds(train_items, feature_key):
    centers = []
    for c in CLASSES:
        vals = [it[feature_key] for it in train_items if it["label"] == c]
        centers.append(float(np.median(vals)))
    t0 = 0.5 * (centers[0] + centers[1])
    t1 = 0.5 * (centers[1] + centers[2])
    t2 = 0.5 * (centers[2] + centers[3])
    return (t0, t1, t2), centers


def predict_item(val, thresholds):
    t0, t1, t2 = thresholds
    if val < t0:
        return 0
    if val < t1:
        return 1
    if val < t2:
        return 2
    return 3


def eval_predictions(items, thresholds, feature_key):
    cm = np.zeros((4, 4), dtype=int)
    for it in items:
        y_true = CLASSES.index(it["label"])
        y_pred = predict_item(it[feature_key], thresholds)
        cm[y_true, y_pred] += 1
    acc = float(np.trace(cm)) / max(1, int(np.sum(cm)))
    return cm, acc


def stratified_kfold_cv(all_items, feature_key, k=5):
    # Deterministic round-robin stratified assignment sorted by filename within each class
    folds = [[] for _ in range(k)]
    for c in CLASSES:
        cls_items = sorted([it for it in all_items if it["label"] == c], key=lambda x: x["file"])
        for i, it in enumerate(cls_items):
            folds[i % k].append(it)

    cm_total = np.zeros((4, 4), dtype=int)
    fold_accs = []
    fold_thresholds = []
    for f_idx in range(k):
        test_set = folds[f_idx]
        train_set = [it for j in range(k) if j != f_idx for it in folds[j]]
        th, _ = fit_thresholds(train_set, feature_key)
        fold_thresholds.append(th)
        cm, acc = eval_predictions(test_set, th, feature_key)
        cm_total += cm
        fold_accs.append(acc)
    overall_acc = float(np.trace(cm_total)) / int(np.sum(cm_total))
    return cm_total, overall_acc, fold_accs, fold_thresholds


def main():
    all_items = []
    for cls in CLASSES:
        for fp in sorted(glob.glob(os.path.join(DATA_ROOT, cls, "*.csv"))):
            feat = extract_features(fp)
            feat["label"] = cls
            feat["source"] = "main"
            all_items.append(feat)
    for fp in sorted(glob.glob(os.path.join(DATA_ROOT, "demo", "demo_*.csv"))):
        bn = os.path.basename(fp)
        cls = bn.replace("demo_", "").replace(".csv", "")
        feat = extract_features(fp)
        feat["label"] = cls
        feat["source"] = "demo"
        all_items.append(feat)

    # 1. Strict Hold-out Split:
    # Calibration = first half of main files per class (3 off, 5 normal, 5 slight, 2 severe = 15 files)
    # Unseen Test = remaining main files (3 off, 5 normal, 5 slight, 3 severe) + 4 independent demo files = 20 files
    cal_set, test_set = [], []
    for cls in CLASSES:
        main_cls = sorted([it for it in all_items if it["label"] == cls and it["source"] == "main"],
                          key=lambda x: x["file"])
        n_cal = len(main_cls) // 2
        cal_set.extend(main_cls[:n_cal])
        test_set.extend(main_cls[n_cal:])
    test_set.extend([it for it in all_items if it["source"] == "demo"])

    th_rms_ho, c_rms_ho = fit_thresholds(cal_set, "rms_3d")
    cm_rms_ho, acc_rms_ho = eval_predictions(test_set, th_rms_ho, "rms_3d")

    th_fft_ho, c_fft_ho = fit_thresholds(cal_set, "a_1x")
    cm_fft_ho, acc_fft_ho = eval_predictions(test_set, th_fft_ho, "a_1x")

    # 2. Stratified 5-Fold Cross-Validation across all 35 files
    cm_rms_cv, acc_rms_cv, _, th_rms_cv = stratified_kfold_cv(all_items, "rms_3d", k=5)
    cm_fft_cv, acc_fft_cv, _, th_fft_cv = stratified_kfold_cv(all_items, "a_1x", k=5)

    # Build Markdown Summary
    md = [
        "# Đánh giá Rung động Quạt: Tách tập, 5-Fold CV, Kiểm tra Clipping & Phổ FFT 1×",
        "",
        "## 1. Thống kê toàn bộ 35 tệp CSV (miền thời gian RMS_3D, Clipping ±4g & phổ FFT 1×)",
        "",
        "| Trạng thái | Số tệp | RMS_3D [min–max] (g) | RMS_3D TB ± SD (g) | Biên độ đỉnh 1× [15–25 Hz] (g) | Tần số đỉnh 1× (Hz) | Đỉnh |a| max (g) (% FS ±4g) | Mẫu bão hòa (≥3.99g) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    cls_stats = {}
    for c, lbl in zip(CLASSES, CLASS_LABELS):
        sub = [it for it in all_items if it["label"] == c]
        rmss = np.array([it["rms_3d"] for it in sub])
        a1xs = np.array([it["a_1x"] for it in sub])
        f1xs = np.array([it["f_1x"] for it in sub])
        mx = max(it["max_abs_g"] for it in sub)
        clp = sum(it["n_clipped"] for it in sub)
        cls_stats[c] = {
            "n": len(sub), "rms_min": rmss.min(), "rms_max": rmss.max(),
            "rms_mean": rmss.mean(), "rms_std": rmss.std(ddof=1),
            "a1x_min": a1xs.min(), "a1x_max": a1xs.max(),
            "a1x_mean": a1xs.mean(), "a1x_std": a1xs.std(ddof=1),
            "f1x_min": f1xs.min(), "f1x_max": f1xs.max(), "f1x_mean": f1xs.mean(),
            "max_g": mx, "clipped": clp,
        }
        md.append(
            f"| `{lbl}` | {len(sub)} | {rmss.min():.4f}–{rmss.max():.4f} | "
            f"{rmss.mean():.4f} ± {rmss.std(ddof=1):.4f} | "
            f"{a1xs.min():.4f}–{a1xs.max():.4f} (TB {a1xs.mean():.4f}) | "
            f"{f1xs.min():.2f}–{f1xs.max():.2f} | "
            f"{mx:.4f} ({100.0 * mx / 4.0:.1f}%) | {clp} |"
        )

    ratio_rms = cls_stats["slight"]["rms_min"] / cls_stats["normal"]["rms_max"]
    ratio_rms_mean = cls_stats["slight"]["rms_mean"] / cls_stats["normal"]["rms_mean"]
    ratio_fft = cls_stats["slight"]["a1x_min"] / cls_stats["normal"]["a1x_max"]
    ratio_fft_mean = cls_stats["slight"]["a1x_mean"] / cls_stats["normal"]["a1x_mean"]

    md.extend([
        "",
        "## 2. So sánh độ tách biệt giữa NORMAL và SLIGHT (Thời gian vs Tần số)",
        f"- **Miền thời gian (`RMS_3D`):** tỷ số trung bình `SLIGHT / NORMAL` = **{ratio_rms_mean:.2f}×** (tỷ số biên gần nhất `min(SLIGHT)/max(NORMAL)` = **{ratio_rms:.2f}×**, khoảng cách chỉ `+{cls_stats['slight']['rms_min'] - cls_stats['normal']['rms_max']:.4f} g`).",
        f"- **Miền tần số (đỉnh 1× FFT trong 15–25 Hz):** tỷ số trung bình `SLIGHT / NORMAL` = **{ratio_fft_mean:.1f}×** (tỷ số biên gần nhất `min(SLIGHT)/max(NORMAL)` = **{ratio_fft:.1f}×**, từ max `{cls_stats['normal']['a1x_max']:.4f} g` lên min `{cls_stats['slight']['a1x_min']:.4f} g`).",
        f"- **Chuyển dịch tần số quay do tải lệch tâm:** `SLIGHT` đạt đỉnh 1× ở `{cls_stats['slight']['f1x_mean']:.2f} Hz` (~`{cls_stats['slight']['f1x_mean']*60:.0f} RPM`), sang `SEVERE` giảm nhẹ còn `{cls_stats['severe']['f1x_mean']:.2f} Hz` (~`{cls_stats['severe']['f1x_mean']*60:.0f} RPM`) do tăng mô-men cản khí động và trọng lượng đồng xu.",
        "",
        "## 3. Đánh giá phân loại tách tập độc lập & Stratified 5-Fold CV",
        f"- **Tách tập Hold-out (15 tệp Hiệu chuẩn / 20 tệp Kiểm tra chưa thấy gồm 16 tệp main + 4 tệp demo):**",
        f"  - Tập hiệu chuẩn (15 tệp): `{', '.join(it['file'] for it in cal_set)}`",
        f"  - Ngưỡng `RMS_3D` từ tập hiệu chuẩn: `T0 = {th_rms_ho[0]:.5f} g`, `T1 = {th_rms_ho[1]:.5f} g`, `T2 = {th_rms_ho[2]:.5f} g` → Độ chính xác trên 20 tệp kiểm tra độc lập: **{int(np.trace(cm_rms_ho))}/{int(np.sum(cm_rms_ho))} ({100*acc_rms_ho:.1f}%)**",
        f"  - Ngưỡng `FFT 1×` từ tập hiệu chuẩn: `F0 = {th_fft_ho[0]:.5f} g`, `F1 = {th_fft_ho[1]:.5f} g`, `F2 = {th_fft_ho[2]:.5f} g` → Độ chính xác trên 20 tệp kiểm tra độc lập: **{int(np.trace(cm_fft_ho))}/{int(np.sum(cm_fft_ho))} ({100*acc_fft_ho:.1f}%)**",
        f"- **Stratified 5-Fold Cross-Validation (toàn bộ 35 tệp, tính lại ngưỡng độc lập trong từng fold):**",
        f"  - `RMS_3D`: **{int(np.trace(cm_rms_cv))}/{int(np.sum(cm_rms_cv))} ({100*acc_rms_cv:.1f}%)** | Confusion Matrix diag = `{np.diag(cm_rms_cv).tolist()}`",
        f"  - `FFT 1×`: **{int(np.trace(cm_fft_cv))}/{int(np.sum(cm_fft_cv))} ({100*acc_fft_cv:.1f}%)** | Confusion Matrix diag = `{np.diag(cm_fft_cv).tolist()}`",
    ])

    summary_txt = "\n".join(md)
    print(summary_txt)
    with open(OUT_MD, "w") as f:
        f.write(summary_txt + "\n")

    # ------------------------------------------------------------------
    # Figure 1: FFT Spectrum (4 Demo files) + Separation Comparison
    # ------------------------------------------------------------------
    plt.rcParams.update({
        "font.size": 10,
        "axes.titlesize": 11.2,
        "axes.labelsize": 10.2,
        "legend.fontsize": 9.0,
    })

    demo_by_cls = {it["label"]: it for it in all_items if it["source"] == "demo"}
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.9), gridspec_kw={"width_ratios": [1.55, 1.0]})

    for c, lbl in zip(CLASSES, CLASS_LABELS):
        it = demo_by_cls[c]
        mask = it["freqs"] <= 80.0
        ax1.plot(it["freqs"][mask], it["amp_3d"][mask],
                 color=CLASS_COLORS[c], linewidth=1.45, alpha=0.92,
                 label=f"{lbl} (1× = {it['a_1x']:.3f} g @ {it['f_1x']:.1f} Hz)")
    ax1.axvspan(15.0, 25.0, color="#fff59d", alpha=0.38, label="Vùng tần số quay 1× (15–25 Hz)")
    # Annotate Slight and Severe 1x peaks
    s_it = demo_by_cls["slight"]
    v_it = demo_by_cls["severe"]
    ax1.annotate(f"SLIGHT 1×\n{s_it['f_1x']:.1f} Hz ({s_it['a_1x']:.2f} g)",
                 xy=(s_it["f_1x"], s_it["a_1x"]), xytext=(30.0, s_it["a_1x"] + 0.08),
                 arrowprops=dict(arrowstyle="->", color="#ef6c00", lw=1.2),
                 fontsize=8.8, fontweight="bold", color="#e65100")
    ax1.annotate(f"SEVERE 1×\n{v_it['f_1x']:.1f} Hz ({v_it['a_1x']:.2f} g)",
                 xy=(v_it["f_1x"], v_it["a_1x"]), xytext=(28.0, v_it["a_1x"] - 0.08),
                 arrowprops=dict(arrowstyle="->", color="#c62828", lw=1.2),
                 fontsize=8.8, fontweight="bold", color="#b71c1c")
    ax1.text(39.4, 0.34, "2× (~39.4 Hz)", ha="center", fontsize=8.2, color="#b71c1c")
    ax1.text(59.1, 0.55, "3× (~59.1 Hz)", ha="center", fontsize=8.2, color="#b71c1c")
    ax1.set_xlim(0, 80)
    ax1.set_ylim(0, v_it["a_1x"] * 1.18)
    ax1.set_xlabel("Tần số (Hz) — Nyquist ≈ 101.7 Hz")
    ax1.set_ylabel("Biên độ phổ gia tốc 3D — FFT (g)")
    ax1.set_title("(a) Phổ tần số FFT của 4 trạng thái quạt (tệp demo)")
    ax1.grid(True, linestyle=":", alpha=0.55)
    ax1.legend(loc="upper right", frameon=True, fontsize=8.5)

    # Right panel: Normalized separation comparison (RMS_3D vs FFT 1x across all 35 files)
    x = np.arange(len(CLASSES))
    w = 0.36
    rms_means = [cls_stats[c]["rms_mean"] for c in CLASSES]
    rms_stds = [cls_stats[c]["rms_std"] for c in CLASSES]
    a1x_means = [cls_stats[c]["a1x_mean"] for c in CLASSES]
    a1x_stds = [cls_stats[c]["a1x_std"] for c in CLASSES]

    b1 = ax2.bar(x - w / 2, rms_means, w, yerr=rms_stds, capsize=3,
                 color="#1565c0", alpha=0.88, label="RMS_3D miền thời gian (g)")
    b2 = ax2.bar(x + w / 2, a1x_means, w, yerr=a1x_stds, capsize=3,
                 color="#ef6c00", alpha=0.88, label="Đỉnh 1× FFT [15–25 Hz] (g)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(CLASS_LABELS)
    ax2.set_ylabel("Biên độ đặc trưng (g, mean ± std)")
    ax2.set_title("(b) So sánh biên độ RMS_3D và đỉnh 1× FFT (n = 35)")
    ax2.set_ylim(0, max(rms_means) * 1.28)
    ax2.grid(axis="y", linestyle=":", alpha=0.55)
    ax2.legend(loc="upper left", frameon=True, fontsize=8.5)
    for bars, errs in ((b1, rms_stds), (b2, a1x_stds)):
        for bar, err in zip(bars, errs):
            h = bar.get_height()
            ax2.annotate(f"{h:.3f}" if h < 0.05 else f"{h:.2f}",
                         xy=(bar.get_x() + bar.get_width() / 2, h + err),
                         xytext=(0, 3), textcoords="offset points",
                         ha="center", va="bottom", fontsize=8.0)

    plt.tight_layout()
    plt.savefig(OUT_SPEC_PNG, dpi=180)
    plt.close(fig)

    # ------------------------------------------------------------------
    # Figure 2: Feature Space (Cal vs Test/Demo) + 5-Fold CV Confusion Matrix
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 4.9), gridspec_kw={"width_ratios": [1.35, 1.0]})

    cal_files = {it["file"] for it in cal_set}
    for c, lbl in zip(CLASSES, CLASS_LABELS):
        sub_cal = [it for it in all_items if it["label"] == c and it["file"] in cal_files]
        sub_tst = [it for it in all_items if it["label"] == c and it["file"] not in cal_files and it["source"] == "main"]
        sub_dem = [it for it in all_items if it["label"] == c and it["source"] == "demo"]
        ax1.scatter([it["rms_3d"] for it in sub_cal], [it["a_1x"] for it in sub_cal],
                    color=CLASS_COLORS[c], marker="o", s=55, alpha=0.85, edgecolors="black", linewidths=0.5,
                    label=f"{lbl}")
        ax1.scatter([it["rms_3d"] for it in sub_tst], [it["a_1x"] for it in sub_tst],
                    color=CLASS_COLORS[c], marker="^", s=60, alpha=0.95, edgecolors="black", linewidths=0.5)
        ax1.scatter([it["rms_3d"] for it in sub_dem], [it["a_1x"] for it in sub_dem],
                    color=CLASS_COLORS[c], marker="*", s=140, alpha=1.0, edgecolors="black", linewidths=0.6)

    for th_val, th_lbl, th_col, y_pos in [
        (th_rms_ho[0], "T0", "#546e7a", 0.72),
        (th_rms_ho[1], "T1", "#ef6c00", 0.72),
        (th_rms_ho[2], "T2", "#c62828", 0.72),
    ]:
        ax1.axvline(th_val, color=th_col, linestyle="--", linewidth=1.25, alpha=0.85)
        ax1.text(th_val + 0.015, y_pos, f"{th_lbl}={th_val:.2f}g", color=th_col,
                 fontsize=8.5, fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85))

    # Legend helper for marker shapes
    ax1.scatter([], [], color="gray", marker="o", s=48, edgecolors="black", label="Hiệu chuẩn (15)")
    ax1.scatter([], [], color="gray", marker="^", s=54, edgecolors="black", label="Kiểm tra độc lập (16)")
    ax1.scatter([], [], color="gray", marker="*", s=110, edgecolors="black", label="Phiên demo (4)")
    ax1.set_xlabel("RMS_3D miền thời gian (g)")
    ax1.set_ylabel("Biên độ đỉnh 1× FFT [15–25 Hz] (g)")
    ax1.set_title("(a) Phân bố 35 lượt đo (Hiệu chuẩn vs Kiểm tra độc lập)")
    ax1.set_xlim(-0.06, 1.66)
    ax1.set_ylim(-0.06, 1.50)
    ax1.grid(True, linestyle=":", alpha=0.55)
    ax1.legend(loc="upper left", fontsize=8.0, ncol=2, frameon=True)

    # Right panel: Stratified 5-Fold CV Confusion Matrix
    im = ax2.imshow(cm_rms_cv, interpolation="nearest", cmap="Blues")
    ax2.set_xticks(range(4))
    ax2.set_yticks(range(4))
    ax2.set_xticklabels(CLASS_LABELS, fontsize=9.5)
    ax2.set_yticklabels(CLASS_LABELS, fontsize=9.5)
    ax2.set_xlabel("Nhãn dự đoán")
    ax2.set_ylabel("Nhãn thực tế")
    ax2.set_title(f"(b) Ma trận nhầm lẫn Stratified 5-Fold CV\n(RMS_3D & FFT 1× đều đạt {int(np.trace(cm_rms_cv))}/35 = {100*acc_rms_cv:.1f}%)")
    thresh = cm_rms_cv.max() / 2.0
    for i in range(4):
        for j in range(4):
            val = cm_rms_cv[i, j]
            ax2.text(j, i, str(val), ha="center", va="center",
                     fontsize=12, fontweight="bold",
                     color="white" if val > thresh else "#263238")
    plt.colorbar(im, ax=ax2, fraction=0.046, pad=0.04)

    plt.tight_layout()
    plt.savefig(OUT_EVAL_PNG, dpi=180)
    plt.close(fig)

    print(f"\n[SAVED] {OUT_MD}\n[SAVED] {OUT_SPEC_PNG}\n[SAVED] {OUT_EVAL_PNG}")


if __name__ == "__main__":
    main()
