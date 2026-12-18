FILESEXTRAPATHS:prepend := "${THISDIR}/linux-mainline:"

SRC_URI += " \
    file://mpu6050.cfg \
    file://mpu6050-node.dtsi \
"

do_configure:prepend() {
    dts="${S}/arch/arm/boot/dts/allwinner/sun8i-h2-plus-orangepi-zero.dts"
    grep -q 'mpu6500@68' "${dts}" || cat "${WORKDIR}/mpu6050-node.dtsi" >> "${dts}"
}
