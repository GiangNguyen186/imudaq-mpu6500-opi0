#include <linux/module.h>
#include <linux/init.h>
#include <linux/i2c.h>
#include <linux/interrupt.h>
#include <linux/delay.h>
#include <linux/mutex.h>
#include <linux/atomic.h>
#include <linux/of.h>
#include <linux/iio/iio.h>
#include <linux/iio/sysfs.h>
#include <linux/iio/buffer.h>
#include <linux/iio/kfifo_buf.h>
#include "mpu6500_imudaq.h"

// #define MPU6500_BIT_LATCH_INT_EN    0x20

struct mpu6500_imudaq_data {
    struct i2c_client *client;
    struct mutex lock;
    u32 sample_rate;
    atomic64_t fifo_overflow_count;
    /* Buffer aligned for 3x s16 (6 bytes) + 2 bytes padding + s64 timestamp = 16 bytes */
    struct {
        s16 channels[3];
        s64 ts __aligned(8);
    } scan;
};

enum mpu6500_scan_index {
    MPU6500_SCAN_ACCEL_X,
    MPU6500_SCAN_ACCEL_Y,
    MPU6500_SCAN_ACCEL_Z,
    MPU6500_SCAN_TIMESTAMP,
};

#define MPU6500_ACCEL_CHANNEL(_axis, _index) { \
    .type = IIO_ACCEL, \
    .modified = 1, \
    .channel2 = IIO_MOD_##_axis, \
    .info_mask_separate = BIT(IIO_CHAN_INFO_RAW), \
    .info_mask_shared_by_type = BIT(IIO_CHAN_INFO_SCALE) | \
                                BIT(IIO_CHAN_INFO_SAMP_FREQ), \
    .scan_index = _index, \
    .scan_type = { \
        .sign = 's', \
        .realbits = 16, \
        .storagebits = 16, \
        .endianness = IIO_BE, \
    }, \
}

static const struct iio_chan_spec mpu6500_channels[] = {
    MPU6500_ACCEL_CHANNEL(X, MPU6500_SCAN_ACCEL_X),
    MPU6500_ACCEL_CHANNEL(Y, MPU6500_SCAN_ACCEL_Y),
    MPU6500_ACCEL_CHANNEL(Z, MPU6500_SCAN_ACCEL_Z),
    IIO_CHAN_SOFT_TIMESTAMP(MPU6500_SCAN_TIMESTAMP),
};

static int mpu6500_reset_fifo(struct mpu6500_imudaq_data *data)
{
    struct i2c_client *client = data->client;
    int ret;

    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_USER_CTRL, 0x00);
    if (ret < 0)
        return ret;

    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_USER_CTRL, MPU6500_BIT_FIFO_RST);
    if (ret < 0)
        return ret;

    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_FIFO_EN, MPU6500_BIT_ACCEL_FIFO_EN);
    if (ret < 0)
        return ret;

    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_USER_CTRL, MPU6500_BIT_FIFO_EN);
    return ret;
}

static int mpu6500_set_sample_rate(struct mpu6500_imudaq_data *data, u32 rate)
{
    u8 div;
    int ret;

    if (rate == 0 || rate > 1000)
        return -EINVAL;

    div = (1000 / rate) - 1;
    ret = i2c_smbus_write_byte_data(data->client, MPU6500_REG_SMPLRT_DIV, div);
    if (ret < 0)
        return ret;

    data->sample_rate = 1000 / (div + 1);
    return 0;
}

