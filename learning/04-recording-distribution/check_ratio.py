# 비율 판정 시험 — 원래 값 규칙(v1 · v2)과 비율 규칙을 1 · 2 · 3차 데이터로 나란히 비교한다.
# 실행: python learning/04-recording-distribution/check_ratio.py   ("트윈 (v3)" 줄 = 지금 posture-twin.html의 JUDGE)
#
# 비율 규칙 (위에서부터 먼저 걸리는 것):
#   1) 4개 합 < S (또는 가장 큰 센서 < S) → 자리 비움   (사람이 없으면 값이 다 작아서 비율은 못 믿는다)
#   2) 좌우 = 왼 허벅지 ÷ (왼+오른) < A    → 왼다리 꼬기 (올린 다리 쪽 허벅지가 뜬다)
#      좌우 > B                           → 오른다리 꼬기
#   3) 앞뒤 = 허벅지 둘 ÷ 4개 합 > C       → 걸터앉기   (엉덩이가 앞으로 나와 허벅지 쪽에 무게가 실린다)
#   4) 나머지                              → 바른 자세
# 기준값 S · A · B · C는 v1 · v2와 같은 방법으로 만든다: 회차 평균 범위 사이 빈 구간의 가운데.
# 자리 비움은 두 방법을 비교한다: "합" = 4개 합, "최대" = 4개 중 가장 큰 값 (앉으면 허벅지 하나는 꼭 세게 눌린다).
import csv
import os
import re
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = {"1차": "2026-12-02_1st-test_1k.csv", "2차": "2026-12-04_trial2.csv", "3차": "2026-12-06_trial3.csv"}
LABELS = ["good", "cross_left", "cross_right", "perch", "empty"]   # 1차의 lean(숙임)은 12/2에 뺀 자세라 쓰지 않는다
NAMES = {"good": "바른 자세", "cross_left": "왼다리 꼬기", "cross_right": "오른다리 꼬기", "perch": "걸터앉기", "empty": "자리 비움"}
RAW = {"v1": (2462, 2364, 1925), "v2": (1925, 2187, 1811)}          # 원래 값 기준 (왼 허벅지 · 오른 허벅지 · 오른 엉덩이)
LONG = 25                                                           # 5초 = 0.2초 × 25개 (트윈 HOLD_MS, 12/8 10초 → 12/12 5초)


def load(day):
    """한 날의 기록을 {(자세, 회차): [[왼 허벅지, 오른 허벅지, 왼 엉덩이, 오른 엉덩이], ...]}로 읽는다."""
    takes = {}
    with open(os.path.join(HERE, DAYS[day])) as f:
        for r in csv.DictReader(f):
            if r["label"] in LABELS:
                takes.setdefault((r["label"], r["take"]), []).append([int(r[k]) for k in ("thighL", "thighR", "hipL", "hipR")])
    return takes


def features(v):
    """센서 4개 → 4개 합 · 좌우 비율 · 앞뒤 비율 · 가장 큰 값."""
    tl, tr, hl, hr = v
    total = tl + tr + hl + hr
    lr = tl / (tl + tr) if tl + tr else 0.5      # 허벅지가 둘 다 0이면 가운데로 둔다 (그때는 자리 비움에서 먼저 걸린다)
    fb = (tl + tr) / total if total else 0
    return total, lr, fb, max(v)


def judge_ratio(v, th):
    kind, s, a, b, c = th
    total, lr, fb, top = features(v)
    if (total if kind == "합" else top) < s:
        return "empty"
    if lr < a:
        return "cross_left"
    if lr > b:
        return "cross_right"
    if fb > c:
        return "perch"
    return "good"


def judge_raw(v, th):
    """트윈 judgePosture()와 같은 규칙. 다리 꼬기는 낮은 허벅지 쪽으로 왼 · 오른을 나눈다."""
    tl, tr, _, hr = v
    low_l, low_r = tl < th[0], tr < th[1]
    if low_l and low_r:
        return "empty"
    if low_l:
        return "cross_left"
    if low_r:
        return "cross_right"
    if hr < th[2]:
        return "perch"
    return "good"


def take_means(data, idx):
    """자세별 회차 평균 목록 (idx: 0 = 4개 합, 1 = 좌우, 2 = 앞뒤, 3 = 가장 큰 값)."""
    out = {lab: [] for lab in LABELS}
    for takes in data:
        for (lab, _), rows in takes.items():
            out[lab].append(st.mean(features(v)[idx] for v in rows))
    return out


def middle(low_side, high_side):
    """낮아야 하는 쪽 최고와 높아야 하는 쪽 최저 사이 가운데. 겹치면 None."""
    lo, hi = max(low_side), min(high_side)
    return (lo + hi) / 2 if lo < hi else None


