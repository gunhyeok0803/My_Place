"""13주차 과제 ①·②: ESP32 <-> 내 EMQX Cloud(Serverless) <-> Web3D 트윈 (11/24 실습 코드를 클라우드로).
① 발행: MPU6050 기울기 -> khu/pcomp/{id}/imu  {"r":롤,"p":피치,"y":요 (도),"t":밀리초}, 0.2초마다
② 구독: 트윈의 의자 회전 khu/pcomp/{id}/object  {"yaw":0~359} -> 내장 RGB LED 색 (색상환)

배선 (USB를 뺀 상태에서): MPU6050 VCC->3V3, GND->GND, SDA->GPIO 9, SCL->GPIO 8 (압력센서 4~7과 안 겹침)
  11/29 실제로 꽂힌 대로 맞춤 (BLE 연습 때는 SDA 8 · SCL 9). 스캔 [104]로 확인
보드의 secrets.py (사용자가 직접): WIFI_SSID, WIFI_PASSWORD, MQTT_USER, MQTT_PASSWORD (EMQX 콘솔의 보드용 사용자)
실행: mpremote run esp32/imu_led_mqtt.py   (umqtt.simple은 ssl.mpy와 함께 설치된 새 버전이어야 TLS가 된다)
시작하고 2초는 보드를 가만히 둔다 (자이로 영점). 끊기면 멈추므로 다시 실행한다.
MPU6050이 연결돼 있지 않으면 /imu는 보내지 않고 LED(②)만 동작한다.
"""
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

CLOUD = True             # False면 공개 브로커로 되돌린다 (클라우드가 안 될 때 보드 문제인지 계정 문제인지 가르기용)
CLOUD_HOST = "d67192c0.ala.asia-southeast1.emqxsl.com"   # 내 EMQX Serverless 배포. 주소는 공개돼도 되고 계정은 secrets.py에
PUBLIC_HOST = "broker.emqx.io"
DEVICE_ID = "seogh"      # 웹의 연결 ID와 같게
SAMPLE_MS = 10           # IMU 읽기 간격 (100Hz)
PUBLISH_MS = 200         # /imu 보내는 간격 (5Hz). Serverless는 클라이언트당 초당 10개가 상한이라 100 밑으로 내리면 안 된다
ALPHA = 0.98             # 상보 필터에서 자이로를 믿는 비율 (나머지 1-ALPHA는 가속도). 바꿔 가며 실험
CALIBRATE_SAMPLES = 200  # 시작할 때 가만히 둔 자이로를 평균 내서 영점으로 (약 2초)
LED_PIN = 48             # ESP32-S3 Super Mini 내장 RGB LED (WS2812)
LED_BRIGHTNESS = 0.1     # 0~1. 1이면 눈이 부시다


class MPU6050:
    """mpu-ble 연습의 드라이버와 같다. read()는 g와 도/초로 바꿔서 돌려준다."""

    def __init__(self, i2c, address=0x68):
        self.i2c = i2c
        self.address = address
        who_am_i = i2c.readfrom_mem(address, 0x75, 1)[0]
        if who_am_i != 0x68:
            raise ValueError("Unexpected WHO_AM_I: 0x%02X" % who_am_i)
        i2c.writeto_mem(address, 0x6B, b"\x00")  # 깨우기
        i2c.writeto_mem(address, 0x1B, b"\x00")  # 자이로 +-250 도/초 -> 131 = 1도/초
        i2c.writeto_mem(address, 0x1C, b"\x00")  # 가속도 +-2g -> 16384 = 1g

    def read(self):
        ax, ay, az, _temp, gx, gy, gz = struct.unpack(">7h", self.i2c.readfrom_mem(self.address, 0x3B, 14))
        return ax / 16384, ay / 16384, az / 16384, gx / 131, gy / 131, gz / 131


def wrap180(angle):
    return (angle + 180) % 360 - 180


def accel_angles(ax, ay, az):
    """중력 방향만으로 구한 롤 · 피치 (도). 가만히 있을 때만 맞고, 흔들면 튄다."""
    roll = math.degrees(math.atan2(ay, az))
    pitch = math.degrees(math.atan2(-ax, math.sqrt(ay * ay + az * az)))
    return roll, pitch


