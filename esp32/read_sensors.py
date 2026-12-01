# ① 압력센서 회로 · ADC 미니 프로젝트 — 센서 4개 숫자 읽기
# 실행: mpremote run esp32/read_sensors.py   (멈춤: Ctrl+C)
# 보드에 저장하지 않고 RAM에서만 실행한다. 보드의 main.py는 건드리지 않는다.
from machine import ADC, Pin
import time

# 센서 순서: ①왼 허벅지 ②오른 허벅지 ③왼 엉덩이 ④오른 엉덩이
# 빵판 왼쪽 줄은 방석에서 선이 들어오는 순서대로 (11/29 배치):
# 3번 줄 GPIO 1 = 둘째(초록·흰), 5번 줄 GPIO 3 = 셋째(보라·회), 7번 줄 GPIO 5 = 넷째(주황·갈), 9번 줄 GPIO 7 = 첫째(파랑·노랑)
PINS = [7, 1, 3, 5]   # 출력 칸 순서는 첫째 · 둘째 · 셋째 · 넷째 그대로
PERIOD_S = 0.2  # MQTT로 보낼 주기와 같게

adcs = []
for pin in PINS:
    adc = ADC(Pin(pin))
    adc.atten(ADC.ATTN_11DB)  # 읽을 수 있는 전압 범위를 0~약 3.1V로 넓힌다
    adcs.append(adc)

print("   1    2    3    4   (0~4095)")
while True:
    values = [adc.read() for adc in adcs]
    print("{:4d} {:4d} {:4d} {:4d}".format(*values))
    time.sleep(PERIOD_S)