def make_ratio(data, kind):
    """기준값 S · A · B · C를 주어진 날들의 회차 평균으로 만든다 (kind: 자리 비움을 "합"으로 볼지 "최대"로 볼지)."""
    tot, lr, fb = take_means(data, 0 if kind == "합" else 3), take_means(data, 1), take_means(data, 2)
    seated = tot["good"] + tot["cross_left"] + tot["cross_right"] + tot["perch"]
    s = middle(tot["empty"], seated)                                   # 자리 비움 vs 앉은 자세 전부
    a = middle(lr["cross_left"], lr["good"] + lr["perch"])             # 왼다리 꼬기 vs 다리를 안 꼰 자세
    b = middle(lr["good"] + lr["perch"], lr["cross_right"])            # 다리를 안 꼰 자세 vs 오른다리 꼬기
    c = middle(fb["good"], fb["perch"])                                # 바른 자세 vs 걸터앉기
    return kind, s, a, b, c


def check(takes, judge, th):
    """오판 수 · 5초 넘게 이어진 오판이 있던 회차 · 오판 내용."""
    wrong = total = long_takes = 0
    what = {}
    for (lab, take), rows in sorted(takes.items()):
        run = best = 0
        for v in rows:
            got = judge(v, th)
            total += 1
            if got != lab:
                wrong += 1
                what[(lab, got)] = what.get((lab, got), 0) + 1
                run += 1
                best = max(best, run)
            else:
                run = 0
        if best >= LONG:
            long_takes += 1
    return wrong, total, long_takes, what


def show_th(name, th):
    if None in th:
        print(f"  {name}: 회차 평균이 겹쳐서 기준값을 못 만듦 {th}")
    else:
        what = "4개 합" if th[0] == "합" else "가장 큰 센서"
        print(f"  {name}: {what} < {th[1]:.0f} · 좌우 < {th[2]:.3f} 또는 > {th[3]:.3f} · 앞뒤 > {th[4]:.3f}")


data = {day: load(day) for day in DAYS}
cands = {}
twin = re.search(r"const JUDGE = \{ top: ([\d.]+), lrLow: ([\d.]+), lrHigh: ([\d.]+), fb: ([\d.]+) \}",
                 open(os.path.join(HERE, "..", "..", "posture-twin.html"), encoding="utf-8").read())
if twin:   # 지금 트윈에 들어 있는 기준값 (숫자를 한 곳에서만 고치려고 트윈에서 읽는다)
    cands["트윈 (v3)"] = ("최대",) + tuple(float(x) for x in twin.groups())
for kind in ("합", "최대"):
    cands[f"비율({kind})-1차"] = make_ratio([data["1차"]], kind)
    cands[f"비율({kind})-2차"] = make_ratio([data["2차"]], kind)
print("기준값")
for name, th in RAW.items():
    print(f"  {name} (원래 값): 왼 허벅지 < {th[0]} · 오른 허벅지 < {th[1]} · 오른 엉덩이 < {th[2]}")
for name, th in cands.items():
    show_th(name, th)

print("\n오판 (0.2초 값 기준, 다리 꼬기는 왼 · 오른까지 맞아야 정답 = 트윈 판정과 같은 5가지) · [5초 넘게 이어진 오판이 있던 회차]")
print("  기준            " + "".join(f"{day:>22}" for day in DAYS))
rows = [(n, judge_raw, th) for n, th in RAW.items()] + [(n, judge_ratio, th) for n, th in cands.items() if None not in th]
details = []
for name, judge, th in rows:
    cells = []
    for day in DAYS:
        w, t, lg, what = check(data[day], judge, th)
        cells.append(f"{w:>5}/{t} [{lg}]")
        for (lab, got), n in sorted(what.items(), key=lambda x: -x[1]):
            details.append(f"  {name} {day}: {NAMES[lab]} → {NAMES[got]} {n}개")
    print(f"  {name:<14}" + "".join(f"{c:>22}" for c in cells))

print("\n오판 내용")
print("\n".join(details) if details else "  없음")

print("\n자세별 비율 (회차 평균 최저~최고)")
for day in DAYS:
    lr, fb, tot = take_means([data[day]], 1), take_means([data[day]], 2), take_means([data[day]], 0)
    print(f"  {day}: " + " | ".join(f"{NAMES[l]} 좌우 {min(lr[l]):.2f}~{max(lr[l]):.2f} 앞뒤 {min(fb[l]):.2f}~{max(fb[l]):.2f} 합 {min(tot[l]):.0f}~{max(tot[l]):.0f}" for l in LABELS))
