# 방석 압력센서 4개 값을 EMQX Cloud로 0.2초마다 보내고 (과제 ①: 누르면 트윈 원판 색이 바뀜),
# 트윈에서 고른 자세 색으로 내장 LED를 켠다 (과제 ②: 트윈 → ESP32 LED).
# 12/8: 트윈이 부적절한 자세 알림을 띄우면 /alert {"alert": true}를 보내고, 그동안 LED는 빨강 (꺼지면 자세 색으로).

import json
import os
import ssl
import time

import network
import ntptime
import secrets
import ubinascii
from machine import ADC, Pin
from neopixel import NeoPixel
from umqtt.simple import MQTTClient

BROKER = "d67192c0.ala.asia-southeast1.emqxsl.com"
PORT = 8883
SENSOR_TOPIC = b"khu/pcomp/seogh/sensor"
POSTURE_TOPIC = b"khu/pcomp/seogh/posture"
ALERT_TOPIC = b"khu/pcomp/seogh/alert"
PINS = [1, 7, 3, 5]   # 트윈 원판 1~4 = 왼 허벅지 · 오른 허벅지 · 왼 엉덩이 · 오른 엉덩이 (빵판 왼쪽 3 · 9 · 5 · 7번 줄)
PUBLISH_MS = 200      # EMQX Serverless는 초당 10개까지 받는다
LED_PIN = 48
LED_BRIGHTNESS = 0.1
# 자세 -> LED 색. 트윈 범례와 같은 뜻이고, LED는 초록이 강하게 보여서 주황은 초록을 줄였다
POSTURE_COLORS = {
    "good": (0, 255, 0),      # 바른 자세: 초록
    "cross_left": (255, 64, 0),    # 왼다리 꼬기: 주황
    "cross_right": (255, 64, 0),   # 오른다리 꼬기: 주황 (왼 · 오른 같은 색, 이름은 트윈 화면에)
    "perch": (160, 0, 255),   # 걸터앉기: 보라
    "empty": (0, 0, 0),       # 자리 비움: 끔
}
ALERT_COLOR = (255, 0, 0)     # 부적절한 자세 알림 중: 빨강 (자세 색보다 먼저)


def scale(rgb, brightness=LED_BRIGHTNESS):
    return tuple(int(v * brightness + 0.5) for v in rgb)


def posture_to_rgb(posture, brightness=LED_BRIGHTNESS):
    return scale(POSTURE_COLORS[posture], brightness)


def parse_alert(msg):
    # {"alert": true} → True, {"alert": false} → False, 그 밖은 None (무시)
    try:
        alert = json.loads(msg)["alert"]
    except (ValueError, KeyError, TypeError):
        return None
    return alert if isinstance(alert, bool) else None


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
    client_id = b"posture-seat-" + ubinascii.hexlify(os.urandom(4))
    client = MQTTClient(client_id, BROKER, port=PORT, user=secrets.MQTT_USER,
                        password=secrets.MQTT_PASSWORD, keepalive=30, ssl=tls)
    client.set_callback(on_message)
    return client


def now_ms():
    # ESP32는 2000년 기준 시간이라 1970년 기준으로 바꾼다
    offset = 946684800 if time.gmtime(0)[0] == 2000 else 0
    return int((time.time() + offset) * 1000)


def main():
    adcs = []
    for pin in PINS:
        adc = ADC(Pin(pin))
        adc.atten(ADC.ATTN_11DB)   # 0~약 3.1V를 0~4095로 읽는다
        adcs.append(adc)
    led = NeoPixel(Pin(LED_PIN, Pin.OUT), 1)
    state = {"posture": (0, 0, 0), "alert": False}   # 마지막 자세 색 · 알림 중인지

    def show_led():
        led[0] = scale(ALERT_COLOR) if state["alert"] else state["posture"]
        led.write()

    def on_message(topic, msg):
        if topic == ALERT_TOPIC:
            alert = parse_alert(msg)
            if alert is not None:
                state["alert"] = alert
                show_led()
                print("alert", alert, "-> LED", led[0])
            return
        posture = parse_posture(msg)
        if posture is not None:
            state["posture"] = posture_to_rgb(posture)
            show_led()
            print("posture", posture, "-> LED", led[0])

    wlan = connect_wifi()
    try:
        ntptime.settime()
        has_time = True
    except OSError:
        has_time = False

    client = make_client(on_message)
    client.connect()
    client.subscribe(POSTURE_TOPIC)   # 트윈이 남겨 둔(retain) 마지막 자세가 바로 들어온다
    client.subscribe(ALERT_TOPIC)     # 알림도 retain: 보드를 나중에 켜도 지금 알림 중인지 안다
    print("MQTT connected")

    count = 0
    try:
        while True:
            start = time.ticks_ms()
            if not wlan.isconnected():
                raise RuntimeError("Wi-Fi disconnected")
            msg = {"seat": [adc.read() for adc in adcs]}
            if has_time:
                msg["t"] = now_ms()
            client.publish(SENSOR_TOPIC, json.dumps(msg).encode())
            client.check_msg()   # 받은 메시지가 있으면 on_message 실행
            count += 1
            if count % 5 == 0:   # 1초에 한 번 출력
                print("seat", msg["seat"])
            time.sleep_ms(max(0, PUBLISH_MS - time.ticks_diff(time.ticks_ms(), start)))
    finally:
        led[0] = (0, 0, 0)
        led.write()


if __name__ == "__main__":
    main()
