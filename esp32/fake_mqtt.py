"""2단계: 센서 없이 ESP32 -> 공개 MQTT -> posture-twin.html.
보드의 secrets.py에 WIFI_SSID, WIFI_PASSWORD를 직접 설정한다.
자동 재연결은 칸 ⑧에서 다룬다. 지금은 실패하면 멈추고 다시 실행한다.
"""
import network
import ntptime
import time
import os
import ubinascii
import json
from umqtt.simple import MQTTClient
from secrets import WIFI_SSID, WIFI_PASSWORD

BROKER = "broker.emqx.io"
DEVICE_ID = "seogh"  # 웹의 연결 ID와 같게
PERIOD_MS = 200      # PROGRESS.md의 전송 간격
# 판정 기준이 아닌 통신 확인용 숫자. 5초마다 두 묶음을 번갈아 보낸다.
FAKE_SEATS = ([1000, 2000, 3000, 4000], [1500, 2500, 3500, 450])


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("Wi-Fi connecting (2.4 GHz)...")
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        started = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), started) >= 20000:
                wlan.disconnect()
                raise RuntimeError("Wi-Fi timeout: check 2.4 GHz and secrets.py locally")
            time.sleep_ms(200)
    print("Wi-Fi connected")  # SSID/비밀번호는 출력하지 않는다.
    return wlan


def sync_clock():
    try:
        ntptime.settime()
    except OSError:
        print("NTP unavailable: sending seat only; latency is not measured")
        return False
    print("Clock synced (NTP; cross-device latency is approximate)")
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
    wlan = connect_wifi()
    clock_ready = sync_clock()
    topic = ("khu/pcomp/" + DEVICE_ID + "/sensor").encode()
    client_id = b"posture-esp32-" + ubinascii.hexlify(os.urandom(4))
    client = MQTTClient(client_id, BROKER, port=1883, keepalive=30)
    connected = False
    try:
        client.connect()
        connected = True
        client.sock.settimeout(8)
        print("MQTT connected:", BROKER, topic.decode())
        print("Fake values only. Ctrl+C to stop.")
        count = 0
        while True:
            started = time.ticks_ms()
            if not wlan.isconnected():
                raise RuntimeError("Wi-Fi disconnected: run again after checking network")
            seat = FAKE_SEATS[(count // 25) % len(FAKE_SEATS)]
            if count % 25 == 0:
                print("switching to", seat)
            msg = {"seat": seat}
            if clock_ready:
                msg["t"] = unix_ms()  # Date.now()와 같은 Unix 밀리초 (보드 시계 정밀도에 주의)
            client.publish(topic, json.dumps(msg).encode(), retain=False, qos=0)
            count += 1
            if count % 5 == 0:
                print("sent", count, seat)
            elapsed = time.ticks_diff(time.ticks_ms(), started)
            time.sleep_ms(max(0, PERIOD_MS - elapsed))
    finally:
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
    except Exception as exc:
        # 예외 본문 대신 종류와 안전한 숫자 오류 코드만 출력한다.
        code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else ""
        print("Stopped:", type(exc).__name__, code, "- check Wi-Fi, umqtt.simple and broker; then run again")
