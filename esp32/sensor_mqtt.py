# 방석 압력센서 4개 값을 EMQX Cloud로 0.2초마다 보내고 (과제 ①: 누르면 트윈 원판 색이 바뀜),
# 트윈에서 고른 자세 색으로 내장 LED를 켠다 (과제 ②: 트윈 → ESP32 LED).
# 12/8: 트윈이 부적절한 자세 알림을 띄우면 /alert {"alert": true}를 보내고, 그동안 LED는 빨강 (꺼지면 자세 색으로).
# 12/10 칸 ⑧: Wi-Fi나 브로커 연결이 끊기면 멈추지 않고 RETRY_MS마다 다시 연결한다 (그동안 LED 파랑).
#   다시 붙으면 트윈이 retain으로 남겨 둔 마지막 자세 · 알림이 바로 들어와 LED 색이 돌아온다.

import gc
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
from umqtt.simple import MQTTClient, MQTTException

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
LINK_COLOR = (0, 0, 255)      # 연결 중 · 재연결 중: 파랑 (알림 · 자세 색보다 먼저. 끊긴 동안은 트윈 판정을 못 받으니까)
RETRY_MS = 2000               # 끊긴 뒤 다시 연결을 시도하는 간격 (트윈 mqtt.js reconnectPeriod 2000과 같게)
WIFI_TIMEOUT_MS = 20000       # 핫스팟을 찾는 데 이만큼 기다리고, 안 되면 RETRY_MS 뒤 다시
MQTT_TIMEOUT_S = 10           # 브로커가 이 시간 안에 답하지 않으면 끊긴 것으로 본다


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


def connect_wifi(wlan, timeout_ms=WIFI_TIMEOUT_MS):
    # 붙으면 True, 시간 안에 못 붙으면 False (예전처럼 멈추지 않고 main이 RETRY_MS 뒤 다시 부른다)
    if wlan.isconnected():
        return True
    try:
        wlan.disconnect()    # 끊긴 핫스팟에 붙으려던 시도가 남아 있으면 정리하고 처음부터
        wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
    except OSError as e:
        print("Wi-Fi connect error", e)
    start = time.ticks_ms()
    while not wlan.isconnected():
        if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
            print("Wi-Fi timeout")
            return False
        time.sleep_ms(200)
    print("Wi-Fi connected")
    return True


def make_client(on_message):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.verify_mode = ssl.CERT_NONE   # 암호화만 하고 서버 인증서 확인은 생략
    client_id = b"posture-seat-" + ubinascii.hexlify(os.urandom(4))
    client = MQTTClient(client_id, BROKER, port=PORT, user=secrets.MQTT_USER,
                        password=secrets.MQTT_PASSWORD, keepalive=30, ssl=tls)
    client.set_callback(on_message)
    return client


def connect_mqtt(on_message):
    # 새 클라이언트로 브로커에 붙고 두 토픽을 다시 구독한다. 실패하면 소켓을 닫고 OSError · MQTTException을 그대로 올린다
    gc.collect()   # 암호화 연결(TLS)은 메모리를 많이 써서, 다시 붙기 전에 앞 연결이 남긴 것을 치운다
    client = make_client(on_message)
    try:
        client.connect(timeout=MQTT_TIMEOUT_S)
        client.subscribe(POSTURE_TOPIC)   # 트윈이 남겨 둔(retain) 마지막 자세가 바로 들어온다
        client.subscribe(ALERT_TOPIC)     # 알림도 retain: 보드를 나중에 켜도 · 다시 붙어도 지금 알림 중인지 안다
    except (OSError, MQTTException):
        close_quietly(client)
        raise
    return client


def close_quietly(client):
    # 끊긴 연결은 disconnect 패킷도 못 보내니 소켓만 닫는다 (이미 닫혔으면 무시)
    try:
        client.sock.close()
    except (OSError, AttributeError):
        pass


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
    state = {"posture": (0, 0, 0), "alert": False, "linked": False}   # 마지막 자세 색 · 알림 중인지 · 브로커에 붙어 있는지

    def show_led():
        if not state["linked"]:
            led[0] = scale(LINK_COLOR)
        else:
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

    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    client = None
    has_time = False
    count = 0
    try:
        while True:
            if client is None:   # 처음 켰을 때 · 끊긴 뒤: 붙을 때까지 RETRY_MS마다 다시
                state["linked"] = False
                show_led()
                if not connect_wifi(wlan):
                    time.sleep_ms(RETRY_MS)
                    continue
                if not has_time:   # 시각은 한 번만 맞추면 된다 (실패하면 다음 연결 때 다시)
                    try:
                        ntptime.settime()
                        has_time = True
                    except OSError:
                        pass
                try:
                    client = connect_mqtt(on_message)
                except (OSError, MQTTException) as e:   # 브로커가 안 받아 줌 (MQTTException 숫자 = 거절 이유)
                    print("MQTT connect failed", e)
                    client = None
                    time.sleep_ms(RETRY_MS)
                    continue
                state["linked"] = True
                show_led()
                print("MQTT connected")

            start = time.ticks_ms()
            msg = {"seat": [adc.read() for adc in adcs]}
            if has_time:
                msg["t"] = now_ms()
            try:
                if not wlan.isconnected():
                    raise OSError("Wi-Fi lost")
                client.publish(SENSOR_TOPIC, json.dumps(msg).encode())
                client.check_msg()   # 받은 메시지가 있으면 on_message 실행
            except OSError as e:     # 핫스팟 꺼짐 · 브로커 끊김 → 소켓을 닫고 위에서 다시 연결
                print("connection lost", e)
                close_quietly(client)
                client = None
                continue
            count += 1
            if count % 5 == 0:   # 1초에 한 번 출력
                print("seat", msg["seat"])
            time.sleep_ms(max(0, PUBLISH_MS - time.ticks_diff(time.ticks_ms(), start)))
    finally:
        led[0] = (0, 0, 0)
        led.write()


if __name__ == "__main__":
    main()
