#!/bin/sh
set -e
MODE="$1"
DEV_ID="0-0068"

if [ "$MODE" = "custom" ]; then
    TARGET="mpu6500_imudaq"
    lsmod | grep -q mpu6500_imudaq || insmod /home/root/mpu6500_imudaq.ko
elif [ "$MODE" = "mainline" ]; then
    TARGET="inv-mpu6050-i2c"
else
    echo "Usage: $0 [custom|mainline]" >&2
    exit 1
fi

if [ -L "/sys/bus/i2c/devices/$DEV_ID/driver" ]; then
    CUR=$(basename "$(readlink "/sys/bus/i2c/devices/$DEV_ID/driver")")
    if [ "$CUR" = "$TARGET" ]; then
        echo "[INFO] $DEV_ID da gan voi $TARGET"
        exit 0
    fi
    echo "$DEV_ID" > "/sys/bus/i2c/drivers/$CUR/unbind"
    sleep 0.5
fi

echo "$DEV_ID" > "/sys/bus/i2c/drivers/$TARGET/bind"
sleep 0.5
echo "[OK] Da chuyen $DEV_ID -> $TARGET"
cat /sys/bus/iio/devices/iio:device*/name
