# 보드에서 RAM으로 실행 (MicroPython): 방석 센서 4개를 0.2초마다 30초 동안 CSV 줄로 찍는다.
# 직접 실행하지 않고 record_take.py가 mpremote로 돌린다. 보드의 main.py는 건드리지 않는다.
from machine import ADC, Pin
import time

DURATION_S = 30
PINS = [1, 7, 3, 5]  # esp32/sensor_mqtt.py와 같은 순서: 왼 허벅지 · 오른 허벅지 · 왼 엉덩이 · 오른 엉덩이
adcs = []
for p in PINS:
    a = ADC(Pin(p))
    a.atten(ADC.ATTN_11DB)
    adcs.append(a)

print("ms,thighL,thighR,hipL,hipR")
t0 = time.ticks_ms()
while time.ticks_diff(time.ticks_ms(), t0) < DURATION_S * 1000:
    v = [a.read() for a in adcs]
    print("{},{},{},{},{}".format(time.ticks_diff(time.ticks_ms(), t0), *v))
    time.sleep(0.2)
