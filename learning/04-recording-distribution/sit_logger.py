"""평소 앉은 로그 기록기 (12/7, sitting-log-plan.md 1~3절).

보드가 EMQX 클라우드로 0.2초마다 보내는 방석 값 4개를 PC에서 구독해 받는 즉시 CSV에 쓴다.
5~15분마다 무작위로 삐가 울리면 자세를 고치지 말고 지금 자세 버튼을 누른다 (정답 표시).
판정은 파일에만 쓰고 창에는 보여 주지 않는다 (보이면 자세를 고치게 됨). 트윈 화면도 닫아 둔다.

준비: 같은 폴더 emqx_account.py에 MQTT_USER · MQTT_PASSWORD를 직접 넣는다
      (트윈 연결 칸에 넣는 클라우드 계정과 같아도 됨. .gitignore로 GitHub에 안 올라감)
실행: python learning/04-recording-distribution/sit_logger.py
      python learning/04-recording-distribution/sit_logger.py --note "후드 · 오후 · 아크릴" --minutes 20   (20분 시험)
저장: sitting/YYYY-MM-DD_sN_frames.csv (값) · sitting/YYYY-MM-DD_sN_marks.csv (삐 · 정답 · 일어남 · 끊김)
      sitting/ 폴더는 앉은 시각(생활 패턴)이 담겨 GitHub에 올리지 않는다 (계획 6절)
종료: 창 닫기 (또는 --minutes가 지나면 저절로)
"""
import argparse
import json
import os
import random
import re
import runpy
import time
import tkinter as tk
import uuid
from datetime import datetime

import paho.mqtt.client as mqtt

try:
    import winsound
except ImportError:   # 윈도우가 아니면 창 종소리로
    winsound = None

HERE = os.path.dirname(os.path.abspath(__file__))
CLOUD_HOST = "d67192c0.ala.asia-southeast1.emqxsl.com"   # 보드 sensor_mqtt.py와 같은 EMQX Serverless
TRUTH = [("good", "바른 자세"), ("cross_left", "왼다리 꼬기"), ("cross_right", "오른다리 꼬기"), ("perch", "걸터앉기")]


def load_judge():
    # 트윈 posture-twin.html의 const JUDGE 줄을 그대로 읽는다 (check_ratio.py와 같은 방법) → 트윈과 같은 판정
    html = open(os.path.join(HERE, "..", "..", "posture-twin.html"), encoding="utf-8").read()
    m = re.search(r"const JUDGE = \{ top: ([\d.]+), lrLow: ([\d.]+), lrHigh: ([\d.]+), fb: ([\d.]+) \}", html)
    if not m:
        raise SystemExit("posture-twin.html에서 const JUDGE 줄을 못 찾음")
    top, lr_low, lr_high, fb = map(float, m.groups())
    return {"top": top, "lrLow": lr_low, "lrHigh": lr_high, "fb": fb}


def judge(seat, th):
    # 트윈 judgePosture()와 같은 순서: 자리 비움 → 다리 꼬기 왼 · 오른 → 걸터앉기 → 바른 자세
    thigh_l, thigh_r, hip_l, hip_r = seat
    if max(seat) < th["top"]:
        return "empty"
    thighs = thigh_l + thigh_r
    lr = thigh_l / thighs if thighs else 0.5   # 왼쪽 힘 비중
    if lr < th["lrLow"]:
        return "cross_left"
    if lr > th["lrHigh"]:
        return "cross_right"
    if thighs / (thighs + hip_l + hip_r) > th["fb"]:   # 앞쪽 힘 비중
        return "perch"
    return "good"


def parse_seat(raw):
    # 트윈 parseSeat()와 같은 검사: seat 숫자 4개, 0~4095로 자름
    if len(raw) > 512:
        return None
    try:
        d = json.loads(raw)
    except ValueError:
        return None
    seat = d.get("seat") if isinstance(d, dict) else None
    if not isinstance(seat, list) or len(seat) != 4 or not all(isinstance(v, (int, float)) for v in seat):
        return None
    t = d.get("t")
    return [max(0, min(4095, round(v))) for v in seat], (t if isinstance(t, (int, float)) else None)


def now_ms():
    return int(time.time() * 1000)


