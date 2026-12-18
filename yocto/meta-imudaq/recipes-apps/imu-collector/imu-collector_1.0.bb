SUMMARY = "IMU-DAQ user-space CSV collector for MPU6500"
DESCRIPTION = "Python CLI utility reading 16-byte IIO buffer scans from mpu6500-imudaq"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://imu-capture.py"
S = "${WORKDIR}"

RDEPENDS:${PN} += "python3-core"

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${WORKDIR}/imu-capture.py ${D}${bindir}/imu-capture
}

FILES:${PN} += "${bindir}/imu-capture"
