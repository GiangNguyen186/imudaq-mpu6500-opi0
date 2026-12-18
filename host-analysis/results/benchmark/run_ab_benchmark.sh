#!/usr/bin/env bash
set -e

HOST="root@192.168.50.2"
OUT_DIR="$HOME/imu-daq-host/data/benchmark"
LOG_FILE="$HOME/imu-daq-host/results/benchmark/bench_log.txt"
: > "$LOG_FILE"

DUR=30
REPS=3

start_cpu_load() {
    # Tao tai ~50% CPU tren SoC 4 nhan (2 vong lap ban ron)
    ssh "$HOST" "nohup python3 -c '
import multiprocessing, time
def burn():
    x = 1.0001
    while True:
        x = (x * 1.00001) % 1e9
for _ in range(2):
    multiprocessing.Process(target=burn).start()
time.sleep(3600)
' >/dev/null 2>&1 & echo \$! > /tmp/cpu_load.pid"
    sleep 2
}

stop_cpu_load() {
    ssh "$HOST" "killall -9 python3 2>/dev/null || true; rm -f /tmp/cpu_load.pid"
    sleep 2
}

trap stop_cpu_load EXIT

# Dam bao board hoan toan sach tai Python truoc khi bat dau do
stop_cpu_load

for drv in mainline custom; do
    echo "=== Chuyen sang driver: $drv ==="
    ssh "$HOST" "/home/root/switch_driver.sh $drv"
    for load in idle loaded; do
        if [ "$load" = "loaded" ]; then
            echo "--- Bat tai CPU (~50% trên 4 core) ---"
            start_cpu_load
        fi
        for rate in 100 200; do
            for r in $(seq 1 $REPS); do
                csv_file="$OUT_DIR/${drv}_${rate}hz_${load}_r${r}.csv"
                echo "Dang do: $drv | ${rate}Hz | $load | lan $r/$REPS ..."
                ssh "$HOST" "/home/root/imu-bench-capture.py --driver $drv --rate $rate --duration $DUR" \
                    > "$csv_file" 2>> "$LOG_FILE"
                sleep 1
            done
        done
        if [ "$load" = "loaded" ]; then
            stop_cpu_load
        fi
    done
done

echo "=== HOAN TAT MA TRAN A/B ==="
cat "$LOG_FILE"
