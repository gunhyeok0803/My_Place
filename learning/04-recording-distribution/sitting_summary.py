# 앉은 기록 요약: sitting/*_marks.csv + _frames.csv → 공개용 CSV 세 개 (judgment-viz.html이 값 분포를 읽고, 세션 숫자는 PPT에 씀)
#   sitting-summary.csv  : 삐 · 정답마다 v3 · 5초 유지 판정 (시각 대신 세션 시작부터 지난 초). 12/10부터 삐는 안 씀 (아래 NOTES)
#   sitting-sessions.csv : 세션마다 길이 · 수신 · 가장 긴 간격 · 자세 시간 · 판정 바뀐 횟수 · 3분 넘은 부적절한 자세 · 삐 수
#   sitting-dist.csv     : 평소 값 분포 (정답 없음) — 판정 3단계마다 그 단계에 오는 0.2초 값을 칸으로 센 개수
# 원래 로그는 앉은 시각(생활 패턴)이 담겨 올리지 않고 이 요약만 올린다 (sitting-log-plan.md 6절).
# 실행: python sitting_summary.py .              (기록 중인 세션은 --skip 2026-12-10_s1 처럼 빼고)
import csv, glob, os, sys
out_dir = sys.argv[1]
skip = set(sys.argv[sys.argv.index("--skip") + 1:]) if "--skip" in sys.argv else set()
HOLD = 5000                        # 트윈 HOLD_MS: 같은 판정이 5초 이어져야 확정 (12/8 10초 → 12/12 5초, 짝 2차 피드백)
STEP = 200                         # 보드가 0.2초마다 보냄
BAD = ("cross_left", "cross_right", "perch")
KEYS = ("good", "cross_left", "cross_right", "perch", "empty")
SENSORS = ("thighL", "thighR", "hipL", "hipR")
BINS = {"top": (0, 64), "lr": (0, 0.02), "fb": (0, 0.02)}        # 칸 시작 · 폭: 가장 큰 센서 0~4095는 64씩, 비율 0~1은 2%씩
BINS_HI = {"top": 4096, "lr": 1, "fb": 1}
hist = {}                                                          # (세션, 단계, 칸) → 0.2초 값 개수
NOTES = {                          # 세션마다 알아야 할 것 (PROGRESS.md · judgment-trials.md "앉은 기록"과 같은 내용)
    "2026-12-07_s1": "20분 시험 (삐 2~4분). 4분 44초에 일어난 뒤 끝까지 자리 비움",
    "2026-12-08_s1": "알림 · LED 시험이 섞여 자세 시간은 평소 습관이 아님",
    "2026-12-10_s1": "방석을 뺐다가 표시한 자리에 다시 놓고 기록. 삐 3~8분으로 시작했다가 그만둠",
    "2026-12-10_s2": "삐 없이 기록",
}
# 삐를 그만둔 이유 (12/10 사용자): 삐 정답은 내가 그렇다고 생각한 자세라서, 애매한 평소 자세에서는 정답 자체가 틀릴 수 있다.
# 그러면 판정이 틀렸는지 정답이 틀렸는지 가릴 수 없다 → 판정 정확도는 자세를 정하고 앉은 1 · 2 · 3차로만 말하고,
# 평소 기록은 정답 없이 볼 수 있는 것(값 분포 · 자세 시간 · 판정 흔들림 · 3분 넘은 구간)만 본다.


def hold(t, v):                    # 트윈 holdPosture()와 같은 확정 규칙
    shown = ck = cs = None; held = []
    for ti, k in zip(t, v):
        if shown is None: shown = k
        elif k == shown: ck = cs = None
        else:
            if k != ck: ck, cs = k, ti
            if ti - cs >= HOLD: shown, ck, cs = k, None, None
        held.append(shown)
    return held


