"""11/24 실습 ①: ESP32(발행) -> 공개 EMQX 브로커 -> PC(구독).
khu/pcomp/{id}/imu (ESP32 기울기)와 /posture (트윈에서 고른 자세)를 받아 터미널에 출력한다.

실행:  python pc/imu_subscriber.py            (ID 기본값 seogh)
       python pc/imu_subscriber.py --id seogh --every 1   (/imu를 모두 출력)
종료:  Ctrl+C
"""
import argparse
import re
import time
import uuid

import paho.mqtt.client as mqtt

BROKER = "broker.emqx.io"   # ESP32와 같은 공개 브로커 (TCP 1883, 비밀번호 없음)
PORT = 1883


def main():
    parser = argparse.ArgumentParser(description="ESP32 IMU · 트윈 자세 MQTT 구독기")
    parser.add_argument("--id", default="seogh", help="웹 · ESP32와 같은 연결 ID")
    parser.add_argument("--every", type=int, default=5, help="/imu는 N개에 하나만 출력 (0.05초마다 와서 많다)")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,12}", args.id):
        parser.error("ID는 영문 · 숫자 · - · _ 로 1~12자")

    base = f"khu/pcomp/{args.id}"
    topics = [base + "/imu", base + "/posture"]
    counts = {t: 0 for t in topics}

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print("연결 실패:", reason_code)
            return
        client.subscribe([(t, 0) for t in topics])   # 다시 연결돼도 여기서 다시 구독한다
        print(f"연결됨 {BROKER} · 구독 {', '.join(topics)}")

    def on_message(client, userdata, msg):
        counts[msg.topic] += 1
        if msg.topic.endswith("/imu") and counts[msg.topic] % max(1, args.every):
            return
        print(time.strftime("%H:%M:%S"), f"#{counts[msg.topic]}", msg.topic, msg.payload.decode(errors="replace"))

    def on_disconnect(client, userdata, flags, reason_code, properties):
        print("연결 끊김:", reason_code, "· 자동으로 다시 연결합니다")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="posture-pc-" + uuid.uuid4().hex[:8])
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    client.connect(BROKER, PORT, keepalive=30)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("종료")
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
