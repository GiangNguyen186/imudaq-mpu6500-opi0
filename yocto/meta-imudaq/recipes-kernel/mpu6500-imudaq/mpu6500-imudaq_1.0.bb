SUMMARY = "Custom MPU6500 IMU-DAQ kernel module"
DESCRIPTION = "Out-of-tree Linux I2C and IIO driver for MPU6500"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

SRC_URI = " \
    file://Makefile \
    file://mpu6500_imudaq.c \
    file://mpu6500_imudaq.h \
"

S = "${WORKDIR}"

inherit module
