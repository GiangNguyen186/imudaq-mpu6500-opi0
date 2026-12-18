#ifndef _MPU6500_IMUDAQ_H_
#define _MPU6500_IMUDAQ_H_

#include <linux/types.h>

/* MPU6500 Register Map */
#define MPU6500_REG_SMPLRT_DIV      0x19
#define MPU6500_REG_CONFIG          0x1A
#define MPU6500_REG_ACCEL_CONFIG    0x1C
#define MPU6500_REG_ACCEL_CONFIG2   0x1D
#define MPU6500_REG_FIFO_EN         0x23
#define MPU6500_REG_INT_PIN_CFG     0x37
#define MPU6500_REG_INT_ENABLE      0x38
#define MPU6500_REG_INT_STATUS      0x3A
#define MPU6500_REG_ACCEL_XOUT_H    0x3B
#define MPU6500_REG_USER_CTRL       0x6A
#define MPU6500_REG_PWR_MGMT_1      0x6B
#define MPU6500_REG_PWR_MGMT_2      0x6C
#define MPU6500_REG_FIFO_COUNTH     0x72
#define MPU6500_REG_FIFO_R_W        0x74
#define MPU6500_REG_WHO_AM_I        0x75

/* Expected WHO_AM_I value */
#define MPU6500_WHO_AM_I_VAL        0x70

/* Bit Definitions */
#define MPU6500_BIT_H_RESET         0x80
#define MPU6500_CLKSEL_PLL          0x01
#define MPU6500_ACCEL_FS_4G         0x08  /* ±4g -> 8192 LSB/g */

#define MPU6500_BIT_ACCEL_FIFO_EN   0x08
#define MPU6500_BIT_FIFO_EN         0x40
#define MPU6500_BIT_FIFO_RST        0x04

#define MPU6500_BIT_RAW_RDY_EN      0x01
#define MPU6500_BIT_FIFO_OFLOW_EN   0x10
#define MPU6500_BIT_FIFO_OFLOW_INT  0x10
#define MPU6500_BIT_INT_ANYRD_2CLR  0x10

/* FIFO constants */
#define MPU6500_FIFO_SAMPLE_SIZE    6     /* X(2) + Y(2) + Z(2) */
#define MPU6500_MAX_FIFO_BYTES      512

/* Scale factor for ±4g in m/s^2: (4 * 9.80665) / 32768 = 0.0011971008 */
#define MPU6500_ACCEL_SCALE_4G_NANO 1197101

#endif /* _MPU6500_IMUDAQ_H_ */
