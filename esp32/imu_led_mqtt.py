# MPU6050 기울기를 트윈으로 보내고, 트윈에서 고른 자세 색으로 LED를 켠다

import json
import math
import os
import ssl
import struct
import time

import network
import ntptime
import secrets
import ubinascii
from machine import I2C, Pin
from neopixel import NeoPixel
from umqtt.simple import MQTTClient

BROKER = "d67192c0.ala.asia-southeast1.emqxsl.com"
PORT = 8883
IMU_TOPIC = b"khu/pcomp/seogh/imu"
POSTURE_TOPIC = b"khu/pcomp/seogh/posture"

SAMPLE_MS = 10      # 센서 읽는 간격 (100Hz)
PUBLISH_MS = 200    # 보내는 간격. EMQX Serverless는 초당 10개까지 받는다
ALPHA = 0.98        # 상보 필터에서 자이로 비중
LED_PIN = 48
LED_BRIGHTNESS = 0.1
# 자세 -> LED 색. 트윈 범례와 같은 뜻이고, LED는 초록이 강하게 보여서 주황은 초록을 줄였다
POSTURE_COLORS = {
    "good": (0, 255, 0),      # 바른 자세: 초록
    "cross": (255, 64, 0),    # 다리 꼬기: 주황
    "lean": (255, 0, 0),      # 숙임: 빨강
    "perch": (160, 0, 255),   # 걸터앉기: 보라
    "empty": (0, 0, 0),       # 자리 비움: 끔
}


class MPU6050:
    def __init__(self, i2c, address=0x68):
        self.i2c = i2c
        self.address = address
        if i2c.readfrom_mem(address, 0x75, 1)[0] != 0x68:   # WHO_AM_I
            raise OSError("MPU6050 not found")
        i2c.writeto_mem(address, 0x6B, b"\x00")   # 절전 해제
        i2c.writeto_mem(address, 0x1B, b"\x00")   # 자이로 ±250°/s
        i2c.writeto_mem(address, 0x1C, b"\x00")   # 가속도 ±2g

    def read(self):
        """가속도(g) 3개, 자이로(°/s) 3개"""
        ax, ay, az, _, gx, gy, gz = struct.unpack(">7h", self.i2c.readfrom_mem(self.address, 0x3B, 14))
        return ax / 16384, ay / 16384, az / 16384, gx / 131, gy / 131, gz / 131


def wrap180(angle):
    return (angle + 180) % 360 - 180


def accel_angles(ax, ay, az):
    """중력 방향으로 구한 roll, pitch"""
    roll = math.degrees(math.atan2(ay, az))
    pitch = math.degrees(math.atan2(-ax, math.sqrt(ay * ay + az * az)))
    return roll, pitch


def update_angles(angles, accel, gyro, dt, alpha=ALPHA):
    """상보 필터: 자이로로 움직임을 따라가고 가속도로 조금씩 보정한다.
    yaw는 보정할 기준이 없어서 자이로만 쓴다."""
    roll, pitch, yaw = angles
    acc_roll, acc_pitch = accel_angles(*accel)
    gx, gy, gz = gyro
    roll = alpha * (roll + gx * dt) + (1 - alpha) * acc_roll
    pitch = alpha * (pitch + gy * dt) + (1 - alpha) * acc_pitch
    yaw = wrap180(yaw + gz * dt)
    return roll, pitch, yaw


def calibrate_gyro(imu, samples=200):
    """가만히 있을 때의 자이로 평균 (약 2초)."""
    sx = sy = sz = 0.0
    for _ in range(samples):
        _, _, _, gx, gy, gz = imu.read()
        sx += gx
        sy += gy
        sz += gz
        time.sleep_ms(SAMPLE_MS)
    return sx / samples, sy / samples, sz / samples


def posture_to_rgb(posture, brightness=LED_BRIGHTNESS):
    return tuple(int(v * brightness + 0.5) for v in POSTURE_COLORS[posture])


def parse_posture(msg):
    try:
        posture = json.loads(msg)["posture"]
    except (ValueError, KeyError, TypeError):
        return None
    return posture if isinstance(posture, str) and posture in POSTURE_COLORS else None


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
        start = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), start) > 20000:
                raise RuntimeError("Wi-Fi timeout")
            time.sleep_ms(200)
    print("Wi-Fi connected")
    return wlan


def make_client(on_message):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.verify_mode = ssl.CERT_NONE   # 암호화만 하고 서버 인증서 확인은 생략
    client_id = b"posture-imu-" + ubinascii.hexlify(os.urandom(4))
    client = MQTTClient(client_id, BROKER, port=PORT, user=secrets.MQTT_USER,
                        password=secrets.MQTT_PASSWORD, keepalive=30, ssl=tls)
    client.set_callback(on_message)
    return client


def now_ms():
    # ESP32는 2000년 기준 시간이라 1970년 기준으로 바꾼다
    offset = 946684800 if time.gmtime(0)[0] == 2000 else 0
    return int((time.time() + offset) * 1000)


def main():
    led = NeoPixel(Pin(LED_PIN, Pin.OUT), 1)

    def on_message(topic, msg):
        posture = parse_posture(msg)
        if posture is not None:
            led[0] = posture_to_rgb(posture)
            led.write()
            print("posture", posture, "-> LED", led[0])

    imu = MPU6050(I2C(0, sda=Pin(9), scl=Pin(8), freq=100000))
    print("Keep still: gyro calibration (2 s)")
    bias = calibrate_gyro(imu)

    wlan = connect_wifi()
    try:
        ntptime.settime()
        has_time = True
    except OSError:
        has_time = False

    client = make_client(on_message)
    client.connect()
    client.subscribe(POSTURE_TOPIC)   # 트윈이 남겨 둔(retain) 마지막 자세가 바로 들어온다
    print("MQTT connected")

    angles = accel_angles(*imu.read()[:3]) + (0.0,)   # 처음 기울기는 가속도로, yaw는 0에서 시작
    last_us = time.ticks_us()
    last_pub = time.ticks_ms()
    count = 0
    try:
        while True:
            start = time.ticks_ms()
            ax, ay, az, gx, gy, gz = imu.read()
            now_us = time.ticks_us()
            dt = time.ticks_diff(now_us, last_us) / 1000000
            last_us = now_us
            angles = update_angles(angles, (ax, ay, az), (gx - bias[0], gy - bias[1], gz - bias[2]), dt)

            if time.ticks_diff(start, last_pub) >= PUBLISH_MS:
                last_pub = start
                if not wlan.isconnected():
                    raise RuntimeError("Wi-Fi disconnected")
                msg = {"r": round(angles[0], 1), "p": round(angles[1], 1), "y": round(angles[2], 1)}
                if has_time:
                    msg["t"] = now_ms()
                client.publish(IMU_TOPIC, json.dumps(msg).encode())
                client.check_msg()   # 받은 메시지가 있으면 on_message 실행
                count += 1
                if count % 5 == 0:   # 1초에 한 번 출력
                    print("imu", msg)

            time.sleep_ms(max(0, SAMPLE_MS - time.ticks_diff(time.ticks_ms(), start)))
    finally:
        led[0] = (0, 0, 0)
        led.write()


if __name__ == "__main__":
    main()
