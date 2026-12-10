# 자세 습관 알림 의자 — 실감피지컬컴퓨팅 2026-2 텀프로젝트

![의자 트윈: 왼다리 꼬기가 10초 이어져 경고가 뜬 화면 (시뮬레이션)](evidence/2026-12-10_twin-simulation.jpg)

| | 링크 |
|---|---|
| 디지털 트윈 | https://gunhyeok0803.github.io/My_Place/posture-twin.html |
| 보드 없이 보기 (시뮬레이션) | https://gunhyeok0803.github.io/My_Place/posture-twin.html?sim |
| 시연 영상 | (12/12 촬영 후 링크) |
| ESP32 발행기 소스 | [`esp32/main.py`](esp32/main.py) |

## 1. 무엇을 만들었나

책상 의자 방석 네 곳(왼 · 오른 허벅지, 왼 · 오른 엉덩이)에 압력센서 FSR406을 붙이고, ESP32-S3가 0.2초마다 그 값을 MQTT로 보낸다.
웹 트윈은 의자를 치우고 다시 스캔한 내 방(Gaussian Splat) 위에 의자 모델을 놓고, 방석 네 곳의 압력을 색으로 칠한다.
센서 값의 좌우 · 앞뒤 비율로 바른 자세 / 왼다리 꼬기 / 오른다리 꼬기 / 걸터앉기 / 자리 비움을 가리고, 같은 판정이 10초 이어지면 자세를 바꾼다.
확정된 자세는 의자 위 사람 모형과 ESP32의 LED 색으로도 보인다.

## 2. 실생활 유용 기능 — 부적절한 자세 알림

**공부하다 다리를 꼬거나 걸터앉은 채 오래 있으면 알려 주니, 자세를 계속 신경 쓰지 않아도 오래 앉아 있을 때 바로잡을 수 있다.**

- 다리 꼬기(왼 · 오른) · 걸터앉기가 이어진 시간이 **3분**을 넘으면 트윈 화면 경고 + 브라우저 알림 + ESP32 LED 빨강.
- 계속 그 자세면 3분마다 다시 알리고, 바른 자세로 돌아오면 "바른 자세로 돌아왔어요" 알림을 한 번 보낸다.
- 다리 꼬기에서 걸터앉기로 바뀌어도 시간은 이어서 센다. 바른 자세나 자리 비움이 10초 이어져야 0초부터 다시 센다.
- 발표 · 시험용으로 알림 시간을 **10초**로 바꾸는 버튼이 있다.

## 3. 사용법

### 보드 없이 (시뮬레이션)

