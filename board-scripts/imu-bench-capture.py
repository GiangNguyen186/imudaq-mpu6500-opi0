#!/usr/bin/env python3
import argparse
import glob
import os
import select
import signal
import struct
import sys
import time

SCALE_LSB_PER_G = 8192.0
SCAN_SIZE = 16
running = True

def handle_sig(signum, frame):
    global running
    running = False

def write_sysfs(path, val):
    with open(path, "w") as f:
        f.write(str(val))

def read_sysfs(path):
    with open(path, "r") as f:
        return f.read().strip()

def read_cpu_stat():
    with open("/proc/stat", "r") as f:
        parts = f.readline().split()[1:]
    vals = [int(x) for x in parts]
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    total = sum(vals)
    return idle, total

def find_iio_device(driver_mode):
    target = "mpu6500-imudaq" if driver_mode == "custom" else "mpu6500"
    for path in sorted(glob.glob("/sys/bus/iio/devices/iio:device*")):
        nf = os.path.join(path, "name")
        if os.path.exists(nf) and read_sysfs(nf) == target:
            return path, f"/dev/{os.path.basename(path)}"
    raise RuntimeError(f"Khong tim thay thiet bi IIO '{target}'")

def setup_device(sysfs_dir, mode, rate):
    write_sysfs(f"{sysfs_dir}/buffer/enable", 0)

    if mode == "custom":
        write_sysfs(f"{sysfs_dir}/in_accel_sampling_frequency", rate)
        write_sysfs(f"{sysfs_dir}/fifo_overflow_count", 0)
    else:
        # Mainline: gan trigger, dat scale ±4g (0.001196), tat gyro & temp
        trig_file = f"{sysfs_dir}/trigger/current_trigger"
        if os.path.exists(trig_file) and not read_sysfs(trig_file):
            for t in sorted(glob.glob("/sys/bus/iio/devices/trigger*/name")):
                tname = read_sysfs(t)
                if "mpu6500" in tname:
                    write_sysfs(trig_file, tname)
                    break
        write_sysfs(f"{sysfs_dir}/in_accel_scale", "0.001196")
        write_sysfs(f"{sysfs_dir}/sampling_frequency", rate)
        for off_ch in ["in_anglvel_x_en", "in_anglvel_y_en", "in_anglvel_z_en", "in_temp_en"]:
            p = f"{sysfs_dir}/scan_elements/{off_ch}"
            if os.path.exists(p):
                write_sysfs(p, 0)

    for ch in ["in_accel_x_en", "in_accel_y_en", "in_accel_z_en", "in_timestamp_en"]:
        write_sysfs(f"{sysfs_dir}/scan_elements/{ch}", 1)
    write_sysfs(f"{sysfs_dir}/buffer/length", 2048)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--driver", required=True, choices=["custom", "mainline"])
    parser.add_argument("--rate", type=int, default=200, choices=[100, 200, 500])
    parser.add_argument("--duration", type=float, default=30.0)
    args = parser.parse_args()

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    sysfs_dir, dev_node = find_iio_device(args.driver)
    setup_device(sysfs_dir, args.driver, args.rate)

    sys.stdout.write("t_ns,ax_g,ay_g,az_g\n")
    sys.stdout.flush()

    idle0, total0 = read_cpu_stat()
    t_start = time.monotonic()
    sample_count = 0
    buf = bytearray()

    write_sysfs(f"{sysfs_dir}/buffer/enable", 1)
    fd = os.open(dev_node, os.O_RDONLY | os.O_NONBLOCK)
    try:
        while running:
            rem = args.duration - (time.monotonic() - t_start)
            if rem <= 0:
                break
            r, _, _ = select.select([fd], [], [], min(0.5, rem))
            if not r:
                continue
            chunk = os.read(fd, SCAN_SIZE * 64)
            if not chunk:
                continue
            buf.extend(chunk)
            n_scans = len(buf) // SCAN_SIZE
            if n_scans == 0:
                continue
            lines = []
            for i in range(n_scans):
                off = i * SCAN_SIZE
                ax, ay, az = struct.unpack_from(">hhh", buf, off)
                t_ns = struct.unpack_from("<q", buf, off + 8)[0]
                lines.append(f"{t_ns},{ax/SCALE_LSB_PER_G:.6f},{ay/SCALE_LSB_PER_G:.6f},{az/SCALE_LSB_PER_G:.6f}\n")
            del buf[:n_scans * SCAN_SIZE]
            sys.stdout.writelines(lines)
            sample_count += n_scans
    finally:
        os.close(fd)
        write_sysfs(f"{sysfs_dir}/buffer/enable", 0)

    elapsed = time.monotonic() - t_start
    idle1, total1 = read_cpu_stat()
    d_total = max(1, total1 - total0)
    cpu_pct = 100.0 * (1.0 - (idle1 - idle0) / d_total)
    overflows = read_sysfs(f"{sysfs_dir}/fifo_overflow_count") if args.driver == "custom" else "N/A"
    eff_hz = sample_count / elapsed if elapsed > 0 else 0.0
    sys.stderr.write(
        f"[BENCH] driver={args.driver} rate_req={args.rate} samples={sample_count} "
        f"elapsed={elapsed:.2f}s eff_hz={eff_hz:.2f} cpu_pct={cpu_pct:.2f} overflow={overflows}\n"
    )

if __name__ == "__main__":
    main()
