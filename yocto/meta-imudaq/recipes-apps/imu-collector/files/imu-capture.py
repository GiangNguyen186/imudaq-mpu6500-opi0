#!/usr/bin/env python3
import argparse
import glob
import os
import signal
import struct
import sys
import time

SCALE_LSB_PER_G = 8192.0  # ±4g full-scale
SCAN_SIZE = 16            # 3x int16 BE (6B) + 2B pad + 1x int64 LE (8B)

running = True

def handle_sigint(signum, frame):
    global running
    running = False

def find_iio_device(target_name="mpu6500-imudaq"):
    for path in sorted(glob.glob("/sys/bus/iio/devices/iio:device*")):
        name_file = os.path.join(path, "name")
        if os.path.exists(name_file):
            with open(name_file, "r") as f:
                if f.read().strip() == target_name:
                    dev_name = os.path.basename(path)
                    return path, f"/dev/{dev_name}"
    raise RuntimeError(f"Khong tim thay thiet bi IIO '{target_name}'")

def write_sysfs(path, val):
    with open(path, "w") as f:
        f.write(str(val))

def read_sysfs(path):
    with open(path, "r") as f:
        return f.read().strip()

def main():
    parser = argparse.ArgumentParser(description="MPU6500 IIO Buffer CSV Collector")
    parser.add_argument("--rate", type=int, default=500, choices=[100, 200, 500],
                        help="Tan so lay mau (Hz): 100, 200, 500")
    parser.add_argument("--duration", type=float, default=0,
                        help="Thoi gian thu (giay), 0 = chay lien tuc den khi Ctrl+C")
    parser.add_argument("--out", type=str, default="",
                        help="Duong dan file CSV dau ra")
    parser.add_argument("--stdout", action="store_true",
                        help="Xuat CSV truc tiep ra stdout cho SSH pipe")
    args = parser.parse_args()

    if not args.out and not args.stdout:
        parser.error("Can chi dinh --out <file.csv> hoac --stdout")

    signal.signal(signal.SIGINT, handle_sigint)
    signal.signal(signal.SIGTERM, handle_sigint)

    sysfs_dir, dev_node = find_iio_device()

    write_sysfs(f"{sysfs_dir}/buffer/enable", 0)
    write_sysfs(f"{sysfs_dir}/in_accel_sampling_frequency", args.rate)
    write_sysfs(f"{sysfs_dir}/fifo_overflow_count", 0)

    for ch in ["in_accel_x_en", "in_accel_y_en", "in_accel_z_en", "in_timestamp_en"]:
        write_sysfs(f"{sysfs_dir}/scan_elements/{ch}", 1)

    write_sysfs(f"{sysfs_dir}/buffer/length", 2048)

    out_fp = sys.stdout if args.stdout else open(args.out, "w", buffering=65536)
    sample_count = 0
    buf = bytearray()
    t_start = time.monotonic()

    try:
        out_fp.write("t_ns,ax_g,ay_g,az_g\n")
        if args.stdout:
            out_fp.flush()

        write_sysfs(f"{sysfs_dir}/buffer/enable", 1)
        fd = os.open(dev_node, os.O_RDONLY)

        try:
            while running:
                if args.duration > 0 and (time.monotonic() - t_start) >= args.duration:
                    break

                chunk = os.read(fd, SCAN_SIZE * 64)
                if not chunk:
                    continue

                buf.extend(chunk)
                n_scans = len(buf) // SCAN_SIZE
                if n_scans == 0:
                    continue

                lines = []
                for i in range(n_scans):
                    offset = i * SCAN_SIZE
                    ax_raw, ay_raw, az_raw = struct.unpack_from(">hhh", buf, offset)
                    t_ns = struct.unpack_from("<q", buf, offset + 8)[0]
                    lines.append(
                        f"{t_ns},{ax_raw / SCALE_LSB_PER_G:.6f},"
                        f"{ay_raw / SCALE_LSB_PER_G:.6f},{az_raw / SCALE_LSB_PER_G:.6f}\n"
                    )
                del buf[:n_scans * SCAN_SIZE]

                out_fp.writelines(lines)
                if args.stdout:
                    out_fp.flush()
                sample_count += n_scans
        finally:
            os.close(fd)
    finally:
        write_sysfs(f"{sysfs_dir}/buffer/enable", 0)
        if not args.stdout:
            out_fp.close()

    elapsed = time.monotonic() - t_start
    overflows = read_sysfs(f"{sysfs_dir}/fifo_overflow_count")
    eff_hz = sample_count / elapsed if elapsed > 0 else 0.0
    sys.stderr.write(
        f"[SUMMARY] samples={sample_count} elapsed={elapsed:.2f}s "
        f"rate={eff_hz:.2f}Hz fifo_overflow={overflows}\n"
    )

if __name__ == "__main__":
    main()
