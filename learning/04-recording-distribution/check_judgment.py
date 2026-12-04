# 판정 시행착오 — 트윈의 판정 기준값(JUDGE)으로 기록을 판정해 오판을 센다.
# 실행: python learning/04-recording-distribution/check_judgment.py [--judge 왼허벅지,오른허벅지,오른엉덩이] <CSV> [<CSV> ...]
# 기준값은 posture-twin.html의 `const JUDGE = {...}` 줄에서 읽는다 (숫자를 한 곳에서만 고치려고).
# --judge를 주면 트윈 대신 그 후보 값으로 검사한다 (트윈에 넣기 전에 후보끼리 비교할 때).
# 판정 규칙은 posture-twin.html의 judgePosture()와 같아야 한다.
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TWIN = os.path.join(HERE, "..", "..", "posture-twin.html")
SENSORS = ["thighL", "thighR", "hipL", "hipR"]
TRUTH = {"good": "good", "cross_left": "cross", "cross_right": "cross", "perch": "perch", "empty": "empty"}
NAME = {"good": "바른 자세", "cross": "다리 꼬기", "perch": "걸터앉기", "empty": "자리 비움"}
HOLD = 50  # 0.2초 × 50 = 10초. plan.md "같은 상태가 약 10초 이어져야 상태 전환"

args = sys.argv[1:]
if args[:1] == ["--judge"]:
    values = [int(x) for x in args[1].split(",")]
    args = args[2:]
    where = "후보 (--judge)"
else:
    src = open(TWIN, encoding="utf-8").read()
    m = re.search(r"const JUDGE = \{ thighL: (\d+), thighR: (\d+), hipR: (\d+) \}", src)
    values = [int(m[1]), int(m[2]), int(m[3])]
    where = "트윈 JUDGE"
J = dict(zip(["thighL", "thighR", "hipR"], values))


def judge(v):
    low_l, low_r = v["thighL"] < J["thighL"], v["thighR"] < J["thighR"]
    if low_l and low_r:
        return "empty"
    if low_l != low_r:
        return "cross"
    if v["hipR"] < J["hipR"]:
        return "perch"
    return "good"


takes = {}  # (파일, 자세, 회차) -> 값 목록
for path in args:
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["label"] in TRUTH:
                takes.setdefault((os.path.basename(path), r["label"], int(r["take"])), []).append(
                    {s: int(r[s]) for s in SENSORS})

print("기준값 ({}): 왼 허벅지 < {thighL} · 오른 허벅지 < {thighR} · 오른 엉덩이 < {hipR}\n".format(where, **J))
print("1) 회차마다 오판 (0.2초 값 기준) · 10초 넘게 이어진 오판")
total = wrong = held = 0
for (path, label, take), rows in sorted(takes.items()):
    want = TRUTH[label]
    got = [judge(v) for v in rows]
    bad = [g for g in got if g != want]
    longest = run = 0
    for g in got:
        run = run + 1 if g != want else 0
        longest = max(longest, run)
    total += len(got); wrong += len(bad); held += longest >= HOLD
    note = ""
    if bad:
        top = max(set(bad), key=bad.count)
        note = " → 주로 {} · 가장 길게 {:.1f}초{}".format(NAME[top], longest * 0.2, " ⚠ 10초 넘음" if longest >= HOLD else "")
    print("  {} {:11s} {}회: {:3d}/{} 오판{}".format(path, label, take, len(bad), len(got), note))
print("  합계 {}/{} ({:.1f}%), 10초 넘게 이어진 오판이 있던 회차 {}개".format(wrong, total, wrong / total * 100, held))

print("\n2) 기준값까지 남은 여유 (회차 평균이 기준값에서 가장 가까운 것)")
means = {k: {s: sum(v[s] for v in rows) / len(rows) for s in SENSORS} for k, rows in takes.items()}
checks = [  # (센서, 기준값보다 낮아야 하는 자세, 높아야 하는 자세)
    ("thighL", ["cross_left", "empty"], ["good", "cross_right", "perch"]),
    ("thighR", ["cross_right", "empty"], ["good", "cross_left", "perch"]),
    ("hipR", ["perch"], ["good"]),
]
for s, lows, highs in checks:
    low = [mv[s] for k, mv in means.items() if k[1] in lows]
    high = [mv[s] for k, mv in means.items() if k[1] in highs]
    if low and high:
        print("  {:7s} 기준 {:4d}: 낮은 쪽 최고 {:4.0f} (여유 {:4.0f}) · 높은 쪽 최저 {:4.0f} (여유 {:4.0f})".format(
            s, J[s], max(low), J[s] - max(low), min(high), min(high) - J[s]))
