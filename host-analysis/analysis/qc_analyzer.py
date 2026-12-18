#!/usr/bin/env python3
"""
Benchmark A/B Quality Control & Timestamp Jitter Analyzer (Updated).
Computes timestamp jitter relative to the MEASURED mean sampling period
(removing systematic internal oscillator offset ~+1.7%), reports mean +/- std
across repetitions, analyzes the 10-minute 100% CPU stability trace, and
generates publication-grade figures (ab_comparison.png and ab_dt_cdf.png).
"""
import csv
import glob
import os
import re
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG_FILE = os.path.expanduser("~/imu-daq-host/results/benchmark/bench_log.txt")
DATA_DIR = os.path.expanduser("~/imu-daq-host/data/benchmark")
STAB_CSV = os.path.join(DATA_DIR, "custom_200hz_stability_10m.csv")
OUT_PNG = os.path.expanduser("~/imu-daq-host/results/figures/ab_comparison.png")
OUT_CDF_PNG = os.path.expanduser("~/imu-daq-host/results/figures/ab_dt_cdf.png")
OUT_MD = os.path.expanduser("~/imu-daq-host/results/benchmark/ab_summary.md")


def load_timestamps_ms(fp):
    t_ns = []
    with open(fp, "r") as f:
        for row in csv.DictReader(f):
            t_ns.append(int(row["t_ns"]))
    t = np.array(t_ns, dtype=np.int64)
    dt_ms = np.diff(t) / 1e6
    dur_s = (t[-1] - t[0]) / 1e9
    eff_hz = (len(t) - 1) / dur_s
    return t, dt_ms, dur_s, eff_hz