1. [posture-twin.html?sim](https://gunhyeok0803.github.io/My_Place/posture-twin.html?sim)을 연다. 트윈 첫 화면의 **시뮬레이션** 버튼을 눌러도 된다.
2. 첫 화면의 자세 버튼(바른 자세 · 왼다리 꼬기 · …)을 누른다. 값은 1차 측정 때 자세별 평균이고, 브로커 없이 페이지 안에서 0.2초마다 들어간다.
3. 아래 **부적절한 자세 알림**에서 "시연 10초"를 고르면, 다리 꼬기를 누르고 10초 뒤 자세가 바뀌면서 경고가 뜬다.

### 실물로

**부착** — 방석 아랫면에 센서 네 개를 테이프로 붙이고, 방석과 의자 좌판 사이에 투명 아크릴판 한 장을 받쳤다. 받침 없이 붙였을 때는 메시 좌판 위에서 센서가 휘어, 안 눌러도 값이 나왔다.

<img src="learning/00-setup/2026-12-04_hw-4-sandwich.jpg" alt="방석 아랫면에 FSR406 네 개를 테이프로 붙이고 아크릴판을 댄 모습" width="360">

| 센서 | 위치 | ESP32-S3 핀 |
|---|---|---|
| ① | 왼 허벅지 (앞) | GPIO 1 |
| ② | 오른 허벅지 (앞) | GPIO 7 |
| ③ | 왼 엉덩이 (뒤) | GPIO 3 |
| ④ | 오른 엉덩이 (뒤) | GPIO 5 |

센서마다 `3.3V — FSR406 — GPIO — 1kΩ — GND` (분압, 브레드보드). LED는 보드에 달린 RGB LED(GPIO 48).

**실행 순서**

1. ESP32-S3에 MicroPython을 올린다.
2. `esp32/secrets.py`를 직접 만든다: `WIFI_SSID`, `WIFI_PASSWORD`(2.4 GHz, 휴대폰 핫스팟), `MQTT_USER`, `MQTT_PASSWORD`(EMQX). 이 파일은 git에서 빠져 있다.
3. 보드에 올린다 (`COM4`는 내 PC 기준 포트):
   ```powershell
   mpremote connect COM4 mip install umqtt.simple
   mpremote connect COM4 fs cp esp32/secrets.py :secrets.py
   mpremote connect COM4 fs cp esp32/main.py :main.py
   mpremote connect COM4 reset
   ```
   전원을 넣으면 LED가 파랑(연결 중)이었다가, 연결되면 트윈이 정한 자세 색으로 바뀐다.
4. [트윈](https://gunhyeok0803.github.io/My_Place/posture-twin.html) 맨 아래 **연결**에서 브로커를 "클라우드"로 두고, 사용자 이름 · 비밀번호(채점용 계정은 제출란에 적음)와 ID `seogh`를 넣고 연결한다.
5. 의자에서 일어나 **센서 점검 시작**을 누르고 방석 네 곳을 손으로 눌러, 네 개 모두 ✓인지 확인한다.
6. 앉는다. 원판 색은 1초 안에 바뀌고, 자세 이름 · 사람 모형 · LED는 같은 판정이 10초 이어지면 바뀐다.

보드 코드 시험 (PC): `python -I esp32/tests/test_main.py`

## 4. 구조

### 파일

| 파일 | 역할 |
|---|---|
| `posture-twin.html` | 디지털 트윈. MQTT 수신 · 색상 지도 · 무게 중심 · 자세 판정 · 10초 확정 · 알림 · 센서 점검 · 시뮬레이션 |
| `mqtt-broker.js` | 공개 / 클라우드(EMQX Serverless) 브로커 선택. 계정은 코드에 없고 화면에서 입력 |
| `esp32/main.py` | ESP32-S3 발행기. 센서 4개 → `/sensor`, `/posture` · `/alert`를 받아 LED, 끊기면 2초마다 다시 연결 |
| `esp32/tests/test_main.py` | `main.py`를 PC에서 가짜 보드로 시험 (재연결 · LED 색 · 토픽) |
| `assets/` | 방 스캔 · 의자 · 사람 모형, 트윈 시점 버튼 그림 |
| `scripts/` | 에셋을 만든 도구 (Blender 의자 생성, 스플랫 정리) |
| `source/posture-chair.blend` | 의자 모델 원본 |
| `learning/` | 칸 ①~⑧ 학습 노트 · 측정 기록 · 판정 기준 분포 페이지 (`04-recording-distribution/judgment-viz.html`) |
| `evidence/` | 주차별 증빙 화면 |
| `CLAUDE.md` | AI 학습 튜터 · 작업 지침 (AI 사용 방식의 근거) |
| `index.html` | GitHub Pages 첫 화면 (과제 목록) |

### 3D 에셋 출처

| 파일 | 출처 |
|---|---|
| `assets/roomV2.spz` | 내 방 (직접 스캔). 실제 의자를 치우고 다시 찍어, 그 자리에 의자 모델을 놓았다. 바닥 y = −1.55 |
| `assets/posture-chair.glb` | 내 책상 의자를 Blender로 만든 모델 (`scripts/build-chair.py` · `source/posture-chair.blend`). 센서를 가리는 등받이만 반투명 |
| `assets/posture-person-real.glb` | 사람 모형 4자세. 생성형 AI(Claude Code)가 레퍼런스 인물을 보고 Blender로 만들었다 |
| `assets/twin-view-*.jpg` | 트윈 화면 캡처 (시점 버튼) |

### MQTT 토픽 (EMQX Cloud, `{id}` = `seogh`)

| 토픽 | 방향 | 내용 |
|---|---|---|
| `khu/pcomp/{id}/sensor` | 보드 → 트윈 | 0.2초마다 `{"seat":[①,②,③,④], "t": 밀리초}`, 값 0~4095 |
| `khu/pcomp/{id}/posture` | 트윈 → 보드 | 확정 자세 `{"posture":"good"}` (retain) → LED 색 |
| `khu/pcomp/{id}/alert` | 트윈 → 보드 | `{"alert": true}` (retain) → 알림 중 LED 빨강 |

retain이라 보드가 다시 켜지거나 다시 연결되면 마지막 자세 · 알림을 바로 받는다.

### 상태 판정 기준

FSR은 누르는 힘에 비례하지 않아서 값 그 자체 대신 **비율**로 판정한다. 위에서부터 처음 맞는 것이 판정이다.

| 순서 | 판정 | 조건 | LED |
|---|---|---|---|
| 1 | 자리 비움 | 네 센서 중 가장 큰 값 < 2304 | 끔 |
| 2 | 왼다리 꼬기 | 왼쪽 힘 비중 ①/(①+②) < 36% | 주황 |
| 3 | 오른다리 꼬기 | 왼쪽 힘 비중 > 61% | 주황 |
| 4 | 걸터앉기 | 앞쪽 힘 비중 (①+②)/전체 > 66% | 보라 |
| 5 | 바른 자세 | 그 밖 | 초록 |

- 기준값은 자세별로 반복 측정한 값의 분포에서 정했다 (1차 측정으로 정하고 처음 보는 2 · 3차 측정으로 시험, `learning/04-recording-distribution/`).
- 0.2초마다 나오는 판정이 같은 값으로 **10초** 이어져야 화면 자세 · LED가 바뀐다 (깜빡임 방지).
- 알림 중에는 LED 빨강, 보드가 연결 중이면 파랑이 자세 색보다 먼저다.

### 사용한 라이브러리 (버전 고정)

three.js 0.180.0 · Spark 2.1.0 (Gaussian Splat) · mqtt.js 5.15.2 · MicroPython 1.29 + umqtt.simple

## 5. 알려진 한계

- **기준값은 내 몸 · 이 의자 · 이 방석으로 잰 값이다.** 다른 사람이나 의자에서는 `learning/04-recording-distribution/`의 측정 도구로 다시 재야 한다.
- **센서가 빠진 것과 안 눌린 것은 둘 다 0으로 읽혀** 앉은 값만으로는 가릴 수 없다. 실제로 다리를 꼬면 한쪽 허벅지가 오래 0이 된다. 그래서 자동 판정 대신 사람이 눌러 보는 "센서 점검" 버튼을 두었다.
- 판정과 알림은 트윈 페이지에서 계산한다. 트윈 탭을 닫으면 보드는 값만 보내고, LED의 자세 색과 알림이 멈춘다.
- 다리 꼬기 · 걸터앉기만 가리고, 등을 기대거나 옆으로 쏠린 자세는 따로 판정하지 않는다.
- 사람 모형은 판정된 자세를 보여 줄 뿐 실제 몸을 재현하지 않는다. 방 스캔은 찍은 눈높이 근처 시점에서만 깨끗하다.
- 보드는 2.4 GHz Wi-Fi(휴대폰 핫스팟)에 붙는다. 끊기면 2초마다 다시 연결하고, 그동안 LED는 파랑이다.

**짝 보완:** (짝 2차 피드백을 받은 뒤 반영한 것 · 반영하지 않은 것과 이유를 적음)

## 6. 생성형 AI 사용 내역

- **Claude Code (Claude Opus)**: 처음인 회로 · ADC · 비율 판정 · 알림 · 재연결을 칸 ①~⑧로 나눠 학습 튜터로 썼다 (질문 · 힌트 · 거꾸로 설명, 지침은 `CLAUDE.md`). 보드 MicroPython과 트윈 JS 코드를 작성하게 하고 나는 줄마다 리뷰했으며, 저항(1kΩ) · 판정 기준값 · 10초 확정 · 알림 3분은 내가 측정 · 실험해서 정했다. 측정 기록 정리, 분포 시각화 페이지, 사람 모형(Blender)도 Claude Code로 만들었다.
- **ChatGPT**: 코드 리뷰.
- 칸별 학습 노트와 세션 기록은 `learning/`에 있다.

---

### 이전 주차 과제

| 주차 | 페이지 | 내용 |
|---|---|---|
| 2주차 | [room-template.html](https://gunhyeok0803.github.io/My_Place/room-template.html) | 실측 치수로 세운 박스 방 |
| 3주차 | [splat-twin.html](https://gunhyeok0803.github.io/My_Place/splat-twin.html) | Scaniverse로 찍은 방(`assets/room.spz`, SuperSplat으로 정리) + 안마의자 메시 |
| 6주차 | [mqtt-pose-twin.html](https://gunhyeok0803.github.io/My_Place/mqtt-pose-twin.html) · [mqtt-pose-send.html](https://gunhyeok0803.github.io/My_Place/mqtt-pose-send.html) | MQTT로 안마의자 각도 보내기 · 받기 |

안마의자 모델(`assets/massage_chair_model.glb`)은 Blender에서 AI로 생성한 뒤 실제 모습에 맞게 고쳤다.
