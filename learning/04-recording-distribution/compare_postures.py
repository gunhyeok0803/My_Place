# ④ 미니 프로젝트 — 자세별 범위 비교 표
# 실행: python learning/04-recording-distribution/compare_postures.py [CSV 경로]
# 1) 자세 · 센서마다 회차 평균 5개의 최저~최고(범위)를 보여 주고
# 2) 자세 두 개씩 짝지어, 센서마다 범위가 겹치는지(빈 구간이 있는지) 계산한다.
#    빈 구간이 가장 넓은 센서와 그 가운데 값(기준값 후보)을 짝마다 한 줄로 보여 준다.
import csv
import os
import sys
from itertools import combinations

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "2026-12-02_1st-test_1k.csv")
SENSORS = ["thighL", "thighR", "hipL", "hipR"]
SENSOR_KO = {"thighL": "왼 허벅지", "thighR": "오른 허벅지", "hipL": "왼 엉덩이", "hipR": "오른 엉덩이"}
POSTURE_KO = {"good": "바른 자세", "cross_left": "왼다리 꼬기", "cross_right": "오른다리 꼬기",
              "lean": "숙임", "perch": "걸터앉기", "empty": "자리 비움"}

# 회차마다 값을 모은다: samples[자세][회차] = [[4개 값], ...]
samples = {}
with open(CSV_PATH, newline="") as f:
    for row in csv.DictReader(f):
        values = [int(row[s]) for s in SENSORS]
        samples.setdefault(row["label"], {}).setdefault(int(row["take"]), []).append(values)

# 회차 평균: take_means[자세][센서] = [회차1 평균, 회차2 평균, ...]
take_means = {}
for posture, takes in samples.items():
    take_means[posture] = {}
    for i, s in enumerate(SENSORS):
        take_means[posture][s] = [sum(v[i] for v in rows) / len(rows) for rows in takes.values()]

postures = [p for p in POSTURE_KO if p in take_means]

print("1) 자세별 범위 (회차 평균의 최저~최고)")
print("{:10s}".format("") + "".join("{:>14s}".format(SENSOR_KO[s]) for s in SENSORS))
for p in postures:
    cells = ["{:>6.0f}~{:<6.0f}".format(min(take_means[p][s]), max(take_means[p][s])) for s in SENSORS]
    print("{:10s}".format(POSTURE_KO[p]) + "".join("{:>14s}".format(c) for c in cells))


def gap(a, b):
    """두 범위 사이 빈 구간의 폭. 양수 = 안 겹침(빈 구간), 음수 = 겹친 폭."""
    lo_a, hi_a = min(a), max(a)
    lo_b, hi_b = min(b), max(b)
    if hi_a < lo_b:
        return lo_b - hi_a, (hi_a + lo_b) / 2
    if hi_b < lo_a:
        return lo_a - hi_b, (hi_b + lo_a) / 2
    return -(min(hi_a, hi_b) - max(lo_a, lo_b)), None


print("\n2) 자세 짝마다 가장 잘 갈리는 센서")
for a, b in combinations(postures, 2):
    best = max(SENSORS, key=lambda s: gap(take_means[a][s], take_means[b][s])[0])
    width, middle = gap(take_means[a][best], take_means[b][best])
    if middle is None:
        result = "모든 센서에서 겹침 (가장 덜 겹친 {} {:.0f})".format(SENSOR_KO[best], -width)
    else:
        result = "{} 빈 구간 {:.0f} → 기준값 후보 {:.0f}".format(SENSOR_KO[best], width, middle)
    print("{:6s} vs {:6s}: {}".format(POSTURE_KO[a], POSTURE_KO[b], result))