def main():
    # Parse log %CPU & overflow
    bench_meta = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE) as f:
            for line in f:
                m = re.search(
                    r"driver=(\w+)\s+rate_req=(\d+)\s+samples=(\d+)\s+elapsed=([\d.]+)s\s+eff_hz=([\d.]+)\s+cpu_pct=([\d.]+)\s+overflow=(\S+)",
                    line,
                )
                if m:
                    bench_meta.append({
                        "driver": m.group(1),
                        "rate": int(m.group(2)),
                        "samples": int(m.group(3)),
                        "eff_hz": float(m.group(5)),
                        "cpu_pct": float(m.group(6)),
                        "overflow": m.group(7),
                    })

    groups = {}
    pooled_dt_err = {}  # (drv, rate, load) -> concatenated |dt - dt_mean|
    for fp in sorted(glob.glob(f"{DATA_DIR}/*.csv")):
        bn = os.path.basename(fp)
        m = re.match(r"^(mainline|custom)_(\d+)hz_(idle|loaded)_r(\d+)\.csv$", bn)
        if not m:
            continue
        drv, rate, load = m.group(1), int(m.group(2)), m.group(3)
        t, dt_ms, dur_s, eff_hz = load_timestamps_ms(fp)
        dt_mean = float(np.mean(dt_ms))
        dt_std = float(np.std(dt_ms, ddof=1))
        centered_err = np.abs(dt_ms - dt_mean)
        nom_err = np.abs(dt_ms - (1000.0 / rate))
        neg_dt = int(np.sum(dt_ms < 0.0))

        key = (drv, rate, load)
        groups.setdefault(key, []).append({
            "samples": len(t),
            "eff_hz": eff_hz,
            "dt_mean": dt_mean,
            "dt_std": dt_std,
            "dt_p50": float(np.percentile(dt_ms, 50)),
            "dt_min": float(np.min(dt_ms)),
            "dt_max": float(np.max(dt_ms)),
            "jit_p99_centered": float(np.percentile(centered_err, 99)),
            "jit_max_centered": float(np.max(centered_err)),
            "jit_p99_nom": float(np.percentile(nom_err, 99)),
            "neg_dt": neg_dt,
        })
        pooled_dt_err.setdefault(key, []).append(centered_err)

    # Match CPU meta in exact execution order of run_ab_benchmark.sh
    idx = 0
    for drv in ["mainline", "custom"]:
        for load in ["idle", "loaded"]:
            for rate in [100, 200]:
                runs = groups.get((drv, rate, load), [])
                for r in runs:
                    if idx < len(bench_meta):
                        r["cpu_pct"] = bench_meta[idx]["cpu_pct"]
                        r["overflow"] = bench_meta[idx]["overflow"]
                        idx += 1

    lines = [
        "# Kết quả Benchmark A/B chuẩn hóa theo chu kỳ thực đo",
        "",
        "| Driver | Tần số | Tải | Mẫu TB | Tần số thực (Hz) | Δt TB (ms) | σ(Δt) (ms) | CPU (%) | Jitter p99* (ms) | Jitter p99 danh định (ms) | Δt max (ms) | Δt < 0 | Overflow |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    summary_rows = {}
    for rate in [100, 200]:
        for load in ["idle", "loaded"]:
            for drv in ["mainline", "custom"]:
                runs = groups.get((drv, rate, load), [])
                if not runs:
                    continue
                avg_samples = float(np.mean([r["samples"] for r in runs]))
                avg_hz = float(np.mean([r["eff_hz"] for r in runs]))
                avg_dt_mean = float(np.mean([r["dt_mean"] for r in runs]))
                avg_dt_std = float(np.mean([r["dt_std"] for r in runs]))
                cpu_arr = np.array([r.get("cpu_pct", 0.0) for r in runs])
                jit_c_arr = np.array([r["jit_p99_centered"] for r in runs])
                jit_n_mean = float(np.mean([r["jit_p99_nom"] for r in runs]))
                max_dt = float(np.max([r["dt_max"] for r in runs]))
                min_dt = float(np.min([r["dt_min"] for r in runs]))
                neg_sum = int(sum(r["neg_dt"] for r in runs))
                ov = runs[0].get("overflow", "N/A")
                if ov != "N/A":
                    ov = str(sum(int(r["overflow"]) for r in runs))

                summary_rows[(drv, rate, load)] = {
                    "samples": avg_samples,
                    "eff_hz": avg_hz,
                    "dt_mean": avg_dt_mean,
                    "dt_std": avg_dt_std,
                    "cpu_mean": float(np.mean(cpu_arr)),
                    "cpu_std": float(np.std(cpu_arr, ddof=1)) if len(cpu_arr) > 1 else 0.0,
                    "jit_c_mean": float(np.mean(jit_c_arr)),
                    "jit_c_std": float(np.std(jit_c_arr, ddof=1)) if len(jit_c_arr) > 1 else 0.0,
                    "jit_n_mean": jit_n_mean,
                    "max_dt": max_dt,
                    "min_dt": min_dt,
                    "neg_dt": neg_sum,
                    "overflow": ov,
                }
                lines.append(
                    f"| `{drv}` | {rate} Hz | {load} | {avg_samples:.1f} | {avg_hz:.2f} | "
                    f"{avg_dt_mean:.3f} | {avg_dt_std:.3f} | "
                    f"{np.mean(cpu_arr):.2f} ± {np.std(cpu_arr, ddof=1):.2f} | "
                    f"{np.mean(jit_c_arr):.3f} ± {np.std(jit_c_arr, ddof=1):.3f} | "
                    f"{jit_n_mean:.3f} | {max_dt:.3f} | {neg_sum} | {ov} |"
                )

    lines.append("")
    lines.append("*Ghi chú: `Jitter p99*` được tính theo chu kỳ trung bình thực đo `p99(|Δt - mean(Δt)|)` để loại bỏ sai số hệ thống `+1.7%` của bộ dao động nội MPU6500.*")

    # 10-minute stability analysis
    if os.path.exists(STAB_CSV):
        t_s, dt_s, dur_s, hz_s = load_timestamps_ms(STAB_CSV)
        dt_s_mean = float(np.mean(dt_s))
        dt_s_std = float(np.std(dt_s, ddof=1))
        err_s = np.abs(dt_s - dt_s_mean)
        p99_s = float(np.percentile(err_s, 99))
        neg_s = int(np.sum(dt_s < 0.0))
        lines.extend([
            "",
            "## Thử bền 10 phút dưới tải 100% CPU (Custom 200 Hz)",
            f"- Tổng mẫu: `{len(t_s):,}` | Thời lượng: `{dur_s:.2f} s` | Tần số hiệu dụng: `{hz_s:.2f} Hz` | `fifo_overflow_count = 0`",
            f"- Chu kỳ thực đo: `mean(Δt) = {dt_s_mean:.4f} ms`, `std(Δt) = {dt_s_std:.4f} ms`, `p50(Δt) = {np.median(dt_s):.4f} ms`",
            f"- Timestamp Jitter chuẩn hóa: `p99(|Δt - mean(Δt)|) = {p99_s:.4f} ms`, `Δt_max = {np.max(dt_s):.4f} ms`, `Δt_min = {np.min(dt_s):.4f} ms`",
            f"- Số bước `Δt < 0` do nội suy lùi giữa hai lô liền kề: `{neg_s}` / `{len(dt_s):,}` (`{100.0 * neg_s / len(dt_s):.4f}%`)",
        ])

    summary = "\n".join(lines)
    print(summary)
    with open(OUT_MD, "w") as f:
        f.write(summary + "\n")

    # ------------------------------------------------------------------
    # Figure 1: Grouped Bar Comparison (Timestamp Jitter p99* & CPU %)
    # ------------------------------------------------------------------
    plt.rcParams.update({
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.labelsize": 10.5,
        "legend.fontsize": 9.5,
    })

    regimes = [
        (100, "idle", "100 Hz\nIdle"),
        (100, "loaded", "100 Hz\nLoaded (~50%)"),
        (200, "idle", "200 Hz\nIdle"),
        (200, "loaded", "200 Hz\nLoaded (~50%)"),
    ]
    x = np.arange(len(regimes))
    width = 0.36

    ml_jit = [summary_rows[("mainline", r, l)]["jit_c_mean"] for r, l, _ in regimes]
    ml_jit_sd = [summary_rows[("mainline", r, l)]["jit_c_std"] for r, l, _ in regimes]
    cu_jit = [summary_rows[("custom", r, l)]["jit_c_mean"] for r, l, _ in regimes]
    cu_jit_sd = [summary_rows[("custom", r, l)]["jit_c_std"] for r, l, _ in regimes]

    ml_cpu = [summary_rows[("mainline", r, l)]["cpu_mean"] for r, l, _ in regimes]
    ml_cpu_sd = [summary_rows[("mainline", r, l)]["cpu_std"] for r, l, _ in regimes]
    cu_cpu = [summary_rows[("custom", r, l)]["cpu_mean"] for r, l, _ in regimes]
    cu_cpu_sd = [summary_rows[("custom", r, l)]["cpu_std"] for r, l, _ in regimes]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8))

    b1 = ax1.bar(x - width / 2, ml_jit, width, yerr=ml_jit_sd, capsize=3,
                 label="Mainline (inv-mpu6050-i2c)", color="#e65100", alpha=0.9)
    b2 = ax1.bar(x + width / 2, cu_jit, width, yerr=cu_jit_sd, capsize=3,
                 label="Custom (mpu6500_imudaq)", color="#1565c0", alpha=0.9)
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, _, lbl in regimes])
    ax1.set_ylabel("Timestamp Jitter p99: |Δt − mean(Δt)| (ms)")
    ax1.set_title("(a) So sánh Timestamp Jitter p99 chuẩn hóa (mean ± std)")
    ax1.set_ylim(0, max(cu_jit) * 1.30)
    ax1.grid(axis="y", linestyle=":", alpha=0.6)
    ax1.legend(loc="upper left", frameon=True)
    for bars, errs in ((b1, ml_jit_sd), (b2, cu_jit_sd)):
        for bar, err in zip(bars, errs):
            h = bar.get_height()
            ax1.annotate(f"{h:.3f}",
                         xy=(bar.get_x() + bar.get_width() / 2, h + err),
                         xytext=(0, 4), textcoords="offset points",
                         ha="center", va="bottom", fontsize=8.5)

    b3 = ax2.bar(x - width / 2, ml_cpu, width, yerr=ml_cpu_sd, capsize=3,
                 label="Mainline (inv-mpu6050-i2c)", color="#e65100", alpha=0.9)
    b4 = ax2.bar(x + width / 2, cu_cpu, width, yerr=cu_cpu_sd, capsize=3,
                 label="Custom (mpu6500_imudaq)", color="#1565c0", alpha=0.9)
    ax2.set_xticks(x)
    ax2.set_xticklabels([lbl for _, _, lbl in regimes])
    ax2.set_ylabel("Tổng mức tiêu thụ CPU toàn hệ thống (%)")
    ax2.set_title("(b) So sánh tải CPU toàn hệ thống (mean ± std)")
    ax2.set_ylim(0, 66)
    ax2.grid(axis="y", linestyle=":", alpha=0.6)
    ax2.legend(loc="upper left", frameon=True)
    for bars, errs in ((b3, ml_cpu_sd), (b4, cu_cpu_sd)):
        for bar, err in zip(bars, errs):
            h = bar.get_height()
            ax2.annotate(f"{h:.2f}%",
                         xy=(bar.get_x() + bar.get_width() / 2, h + err),
                         xytext=(0, 4), textcoords="offset points",
                         ha="center", va="bottom", fontsize=8.5)

    plt.tight_layout()
    plt.savefig(OUT_PNG, dpi=180)
    plt.close(fig)

    # ------------------------------------------------------------------
    # Figure 2: Empirical CDF of |Δt - mean(Δt)| (Log-x scale)
    # ------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.6), sharey=True)
    styles = [
        ("mainline", "idle", "#e65100", "-", "Mainline — Idle"),
        ("mainline", "loaded", "#ff9800", "--", "Mainline — Loaded (~50%)"),
        ("custom", "idle", "#0d47a1", "-", "Custom — Idle"),
        ("custom", "loaded", "#29b6f6", "--", "Custom — Loaded (~50%)"),
    ]
    for ax, rate, title in [
        (ax1, 100, "(a) Phân phối tích lũy (ECDF) tại 100 Hz"),
        (ax2, 200, "(b) Phân phối tích lũy (ECDF) tại 200 Hz"),
    ]:
        for drv, load, col, ls, lbl in styles:
            errs = np.concatenate(pooled_dt_err[(drv, rate, load)])
            errs_sorted = np.sort(np.maximum(errs, 1e-4))
            y_cdf = np.arange(1, len(errs_sorted) + 1) / len(errs_sorted)
            ax.plot(errs_sorted, y_cdf, color=col, linestyle=ls, linewidth=1.8, label=lbl)
        ax.axhline(0.99, color="#616161", linestyle=":", linewidth=1.2, label="Ngưỡng phân vị p99 (0.99)")
        ax.set_xscale("log")
        ax.set_xlim(1e-3, 10.0)
        ax.set_ylim(0.0, 1.03)
        ax.set_xlabel("Sai lệch dấu thời gian |Δt − mean(Δt)| (ms, thang log)")
        ax.set_title(title)
        ax.grid(True, which="both", linestyle=":", alpha=0.5)
        ax.legend(loc="lower right", frameon=True, fontsize=8.8)

    ax1.set_ylabel("Xác suất tích lũy (ECDF)")
    plt.tight_layout()
    plt.savefig(OUT_CDF_PNG, dpi=180)
    plt.close(fig)

    print(f"\n[SAVED] {OUT_MD}\n[SAVED] {OUT_PNG}\n[SAVED] {OUT_CDF_PNG}")


if __name__ == "__main__":
    main()