static int mpu6500_hw_init(struct mpu6500_imudaq_data *data)
{
    struct i2c_client *client = data->client;
    int ret;

    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_PWR_MGMT_1, MPU6500_BIT_H_RESET);
    if (ret < 0)
        return ret;
    msleep(100);

    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_PWR_MGMT_1, MPU6500_CLKSEL_PLL);
    if (ret < 0)
        return ret;
    msleep(20);

    /* Chỉ bật 3 trục Accelerometer, tắt Gyroscope để tiết kiệm năng lượng */
    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_PWR_MGMT_2, 0x07);
    if (ret < 0)
        return ret;

    /* Full-scale ±4g */
    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_ACCEL_CONFIG, MPU6500_ACCEL_FS_4G);
    if (ret < 0)
        return ret;

    /* DLPF = 184 Hz (Internal sample rate = 1 kHz) */
    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_CONFIG, 0x01);
    if (ret < 0)
        return ret;

    ret = mpu6500_set_sample_rate(data, data->sample_rate);
    if (ret < 0)
        return ret;

    /* Cấu hình chân INT: Active High, Push-Pull, Latch until read, Clear on any read */
    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_INT_PIN_CFG,
                                MPU6500_BIT_INT_ANYRD_2CLR);
    if (ret < 0)
        return ret;

    /* Tắt ngắt lúc khởi tạo để tránh kẹt mức HIGH trước khi buffer được bật */
    ret = i2c_smbus_write_byte_data(client, MPU6500_REG_INT_ENABLE, 0x00);
    if (ret < 0)
        return ret;

    /* Đọc xả INT_STATUS để đảm bảo chân INT đang ở mức LOW */
    i2c_smbus_read_byte_data(client, MPU6500_REG_INT_STATUS);
    return 0;
}

static irqreturn_t mpu6500_irq_thread(int irq, void *private)
{
    struct iio_dev *indio_dev = private;
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);
    struct i2c_client *client = data->client;
    u8 count_buf[2];
    u8 fifo_buf[MPU6500_MAX_FIFO_BYTES];
    int int_status, ret;
    u16 fifo_count, num_samples, i;
    s64 now_ns, dt_ns;

    mutex_lock(&data->lock);

    int_status = i2c_smbus_read_byte_data(client, MPU6500_REG_INT_STATUS);
    if (int_status < 0)
        goto out_unlock;

    if (int_status & MPU6500_BIT_FIFO_OFLOW_INT) {
        atomic64_inc(&data->fifo_overflow_count);
        mpu6500_reset_fifo(data);
        i2c_smbus_read_byte_data(client, MPU6500_REG_INT_STATUS);
        goto out_unlock;
    }

    ret = i2c_smbus_read_i2c_block_data(client, MPU6500_REG_FIFO_COUNTH, 2, count_buf);
    if (ret < 0)
        goto out_unlock;

    fifo_count = (count_buf[0] << 8) | count_buf[1];
    if (fifo_count < MPU6500_FIFO_SAMPLE_SIZE)
        goto out_unlock;

    if (fifo_count > MPU6500_MAX_FIFO_BYTES) {
        atomic64_inc(&data->fifo_overflow_count);
        mpu6500_reset_fifo(data);
        i2c_smbus_read_byte_data(client, MPU6500_REG_INT_STATUS);
        goto out_unlock;
    }

    /* Làm tròn xuống bội số của 6 bytes */
    fifo_count -= (fifo_count % MPU6500_FIFO_SAMPLE_SIZE);
    num_samples = fifo_count / MPU6500_FIFO_SAMPLE_SIZE;

    /* Đọc theo lô (Burst Read) từ FIFO_R_W */
    for (i = 0; i < fifo_count; i += I2C_SMBUS_BLOCK_MAX) {
        u8 chunk = min_t(u16, I2C_SMBUS_BLOCK_MAX, fifo_count - i);
        ret = i2c_smbus_read_i2c_block_data(client, MPU6500_REG_FIFO_R_W, chunk, &fifo_buf[i]);
        if (ret < 0)
            goto out_unlock;
    }

    now_ns = iio_get_time_ns(indio_dev);
    dt_ns = div_s64(1000000000LL, data->sample_rate);

    /* Nội suy timestamp chính xác cho từng mẫu trong lô và đẩy vào IIO buffer */
    for (i = 0; i < num_samples; i++) {
        memcpy(data->scan.channels, &fifo_buf[i * MPU6500_FIFO_SAMPLE_SIZE], MPU6500_FIFO_SAMPLE_SIZE);
        data->scan.ts = now_ns - (s64)(num_samples - 1 - i) * dt_ns;
        iio_push_to_buffers(indio_dev, &data->scan);
    }

out_unlock:
    mutex_unlock(&data->lock);
    return IRQ_HANDLED;
}

