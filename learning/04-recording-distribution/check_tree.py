# 결정 트리 비교 (12/11) — 짝 1차 피드백 "데이터셋 + 분류 모델"을 1 · 2 · 3차 기록으로 시험한다.
# 실행: python learning/04-recording-distribution/check_tree.py   (scikit-learn 필요: pip install scikit-learn)
#
# 지금 트윈 규칙(비율 v3)은 기준값을 내가 1차 회차 평균의 빈 구간 가운데로 정했다.
# 결정 트리는 같은 1차 기록을 주면 기준값을 스스로 고른다 → 1차로 학습, 2 · 3차로 시험해서 트윈 규칙과 나란히 본다.
#   트리(비율): 트윈과 같은 값 3개 = 가장 큰 센서 · 왼쪽 비중(왼 허벅지 ÷ 두 허벅지) · 앞쪽 비중(두 허벅지 ÷ 네 곳)
#   트리(원래 값): 센서 4개 값 그대로
# 깊이는 4까지 (자세 5개를 가르는 데 최소 4번 나눠야 한다). 0.2초 값 하나하나가 학습 · 시험 단위.
# 맨 아래는 학습 데이터를 늘린 경우: 1 · 2차로 학습하고 3차로 시험.
import csv
import os
import re

from sklearn.tree import DecisionTreeClassifier, export_text

HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = {"1차": "2026-12-02_1st-test_1k.csv", "2차": "2026-12-04_trial2.csv", "3차": "2026-12-06_trial3.csv"}
LABELS = ["good", "cross_left", "cross_right", "perch", "empty"]   # 1차의 lean(숙임)은 12/2에 뺀 자세라 쓰지 않는다
NAMES = {"good": "바른 자세", "cross_left": "왼다리 꼬기", "cross_right": "오른다리 꼬기", "perch": "걸터앉기", "empty": "자리 비움"}
LONG = 50                                                           # 10초 = 0.2초 × 50개


def load(day):
    """한 날의 기록을 [(자세, 회차, [왼 허벅지, 오른 허벅지, 왼 엉덩이, 오른 엉덩이]), ...]로 읽는다 (기록 순서 그대로)."""
    with open(os.path.join(HERE, DAYS[day])) as f:
        return [(r["label"], r["take"], [int(r[k]) for k in ("thighL", "thighR", "hipL", "hipR")])
                for r in csv.DictReader(f) if r["label"] in LABELS]


def ratio_features(v):
    """트윈 judgePosture()가 보는 값 3개."""
    tl, tr, hl, hr = v
    thighs = tl + tr
    lr = tl / thighs if thighs else 0.5
    total = thighs + hl + hr
    fb = thighs / total if total else 0
    return [max(v), lr, fb]


twin = re.search(r"const JUDGE = \{ top: ([\d.]+), lrLow: ([\d.]+), lrHigh: ([\d.]+), fb: ([\d.]+) \}",
                 open(os.path.join(HERE, "..", "..", "posture-twin.html"), encoding="utf-8").read())
TOP, LR_LOW, LR_HIGH, FB = (float(x) for x in twin.groups())   # 지금 트윈 기준값을 트윈에서 그대로 읽는다


def judge_twin(v):
    top, lr, fb = ratio_features(v)
    if top < TOP:
        return "empty"
    if lr < LR_LOW:
        return "cross_left"
    if lr > LR_HIGH:
        return "cross_right"
    if fb > FB:
        return "perch"
    return "good"


def check(rows, judge):
    """오판 수 · 0.2초 값 수 · 10초 넘게 이어진 오판이 있던 회차 수 · 오판 내용."""
    wrong = long_takes = 0
    what, run, best, cur = {}, 0, {}, None
    for lab, take, v in rows:
        if (lab, take) != cur:
            cur, run = (lab, take), 0
        got = judge(v)
        if got != lab:
            wrong += 1
            what[(lab, got)] = what.get((lab, got), 0) + 1
            run += 1
            best[cur] = max(best.get(cur, 0), run)
        else:
            run = 0
    long_takes = sum(1 for n in best.values() if n >= LONG)
    return wrong, len(rows), long_takes, what


data = {day: load(day) for day in DAYS}
train = data["1차"]
y = [lab for lab, _, _ in train]

tree_ratio = DecisionTreeClassifier(max_depth=4, random_state=0).fit([ratio_features(v) for _, _, v in train], y)
tree_raw = DecisionTreeClassifier(max_depth=4, random_state=0).fit([v for _, _, v in train], y)
judges = {
    "트윈 규칙 (비율 v3)": judge_twin,
    "트리 (비율 3개)": lambda v: tree_ratio.predict([ratio_features(v)])[0],
    "트리 (원래 값 4개)": lambda v: tree_raw.predict([v])[0],
}

print(f"트윈 기준값: 가장 큰 센서 < {TOP:.0f} · 왼쪽 비중 < {LR_LOW} 또는 > {LR_HIGH} · 앞쪽 비중 > {FB}\n")
print("트리 (비율 3개)가 1차에서 고른 기준 (class = 그 칸의 판정)")
print(export_text(tree_ratio, feature_names=["가장 큰 센서", "왼쪽 비중", "앞쪽 비중"], decimals=3))
print("트리 (원래 값 4개)가 1차에서 고른 기준")
print(export_text(tree_raw, feature_names=["왼 허벅지", "오른 허벅지", "왼 엉덩이", "오른 엉덩이"], decimals=0))

print("오판 (0.2초 값 기준) · [10초 넘게 이어진 오판이 있던 회차] — 1차는 학습에 쓴 날, 2 · 3차는 학습에 안 쓴 날")
print(f"  {'':<20}" + "".join(f"{d:>16}" for d in DAYS) + f"{'합계':>16}")
details = []
for name, judge in judges.items():
    cells, tw, tt = [], 0, 0
    for day in DAYS:
        w, t, lg, what = check(data[day], judge)
        cells.append(f"{w}/{t} [{lg}]")
        tw, tt = tw + w, tt + t
        details += [f"  {name} {day}: {NAMES[a]} → {NAMES[b]} {n}개" for (a, b), n in sorted(what.items(), key=lambda x: -x[1])]
    print(f"  {name:<20}" + "".join(f"{c:>16}" for c in cells) + f"{f'{tw}/{tt}':>16}")
print("\n오판 내용")
print("\n".join(details) if details else "  없음")

print("\n학습 데이터를 늘리면: 트리 (비율 3개)를 1 · 2차로 학습 → 3차로 시험")
train2 = data["1차"] + data["2차"]
tree2 = DecisionTreeClassifier(max_depth=4, random_state=0).fit([ratio_features(v) for _, _, v in train2], [lab for lab, _, _ in train2])
print(export_text(tree2, feature_names=["가장 큰 센서", "왼쪽 비중", "앞쪽 비중"], decimals=3))
judge2 = lambda v: tree2.predict([ratio_features(v)])[0]
for day in DAYS:
    w, t, lg, _ = check(data[day], judge2)
    print(f"  {day}: {w}/{t} [{lg}]" + ("  ← 학습에 안 씀" if day == "3차" else "  (학습에 씀)"))