def update_angles(angles, accel, gyro, dt, alpha=ALPHA):
    """상보 필터. 자이로 x 시간을 더해 빠른 움직임을 따라가고, 가속도 각도로 조금씩 끌어당겨 흐름을 막는다.
    요(바닥과 수평으로 도는 것)는 중력으로 알 수 없어서 자이로만 더한다 -> 시간이 지나면 조금씩 흐른다."""
    roll, pitch, yaw = angles
    acc_roll, acc_pitch = accel_angles(*accel)
    gx, gy, gz = gyro
    roll = alpha * (roll + gx * dt) + (1 - alpha) * acc_roll
    pitch = alpha * (pitch + gy * dt) + (1 - alpha) * acc_pitch
    yaw = wrap180(yaw + gz * dt)
    return roll, pitch, yaw


def calibrate_gyro(imu, samples=CALIBRATE_SAMPLES):
    """가만히 있어도 0이 아닌 자이로 값(치우침)을 평균 내서 나중에 뺀다."""
    sx = sy = sz = 0.0
    for _ in range(samples):
        _ax, _ay, _az, gx, gy, gz = imu.read()
        sx += gx
        sy += gy
        sz += gz
        time.sleep_ms(SAMPLE_MS)
    return sx / samples, sy / samples, sz / samples


def hue_to_rgb(hue, brightness=LED_BRIGHTNESS):
    """색상환 각도 -> (R, G, B) 0~255. 0도 빨강 · 120도 초록 · 240도 파랑. 웹의 hsl(hue, 100%, 50%)과 같은 색."""
    hue %= 360
    x = 1 - abs((hue / 60) % 2 - 1)
    r, g, b = ((1, x, 0), (x, 1, 0), (0, 1, x), (0, x, 1), (x, 0, 1), (1, 0, x))[int(hue // 60)]
    scale = 255 * brightness
    return int(r * scale + 0.5), int(g * scale + 0.5), int(b * scale + 0.5)


def parse_yaw(msg):
    """트윈이 보낸 {"yaw":0~359}에서 각도만 꺼낸다. 형식이 다르면 None."""
    try:
        yaw = json.loads(msg)["yaw"]
    except (ValueError, KeyError, TypeError):
        return None
    return yaw if isinstance(yaw, int) and 0 <= yaw < 360 else None


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("Wi-Fi connecting (2.4 GHz)...")
        wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
        started = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), started) >= 20000:
                wlan.disconnect()
                raise RuntimeError("Wi-Fi timeout: check 2.4 GHz and secrets.py locally")
            time.sleep_ms(200)
    print("Wi-Fi connected")  # SSID/비밀번호는 출력하지 않는다.
    return wlan


def mqtt_settings():
    """(주소, 포트, 사용자, 비밀번호, TLS) 묶음. 클라우드는 TLS 8883 + 계정, 공개는 1883 + 계정 없음."""
    if not CLOUD:
        return PUBLIC_HOST, 1883, None, None, None
    user = getattr(secrets, "MQTT_USER", "")
    password = getattr(secrets, "MQTT_PASSWORD", "")
    if not user or not password:
        raise RuntimeError("secrets.py needs MQTT_USER and MQTT_PASSWORD (board user in EMQX console)")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.verify_mode = ssl.CERT_NONE   # 주고받는 내용은 암호화하지만 서버 인증서는 확인하지 않는다 (CA 파일 없이 쓰는 수업용 설정)
    return CLOUD_HOST, 8883, user, password, tls


def keep_timeout(sock):
    """소켓이 영원히 기다리지 않게 8초 제한. TLS 소켓은 settimeout이 없어서 그대로 둔다 (끊김 처리는 ⑧ 재연결 칸)."""
    if hasattr(sock, "settimeout"):
        sock.settimeout(8)


def sync_clock():
    try:
        ntptime.settime()
    except OSError:
        print("NTP unavailable: sending without t; latency is not measured")
        return False
    return True


def unix_ms():
    # MicroPython 포트에 따라 epoch가 1970년 또는 2000년이다.
    offset = 946684800 if time.gmtime(0)[0] == 2000 else 0
    return int((time.time() + offset) * 1000)