static int mpu6500_buffer_postenable(struct iio_dev *indio_dev)
{
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);
    int ret;

    mutex_lock(&data->lock);
    ret = mpu6500_reset_fifo(data);
    if (ret < 0)
        goto out;

    /* Bật ngắt Data Ready và FIFO Overflow */
    ret = i2c_smbus_write_byte_data(data->client, MPU6500_REG_INT_ENABLE,
                                    MPU6500_BIT_RAW_RDY_EN | MPU6500_BIT_FIFO_OFLOW_EN);
    if (ret < 0)
        goto out;

    /* Đọc xả INT_STATUS để kéo chân INT xuống LOW, sẵn sàng phát cạnh lên */
    i2c_smbus_read_byte_data(data->client, MPU6500_REG_INT_STATUS);

out:
    mutex_unlock(&data->lock);
    return ret;
}

static int mpu6500_buffer_predisable(struct iio_dev *indio_dev)
{
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);
    int ret;

    mutex_lock(&data->lock);
    i2c_smbus_write_byte_data(data->client, MPU6500_REG_INT_ENABLE, 0x00);
    ret = i2c_smbus_write_byte_data(data->client, MPU6500_REG_USER_CTRL, 0x00);
    i2c_smbus_read_byte_data(data->client, MPU6500_REG_INT_STATUS);
    mutex_unlock(&data->lock);
    return ret;
}

static const struct iio_buffer_setup_ops mpu6500_buffer_setup_ops = {
    .postenable = mpu6500_buffer_postenable,
    .predisable = mpu6500_buffer_predisable,
};

static int mpu6500_read_raw(struct iio_dev *indio_dev,
                            struct iio_chan_spec const *chan,
                            int *val, int *val2, long mask)
{
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);
    u8 reg, buf[2];
    int ret;

    switch (mask) {
    case IIO_CHAN_INFO_RAW:
        if (iio_buffer_enabled(indio_dev))
            return -EBUSY;

        reg = MPU6500_REG_ACCEL_XOUT_H + (chan->scan_index * 2);
        mutex_lock(&data->lock);
        ret = i2c_smbus_read_i2c_block_data(data->client, reg, 2, buf);
        mutex_unlock(&data->lock);
        if (ret < 0)
            return ret;

        *val = (s16)((buf[0] << 8) | buf[1]);
        return IIO_VAL_INT;

    case IIO_CHAN_INFO_SCALE:
        *val = 0;
        *val2 = MPU6500_ACCEL_SCALE_4G_NANO;
        return IIO_VAL_INT_PLUS_NANO;

    case IIO_CHAN_INFO_SAMP_FREQ:
        *val = data->sample_rate;
        return IIO_VAL_INT;

    default:
        return -EINVAL;
    }
}

static int mpu6500_write_raw(struct iio_dev *indio_dev,
                             struct iio_chan_spec const *chan,
                             int val, int val2, long mask)
{
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);
    int ret;

    if (mask != IIO_CHAN_INFO_SAMP_FREQ)
        return -EINVAL;

    if (iio_buffer_enabled(indio_dev))
        return -EBUSY;

    mutex_lock(&data->lock);
    ret = mpu6500_set_sample_rate(data, val);
    mutex_unlock(&data->lock);
    return ret;
}

static ssize_t fifo_overflow_count_show(struct device *dev,
                                        struct device_attribute *attr,
                                        char *buf)
{
    struct iio_dev *indio_dev = dev_to_iio_dev(dev);
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);

    return sysfs_emit(buf, "%lld\n", atomic64_read(&data->fifo_overflow_count));
}

static ssize_t fifo_overflow_count_store(struct device *dev,
                                         struct device_attribute *attr,
                                         const char *buf, size_t len)
{
    struct iio_dev *indio_dev = dev_to_iio_dev(dev);
    struct mpu6500_imudaq_data *data = iio_priv(indio_dev);
    u64 val;

    if (kstrtou64(buf, 10, &val))
        return -EINVAL;

    atomic64_set(&data->fifo_overflow_count, val);
    return len;
}

static IIO_DEVICE_ATTR_RW(fifo_overflow_count, 0);
static IIO_CONST_ATTR_SAMP_FREQ_AVAIL("100 200 500");

static struct attribute *mpu6500_attributes[] = {
    &iio_dev_attr_fifo_overflow_count.dev_attr.attr,
    &iio_const_attr_sampling_frequency_available.dev_attr.attr,
    NULL,
};

static const struct attribute_group mpu6500_attribute_group = {
    .attrs = mpu6500_attributes,
};

static const struct iio_info mpu6500_info = {
    .read_raw = mpu6500_read_raw,
    .write_raw = mpu6500_write_raw,
    .attrs = &mpu6500_attribute_group,
};