rows, sessions = [], []
for mpath in sorted(glob.glob(os.path.join(out_dir, "sitting", "*_marks.csv"))):
    sess = os.path.basename(mpath).replace("_marks.csv", "")
    if sess in skip: continue
    fr = list(csv.DictReader(open(mpath.replace("_marks", "_frames"), encoding="utf-8")))
    mk = list(csv.DictReader(open(mpath, encoding="utf-8")))
    if not fr: continue
    t0 = int(next(m["pc_ms"] for m in mk if m["kind"] == "start"))
    t = [int(r["pc_ms"]) for r in fr]; v = [r["v3"] for r in fr]
    held = hold(t, v)
    for m in mk:
        if m["kind"] not in ("ask", "truth", "noanswer", "up"): continue
        ms = int(m["pc_ms"])
        i = min(range(len(t)), key=lambda j: abs(t[j] - ms))
        rows.append({"session": sess, "t_s": round((ms - t0) / 1000), "kind": m["kind"],
                     "truth": m["label"] if m["kind"] == "truth" else "",
                     "how": ("self" if m["note"] == "self" else "ask") if m["kind"] == "truth" else "",
                     "v3": v[i], "v3_hold": held[i]})
    # 평소 값 분포 (정답 없음): 판정 3단계마다 그 단계에 오는 값만 (judgment-viz.html 그림과 같은 규칙), 칸마다 0.2초 값 개수
    for r, k in zip(fr, v):
        tl, tr, hl, hr = (int(r[s]) for s in SENSORS)
        th = tl + tr
        feats = [("top", max(tl, tr, hl, hr), True),
                 ("lr", tl / th if th else 0.5, k != "empty"),
                 ("fb", th / (th + hl + hr) if th + hl + hr else 0, k in ("good", "perch"))]
        for name, x, reach in feats:
            if not reach: continue
            lo, width = BINS[name]
            b = min(int((x - lo) / width), round((BINS_HI[name] - lo) / width) - 1)
            hist[(sess, name, b)] = hist.get((sess, name, b), 0) + 1
    # 부적절한 자세가 이어진 구간 (5초 유지 기준, 다리 꼬기 ↔ 걸터앉기는 이어서 셈 = 트윈 알림과 같음)
    runs, start = [], None
    for ti, k in zip(t, held):
        if k in BAD and start is None: start = ti
        elif k not in BAD and start is not None: runs.append(ti - start); start = None
    if start is not None: runs.append(t[-1] - start)
    changes = lambda xs: sum(a != b for a, b in zip(xs, xs[1:]))
    kinds = [m["kind"] for m in mk]
    sessions.append({
        "session": sess,
        "start_s": round((t[0] - t0) / 1000),                    # 기록기를 켠 뒤 첫 값이 온 때
        "length_s": round((t[-1] - t[0]) / 1000),                # 값이 온 시간
        "frames": len(t),
        "expected": round((t[-1] - t[0]) / STEP) + 1,            # 0.2초마다 하나씩 왔다면
        "max_gap_s": round(max((b - a for a, b in zip(t, t[1:])), default=0) / 1000, 2),
        **{k: round(held.count(k) / len(held) * 100, 1) for k in KEYS},   # 자세 시간 % (5초 유지)
        "changes_v3": changes(v), "changes_hold": changes(held),
        "bad_runs": len(runs), "bad_over_3m": sum(r >= 180000 for r in runs),
        "asks": kinds.count("ask"), "noanswer": kinds.count("noanswer"), "ups": kinds.count("up"),
        "ended": "end" in kinds,                                 # 기록기를 창 닫기로 끝냈는지
        "note": NOTES.get(sess, ""),
    })

dist = [{"session": s, "step": n, "lo": round(BINS[n][0] + b * BINS[n][1], 4), "hi": round(BINS[n][0] + (b + 1) * BINS[n][1], 4), "count": c}
        for (s, n, b), c in sorted(hist.items())]
for name, data in (("sitting-summary.csv", rows), ("sitting-sessions.csv", sessions), ("sitting-dist.csv", dist)):
    with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
for s in sessions: print(s)
