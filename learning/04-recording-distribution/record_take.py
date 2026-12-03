# 자세 한 번(30초) 기록: python record_take.py <CSV 파일> <자세> <회차> [COM 포트]
# 자세: good · cross_left · cross_right · perch · empty
# 보드에서 board_read30.py를 RAM으로 돌려 0.2초마다 4개 값을 받고, CSV 파일에 자세 · 회차를 붙여 쌓는다.
import csv
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SENSORS = ["thighL", "thighR", "hipL", "hipR"]
LABELS = ["good", "cross_left", "cross_right", "perch", "empty"]

out, label, take = sys.argv[1], sys.argv[2], int(sys.argv[3])
port = sys.argv[4] if len(sys.argv) > 4 else "COM4"
if label not in LABELS:
    sys.exit("자세는 " + " · ".join(LABELS) + " 중 하나")

res = subprocess.run(["mpremote", "connect", port, "run", os.path.join(HERE, "board_read30.py")],
                     capture_output=True, text=True, timeout=60)
rows = []
for line in res.stdout.splitlines():
    parts = line.strip().split(",")
    if len(parts) == 5 and parts[0].isdigit():
        rows.append([int(p) for p in parts])
if not rows:
    sys.exit("값을 못 받음: " + (res.stderr or res.stdout)[-300:])

new = not os.path.exists(out)
with open(out, "a", newline="") as f:
    w = csv.writer(f)
    if new:
        w.writerow(["label", "take", "ms"] + SENSORS)
    for r in rows:
        w.writerow([label, take] + r)

print("{} {}회: {}개".format(label, take, len(rows)))
for i, s in enumerate(SENSORS):
    col = [r[i + 1] for r in rows]
    print("  {:7s} 평균 {:4d}  최소 {:4d}  최대 {:4d}".format(s, sum(col) // len(col), min(col), max(col)))