def open_session(out_dir):
    # 오늘 날짜에서 다음 세션 번호 (s1, s2, …)
    os.makedirs(out_dir, exist_ok=True)
    day = datetime.now().strftime("%Y-%m-%d")
    used = [int(m.group(1)) for f in os.listdir(out_dir) if (m := re.match(rf"{day}_s(\d+)_frames\.csv$", f))]
    base = os.path.join(out_dir, f"{day}_s{max(used, default=0) + 1}")
    frames = open(base + "_frames.csv", "w", encoding="utf-8", newline="", buffering=1)   # 한 줄마다 바로 디스크로
    marks = open(base + "_marks.csv", "w", encoding="utf-8", newline="", buffering=1)
    frames.write("pc_ms,esp_t,thighL,thighR,hipL,hipR,v3\n")
    marks.write("pc_ms,kind,label,note\n")
    return base, frames, marks


def main():
    p = argparse.ArgumentParser(description="평소 앉은 로그 기록기")
    p.add_argument("--id", default="seogh", help="보드 · 트윈과 같은 연결 ID")
    p.add_argument("--note", help="시작 메모 (옷 · 시간대 · 방석 상태). 안 주면 시작할 때 물어봄")
    p.add_argument("--ask-min", type=float, default=5, help="삐 간격 최소 (분)")
    p.add_argument("--ask-max", type=float, default=15, help="삐 간격 최대 (분)")
    p.add_argument("--answer-sec", type=float, default=60, help="삐 뒤 이 안에 안 누르면 noanswer")
    p.add_argument("--gap-sec", type=float, default=5, help="이만큼 수신이 없으면 끊김 삐")
    p.add_argument("--minutes", type=float, help="이만큼 지나면 저절로 끝냄 (20분 시험용)")
    p.add_argument("--broker", choices=["cloud", "public"], default="cloud", help="public = broker.emqx.io (계정 없이 시험할 때만)")
    p.add_argument("--silent", action="store_true", help="삐 소리 끄기 (시험용)")
    p.add_argument("--out", default=os.path.join(HERE, "sitting"), help="저장 폴더")
    args = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,12}", args.id):
        p.error("ID는 영문 · 숫자 · - · _ 로 1~12자")

    account = {}
    if args.broker == "cloud":
        path = os.path.join(HERE, "emqx_account.py")
        account = runpy.run_path(path) if os.path.exists(path) else {}
        if not account.get("MQTT_USER") or not account.get("MQTT_PASSWORD"):
            raise SystemExit(f"{path}에 MQTT_USER · MQTT_PASSWORD를 넣으세요 (트윈 클라우드 연결과 같은 계정)")
    th = load_judge()
    note = args.note if args.note is not None else input("시작 메모 (옷 · 시간대 · 방석 상태, 엔터 = 건너뛰기): ").strip()

    base, frames, marks = open_session(args.out)
    topic = f"khu/pcomp/{args.id}/sensor"
    state = {"frames": 0, "last_rx": time.time(), "connected": False}

    def mark(kind, label="", note_text=""):
        clean = lambda s: str(s).replace(",", " ").replace("\n", " ")   # CSV 칸이 밀리지 않게
        marks.write(f"{now_ms()},{kind},{clean(label)},{clean(note_text)}\n")

    mark("start", f"top={th['top']:g} lrLow={th['lrLow']:g} lrHigh={th['lrHigh']:g} fb={th['fb']:g}", note)

    # ── MQTT: paho가 따로 도는 스레드에서 받는 즉시 frames에 쓴다 ──
    def on_connect(client, userdata, flags, reason_code, properties):
        state["connected"] = not reason_code.is_failure
        if state["connected"]:
            client.subscribe(topic, qos=0)
        else:
            state["error"] = str(reason_code)

    def on_disconnect(client, userdata, flags, reason_code, properties):
        state["connected"] = False   # loop_start가 저절로 다시 연결한다

    def on_message(client, userdata, msg):
        parsed = parse_seat(msg.payload.decode("utf-8", "replace"))
        if not parsed:
            return
        seat, esp_t = parsed
        state["last_rx"] = time.time()
        frames.write(f"{now_ms()},{'' if esp_t is None else int(esp_t)},{','.join(map(str, seat))},{judge(seat, th)}\n")
        state["frames"] += 1

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sit-logger-" + uuid.uuid4().hex[:8])
    client.on_connect, client.on_disconnect, client.on_message = on_connect, on_disconnect, on_message
    client.reconnect_delay_set(1, 10)
    if args.broker == "cloud":
        client.username_pw_set(account["MQTT_USER"], account["MQTT_PASSWORD"])
        client.tls_set()   # 8883 TLS, 윈도우 인증서 저장소로 서버 확인
        client.connect_async(CLOUD_HOST, 8883, keepalive=30)
    else:
        client.connect_async("broker.emqx.io", 1883, keepalive=30)
    client.loop_start()

    # ── 창: 정답 버튼 4개 + 일어남. 판정은 보여 주지 않는다 ──
    root = tk.Tk()
    root.title("앉은 기록")
    root.attributes("-topmost", True)   # 항상 위
    root.resizable(False, False)
    status = tk.Label(root, text="연결 중…", width=34, anchor="w", padx=8, pady=6)
    status.pack(fill="x")
    normal_bg = status.cget("bg")
    row = tk.Frame(root, padx=6, pady=4)
    row.pack()
    ask = {"at": None, "next": time.time() + random.uniform(args.ask_min, args.ask_max) * 60}
    gap = {"since": None, "beeped": 0}
    notice = {"text": "", "until": 0}   # 버튼을 누른 뒤 2초 동안 "… 기록함"을 보여 준다
    started = time.time()

    def show_notice(text):
        notice["text"], notice["until"] = text, time.time() + 2

    def beep(freq, ms, times=1):
        if args.silent:
            return
        for _ in range(times):
            if winsound:
                winsound.Beep(freq, ms)
            else:
                root.bell()

    def schedule_next_ask():
        ask["at"] = None
        ask["next"] = time.time() + random.uniform(args.ask_min, args.ask_max) * 60

    def press(key, name):
        if ask["at"] is not None:   # 삐에 답함
            mark("truth", key, f"ask {time.time() - ask['at']:.0f}s")
            schedule_next_ask()
        else:                       # 스스로 알아채고 누름 → 따로 분석
            mark("truth", key, "self")
        show_notice(f"{name} 기록함")

    def stand_up():
        mark("up")
        show_notice("일어남 기록함")

    for key, name in TRUTH:
        tk.Button(row, text=name, width=11, command=lambda k=key, n=name: press(k, n)).pack(side="left", padx=2)
    tk.Button(root, text="일어남", command=stand_up).pack(fill="x", padx=8, pady=(0, 8))

    def finish():
        mark("end", "", f"frames={state['frames']}")
        client.loop_stop()
        client.disconnect()
        frames.close()
        marks.close()
        root.destroy()
        print(f"저장: {base}_frames.csv ({state['frames']}줄) · {base}_marks.csv")

    root.protocol("WM_DELETE_WINDOW", finish)

    def tick():   # 0.5초마다: 끊김 · 삐 · 상태 줄
        now = time.time()
        if args.minutes and now - started >= args.minutes * 60:
            finish()
            return
        quiet = now - state["last_rx"]
        if quiet > args.gap_sec and gap["since"] is None:          # 끊김 시작
            gap["since"], gap["beeped"] = state["last_rx"], now
            mark("gap", "start", f"connected={state['connected']}")
            beep(500, 600)
        elif gap["since"] is not None and quiet <= args.gap_sec:   # 다시 들어옴
            mark("gap", "end", f"{now - gap['since']:.1f}s")
            gap["since"] = None
        elif gap["since"] is not None and now - gap["beeped"] > 60:   # 끊긴 채 1분마다 다시 삐
            gap["beeped"] = now
            beep(500, 600)

        if ask["at"] is None and now >= ask["next"]:               # 삐: 지금 자세를 눌러 주세요
            ask["at"] = now
            mark("ask")
            root.deiconify()
            root.lift()
            beep(1200, 150, 2)
        elif ask["at"] is not None and now - ask["at"] > args.answer_sec:
            mark("noanswer")
            schedule_next_ask()

        if now < notice["until"]:
            status.config(text=notice["text"], bg=normal_bg)
        elif ask["at"] is not None:
            status.config(text=f"삐! 자세를 고치지 말고 지금 자세를 누르세요 ({args.answer_sec - (now - ask['at']):.0f}초)", bg="#fc5f2b")
        elif gap["since"] is not None:
            reason = "" if state["connected"] else (" · 브로커 연결 안 됨 " + state.get("error", "")).rstrip()
            status.config(text=f"수신 끊김 {quiet:.0f}초{reason} → 보드 리셋", bg="#fde68a")
        else:
            status.config(text=f"기록 중 · {state['frames']}줄 · {(now - started) / 60:.0f}분", bg=normal_bg)
        root.after(500, tick)

    print(f"기록 시작: {base}_*.csv · 토픽 {topic} · 판정 기준 {th}")
    root.after(500, tick)
    root.mainloop()


if __name__ == "__main__":
    main()
