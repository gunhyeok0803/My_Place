# 자세 습관 알림 의자

실감피지컬컴퓨팅 2026-2 텀프로젝트

![의자 트윈 (시뮬레이션): 왼다리 꼬기가 이어져 경고가 뜬 화면](evidence/2026-12-10_twin-simulation.jpg)

- 트윈: https://gunhyeok0803.github.io/My_Place/posture-twin.html
- 보드 없이 보기: https://gunhyeok0803.github.io/My_Place/posture-twin.html?sim
- 시연 영상: (12/12 촬영 후 링크)
- ESP32 소스: [`esp32/main.py`](esp32/main.py)

## 1. 무엇을 만들었나

의자 방석 네 곳(왼 · 오른 허벅지, 왼 · 오른 엉덩이)에 압력센서 FSR406을 붙여, ESP32-S3가 0.2초마다 값을 MQTT로 보낸다.
웹 트윈은 스캔한 내 방 위에 의자 모델을 놓고 방석 압력을 색으로 보여 주며, 바른 자세 · 왼다리 꼬기 · 오른다리 꼬기 · 걸터앉기 · 자리 비움을 판정한다.
판정한 자세는 의자 위 사람 모형과 ESP32의 LED 색으로도 보인다.

## 2. 실생활 유용 기능

**다리를 꼬거나 걸터앉은 채 오래 있으면 알려 줘서, 자세를 계속 신경 쓰지 않아도 바로잡을 수 있다.**

나쁜 자세가 3분 이어지면 화면 경고 · 브라우저 알림 · LED 빨강으로 알리고, 바른 자세로 돌아오면 한 번 더 알린다. 시연용으로 알림 시간을 10초로 바꿀 수 있다.

## 3. 사용법

**보드 없이:** `posture-twin.html?sim`을 열고 첫 화면의 자세 버튼을 누른다 (실제 측정 평균값이 들어감).

**실물로:**

<img src="learning/00-setup/2026-12-04_hw-4-sandwich.jpg" alt="방석 아랫면에 FSR406 네 개를 붙이고 아크릴판을 댄 모습" width="320">

방석 아랫면에 센서 네 개를 붙이고 아크릴판을 받쳤다. 센서마다 `3.3V — FSR406 — GPIO — 1kΩ — GND`, 핀은 ① 왼 허벅지 GPIO 1 · ② 오른 허벅지 7 · ③ 왼 엉덩이 3 · ④ 오른 엉덩이 5.

1. `esp32/secrets.py`에 Wi-Fi · EMQX 계정을 적는다 (git 제외).
2. 보드에 올린다:
   ```powershell
   mpremote connect COM4 mip install umqtt.simple
   mpremote connect COM4 fs cp esp32/secrets.py :secrets.py
   mpremote connect COM4 fs cp esp32/main.py :main.py
   mpremote connect COM4 reset
   ```
3. 트윈 맨 아래 **연결**에서 클라우드 계정(제출란에 적음)과 ID `seogh`로 연결한다.
4. **센서 점검**으로 네 곳을 눌러 확인한 뒤 앉는다.

## 4. 구조

| 파일 | 역할 |
|---|---|
| `posture-twin.html` | 트윈: 압력 색 · 판정 · 알림 · 센서 점검 · 시뮬레이션 |
| `mqtt-broker.js` | 브로커 선택 (계정은 화면에서 입력) |
| `esp32/main.py` | 센서 → MQTT, 자세 · 알림 → LED, 끊기면 다시 연결 |
| `learning/` | 학습 노트 · 측정 기록 |

**3D 에셋:** `assets/roomV2.spz` 내 방 직접 스캔 · `assets/posture-chair.glb` Blender로 만든 내 의자 · `assets/posture-person-real.glb` 생성형 AI(Claude Code)가 Blender로 만든 사람 모형

**MQTT** (`khu/pcomp/seogh/…`): `sensor` 보드 → 트윈 `{"seat":[①,②,③,④]}` · `posture` 트윈 → 보드 (LED 색) · `alert` 트윈 → 보드 (LED 빨강)

**판정** (위에서부터, FSR은 힘에 비례하지 않아 비율로):

| 판정 | 조건 |
|---|---|
| 자리 비움 | 가장 큰 센서 < 2304 |
| 왼다리 꼬기 | 허벅지 중 왼쪽 비중 < 36% |
| 오른다리 꼬기 | 허벅지 중 왼쪽 비중 > 61% |
| 걸터앉기 | 전체 중 허벅지 비중 > 66% |
| 바른 자세 | 그 밖 |

같은 판정이 10초 이어져야 자세가 바뀐다. 기준값은 자세별 반복 측정으로 정했다.

## 5. 알려진 한계

- 기준값은 내 몸 · 이 의자로 잰 값이라, 다른 사람은 다시 재야 한다.
- 센서가 빠진 것과 안 눌린 것은 둘 다 0이라 자동으로 못 가린다 → 센서 점검 버튼으로 확인.
- 판정 · 알림은 트윈 탭에서 계산해서, 탭을 닫으면 멈춘다.

**짝 보완:** (짝 2차 피드백 뒤 추가)

## 6. 생성형 AI 사용 내역

- **Claude Code**: 칸 ①~⑧ 학습 튜터(지침 `CLAUDE.md`), 보드 · 트윈 코드 작성, 측정 기록 정리, 사람 모형. 코드는 내가 리뷰했고, 저항 · 판정 기준값 · 알림 시간은 측정과 실험으로 내가 정했다.
- **ChatGPT**: 코드 리뷰.

---

이전 주차: [박스 방](https://gunhyeok0803.github.io/My_Place/room-template.html) · [방 스캔 + 안마의자](https://gunhyeok0803.github.io/My_Place/splat-twin.html) · [MQTT 안마의자](https://gunhyeok0803.github.io/My_Place/mqtt-pose-twin.html) (방은 Scaniverse로 스캔, 안마의자 모델은 Blender AI로 생성 후 수정)