def main():
    if not DEVICE_ID or len(DEVICE_ID) > 12 or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
        for c in DEVICE_ID
    ):
        raise ValueError("DEVICE_ID: use 1-12 letters, digits, _ or -")
    led = NeoPixel(Pin(LED_PIN, Pin.OUT), 1)
    led[0] = (0, 0, 0)
    led.write()

    def show_yaw(topic, msg):  # /object를 받으면 umqtt가 부른다
        yaw = parse_yaw(msg)
        if yaw is None:
            return
        led[0] = hue_to_rgb(yaw)
        led.write()
        print("object yaw", yaw, "-> LED", led[0])

    imu = bias = angles = None
    try:
        imu = MPU6050(I2C(0, sda=Pin(9), scl=Pin(8), freq=100000))
    except (OSError, ValueError) as error:   # 선이 안 꽂혀 있으면 I2C 읽기가 실패한다
        print("MPU6050 not found:", error, "-> LED only, /imu is not sent")
    if imu:
        print("Keep the board still: gyro calibration (2 s)")
        bias = calibrate_gyro(imu)
    wlan = connect_wifi()
    clock_ready = sync_clock()

    base = "khu/pcomp/" + DEVICE_ID
    imu_topic = (base + "/imu").encode()
    object_topic = (base + "/object").encode()
    host, port, user, password, tls = mqtt_settings()
    client = MQTTClient(b"posture-imu-" + ubinascii.hexlify(os.urandom(4)), host, port=port,
                        user=user, password=password, keepalive=30, ssl=tls)
    client.set_callback(show_yaw)
    connected = False
    try:
        print("MQTT connecting:", host, port, "TLS" if tls else "no TLS")
        client.connect()                 # 사용자 이름 · 비밀번호가 틀리면 MQTTException 5
        connected = True
        keep_timeout(client.sock)
        client.subscribe(object_topic)   # 트윈이 retain으로 남긴 마지막 각도가 있으면 곧 도착한다
        keep_timeout(client.sock)
        print("MQTT connected:", host, "pub", imu_topic.decode(), "sub", object_topic.decode())
        print("Ctrl+C to stop.")

        if imu:
            ax, ay, az, _gx, _gy, _gz = imu.read()
            angles = accel_angles(ax, ay, az) + (0.0,)   # 처음 기울기는 가속도로 바로 맞추고 요는 0에서 시작
        last_us = time.ticks_us()
        last_pub = last_ping = time.ticks_ms()
        count = 0
        while True:
            started = time.ticks_ms()
            if imu:
                ax, ay, az, gx, gy, gz = imu.read()
                now_us = time.ticks_us()
                dt = time.ticks_diff(now_us, last_us) / 1000000
                last_us = now_us
                angles = update_angles(angles, (ax, ay, az), (gx - bias[0], gy - bias[1], gz - bias[2]), dt)

            if time.ticks_diff(started, last_pub) >= PUBLISH_MS:
                last_pub = started
                if not wlan.isconnected():
                    raise RuntimeError("Wi-Fi disconnected: run again after checking network")
                if imu:
                    msg = {"r": round(angles[0], 1), "p": round(angles[1], 1), "y": round(angles[2], 1)}
                    if clock_ready:
                        msg["t"] = unix_ms()
                    client.publish(imu_topic, json.dumps(msg).encode(), retain=False, qos=0)
                    count += 1
                    if count % (1000 // PUBLISH_MS) == 0:   # 1초에 한 줄
                        print("imu", msg)
                elif time.ticks_diff(started, last_ping) >= 20000:
                    last_ping = started
                    client.ping()            # 보내는 게 없으면 브로커가 약 45초 뒤 끊으므로 살아 있다고 알린다
                client.check_msg()          # /object가 와 있으면 show_yaw 실행. 없으면 기다리지 않는다
                keep_timeout(client.sock)   # check_msg가 바꾼 소켓 대기 방식을 되돌린다
            time.sleep_ms(max(0, SAMPLE_MS - time.ticks_diff(time.ticks_ms(), started)))
    finally:
        led[0] = (0, 0, 0)
        led.write()
        if connected:
            try:
                client.disconnect()
            except OSError:
                pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped")
