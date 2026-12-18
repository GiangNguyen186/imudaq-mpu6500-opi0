SUMMARY = "IMU-DAQ Embedded Linux Image for Orange Pi Zero"
LICENSE = "MIT"

require recipes-core/images/core-image-base.bb

IMAGE_INSTALL:append = " \
    i2c-tools \
    python3-core \
    kernel-modules \
    mpu6500-imudaq \
    imu-collector \
"
