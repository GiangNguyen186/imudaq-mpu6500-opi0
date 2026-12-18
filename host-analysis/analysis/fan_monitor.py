#!/usr/bin/env python3
import argparse
import csv
import json
import os
import numpy as np
import matplotlib.pyplot as plt


def load_csv(filepath):
    t_ns, ax, ay, az = [], [], [], []
    with open(filepath, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            t_ns.append(int(row["t_ns"]))
            ax.append(float(row["ax_g"]))
            ay.append(float(row["ay_g"]))
            az.append(float(row["az_g"]))
    if len(t_ns) < 10:
        raise ValueError(f"File {filepath} co qua it mau ({len(t_ns)})")
    t_sec = (np.array(t_ns, dtype=np.float64) - t_ns[0]) / 1e9
    data = np.column_stack([ax, ay, az])
    duration = t_sec[-1] - t_sec[0]
    eff_rate = (len(t_sec) - 1) / duration if duration > 0 else 200.0
    return t_sec, data, eff_rate


def compute_window_rms3d(t_sec, data, win_sec=1.0):
    eff_rate = (len(t_sec) - 1) / (t_sec[-1] - t_sec[0])
    win_samples = max(10, int(round(eff_rate * win_sec)))
    n_windows = len(data) // win_samples
    if n_windows == 0:
        n_windows = 1
        win_samples = len(data)

    win_times = []
    rms_vals = []
    for w in range(n_windows):
        seg = data[w * win_samples : (w + 1) * win_samples]
        seg_ac = seg - np.mean(seg, axis=0)
        rms_3d = np.sqrt(np.mean(np.sum(seg_ac ** 2, axis=1)))
        win_times.append(t_sec[min((w + 1) * win_samples - 1, len(t_sec) - 1)])
        rms_vals.append(rms_3d)

    return np.array(win_times), np.array(rms_vals), win_samples


def classify_state(rms_val, t0, t1, t2):
    if rms_val < t0:
        return "OFF / STATIONARY", "#546e7a"
    elif rms_val < t1:
        return "NORMAL", "#2e7d32"
    elif rms_val < t2:
        return "SLIGHT IMBALANCE", "#ef6c00"
    return "SEVERE IMBALANCE", "#c62828"


def run_monitor(filepath, t0, t1, t2, save_png=""):
    t_sec, data, eff_rate = load_csv(filepath)
    win_times, rms_vals, win_n = compute_window_rms3d(t_sec, data)

    overall_rms = float(np.median(rms_vals))
    state_label, banner_color = classify_state(overall_rms, t0, t1, t2)
    print(
        f"[RESULT] file={os.path.basename(filepath)} rate={eff_rate:.1f}Hz "
        f"win={win_n} median_RMS={overall_rms:.6f}g -> {state_label}"
    )

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    fig.suptitle(
        f"IMU-DAQ Fan Vibration Monitor — {os.path.basename(filepath)} ({eff_rate:.1f} Hz)",
        fontsize=13,
        fontweight="bold",
    )

    ax1.plot(t_sec, data[:, 0], label="ax (g)", linewidth=0.8, alpha=0.85)
    ax1.plot(t_sec, data[:, 1], label="ay (g)", linewidth=0.8, alpha=0.85)
    ax1.plot(t_sec, data[:, 2], label="az (g)", linewidth=0.8, alpha=0.85)
    ax1.set_ylabel("Acceleration (g)")
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(loc="upper right")

    ax2.plot(win_times, rms_vals, "o-", color="#1565c0", linewidth=1.8, label="RMS_3D (1s window, DC removed)")
    ax2.axhline(t0, color="#546e7a", linestyle=":", linewidth=1.6, label=f"T0 = {t0:.5f} g (Normal)")
    ax2.axhline(t1, color="#ef6c00", linestyle="--", linewidth=1.5, label=f"T1 = {t1:.5f} g (Slight)")
    ax2.axhline(t2, color="#c62828", linestyle="--", linewidth=1.5, label=f"T2 = {t2:.5f} g (Severe)")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("RMS_3D (g)")
    ax2.grid(True, linestyle=":", alpha=0.6)
    ax2.legend(loc="upper right")

    ax2.text(
        0.02,
        0.88,
        f"STATE: {state_label} (Median RMS = {overall_rms:.5f} g)",
        transform=ax2.transAxes,
        fontsize=11,
        fontweight="bold",
        color="white",
        bbox=dict(boxstyle="round,pad=0.4", facecolor=banner_color, edgecolor="none"),
    )

    plt.tight_layout()
    if save_png:
        plt.savefig(save_png, dpi=150)
        print(f"[SAVED] Bieu do da luu tai {save_png}")
    plt.show()


def main():
    parser = argparse.ArgumentParser(description="Fan Vibration RMS_3D Monitor")
    parser.add_argument("--config", default=os.path.expanduser("~/imu-daq-host/analysis/thresholds.json"),
                        help="File JSON luu nguong T0, T1, T2")
    parser.add_argument("--file", required=True, help="File CSV can danh gia va ve bieu do")
    parser.add_argument("--t0", type=float, default=None, help="Nguong T0 thu cong (g)")
    parser.add_argument("--t1", type=float, default=None, help="Nguong T1 thu cong (g)")
    parser.add_argument("--t2", type=float, default=None, help="Nguong T2 thu cong (g)")
    parser.add_argument("--save", default="", help="Luu bieu do ra file PNG")
    args = parser.parse_args()

    cfg = {}
    if os.path.exists(args.config):
        with open(args.config, "r") as f:
            cfg = json.load(f)

    t0 = args.t0 if args.t0 is not None else cfg.get("t0")
    t1 = args.t1 if args.t1 is not None else cfg.get("t1")
    t2 = args.t2 if args.t2 is not None else cfg.get("t2")

    if t0 is None or t1 is None or t2 is None:
        raise RuntimeError("Thieu nguong T0/T1/T2 trong thresholds.json. Hay chay script tinh nguong truoc.")

    run_monitor(args.file, t0, t1, t2, args.save)


if __name__ == "__main__":
    main()
