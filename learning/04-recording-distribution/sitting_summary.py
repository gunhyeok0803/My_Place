# 앉은 기록 요약: sitting/*_marks.csv + _frames.csv → sitting-summary.csv (삐 · 정답마다 v3 · 10초 유지 판정, 시각 대신 세션 시작부터 지난 초)
# 원래 로그는 앉은 시각(생활 패턴)이 담겨 올리지 않고 이 요약만 올린다 (sitting-log-plan.md 6절). 실행: python sitting_summary.py .
import csv, glob, os, sys
out_dir = sys.argv[1]
rows = []
HOLD = 10000
for mpath in sorted(glob.glob(os.path.join(out_dir, "sitting", "*_marks.csv"))):
    sess = os.path.basename(mpath).replace("_marks.csv", "")
    fr = list(csv.DictReader(open(mpath.replace("_marks", "_frames"), encoding="utf-8")))
    mk = list(csv.DictReader(open(mpath, encoding="utf-8")))
    t0 = int(next(m["pc_ms"] for m in mk if m["kind"] == "start"))
    t = [int(r["pc_ms"]) for r in fr]; v = [r["v3"] for r in fr]
    shown = ck = cs = None; held = []
    for ti, k in zip(t, v):
        if shown is None: shown = k
        elif k == shown: ck = cs = None
        else:
            if k != ck: ck, cs = k, ti
            if ti - cs >= HOLD: shown, ck, cs = k, None, None
        held.append(shown)
    for m in mk:
        if m["kind"] not in ("ask", "truth", "noanswer", "up"): continue
        ms = int(m["pc_ms"])
        i = min(range(len(t)), key=lambda j: abs(t[j] - ms)) if t else None
        rows.append({"session": sess, "t_s": round((ms - t0) / 1000), "kind": m["kind"],
                     "truth": m["label"] if m["kind"] == "truth" else "",
                     "how": ("self" if m["note"] == "self" else "ask") if m["kind"] == "truth" else "",
                     "v3": v[i] if i is not None else "", "v3_10s": held[i] if i is not None else ""})
with open(os.path.join(out_dir, "sitting-summary.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