static int mpu6500_imudaq_probe(struct i2c_client *client)
{
    struct iio_dev *indio_dev;
    struct mpu6500_imudaq_data *data;
    int who_am_i, ret;

    if (!i2c_check_functionality(client->adapter, I2C_FUNC_SMBUS_BYTE_DATA | I2C_FUNC_SMBUS_I2C_BLOCK))
        return -EOPNOTSUPP;

    if (!client->irq) {
        dev_err(&client->dev, "No IRQ assigned in Device Tree\n");
        return -EINVAL;
    }

    who_am_i = i2c_smbus_read_byte_data(client, MPU6500_REG_WHO_AM_I);
    if (who_am_i < 0)
        return who_am_i;

    if (who_am_i != MPU6500_WHO_AM_I_VAL) {
        dev_err(&client->dev, "Unexpected WHO_AM_I: 0x%02x\n", who_am_i);
        return -ENODEV;
    }

    indio_dev = devm_iio_device_alloc(&client->dev, sizeof(*data));
    if (!indio_dev)
        return -ENOMEM;

    data = iio_priv(indio_dev);
    data->client = client;
    data->sample_rate = 500;
    mutex_init(&data->lock);
    atomic64_set(&data->fifo_overflow_count, 0);
    i2c_set_clientdata(client, indio_dev);

    ret = mpu6500_hw_init(data);
    if (ret < 0)
        return ret;

    indio_dev->name = "mpu6500-imudaq";
    indio_dev->info = &mpu6500_info;
    indio_dev->modes = INDIO_DIRECT_MODE;
    indio_dev->channels = mpu6500_channels;
    indio_dev->num_channels = ARRAY_SIZE(mpu6500_channels);

    ret = devm_iio_kfifo_buffer_setup(&client->dev, indio_dev,
                                      &mpu6500_buffer_setup_ops);
    if (ret < 0) {
        dev_err(&client->dev, "Failed to setup IIO kfifo buffer: %d\n", ret);
        return ret;
    }

    ret = devm_request_threaded_irq(&client->dev, client->irq,
                                    NULL, mpu6500_irq_thread,
                                    IRQF_TRIGGER_RISING | IRQF_ONESHOT,
                                    "mpu6500_imudaq", indio_dev);
    if (ret < 0) {
        dev_err(&client->dev, "Failed to request threaded IRQ %d: %d\n", client->irq, ret);
        return ret;
    }

    ret = devm_iio_device_register(&client->dev, indio_dev);
    if (ret < 0)
        return ret;

    dev_info(&client->dev, "MPU6500 IMU-DAQ IIO driver registered (IRQ=%d, rate=%uHz)\n",
             client->irq, data->sample_rate);
    return 0;
}

static void mpu6500_imudaq_remove(struct i2c_client *client)
{
    i2c_smbus_write_byte_data(client, MPU6500_REG_INT_ENABLE, 0x00);
    i2c_smbus_write_byte_data(client, MPU6500_REG_USER_CTRL, 0x00);
    i2c_smbus_write_byte_data(client, MPU6500_REG_PWR_MGMT_1, 0x40);
    dev_info(&client->dev, "MPU6500 IMU-DAQ driver removed\n");
}

static const struct i2c_device_id mpu6500_imudaq_id[] = {
    { "mpu6500-imudaq", 0 },
    { }
};
MODULE_DEVICE_TABLE(i2c, mpu6500_imudaq_id);

static const struct of_device_id mpu6500_imudaq_of_match[] = {
    { .compatible = "invensense,mpu6500" },
    { }
};
MODULE_DEVICE_TABLE(of, mpu6500_imudaq_of_match);

static struct i2c_driver mpu6500_imudaq_driver = {
    .driver = {
        .name = "mpu6500_imudaq",
        .of_match_table = mpu6500_imudaq_of_match,
    },
    .probe = mpu6500_imudaq_probe,
    .remove = mpu6500_imudaq_remove,
    .id_table = mpu6500_imudaq_id,
};

module_i2c_driver(mpu6500_imudaq_driver);

MODULE_AUTHOR("IMU-DAQ Student");
MODULE_DESCRIPTION("Custom Linux I2C/IIO Driver for MPU6500 with FIFO Batching");
MODULE_LICENSE("GPL v2");
