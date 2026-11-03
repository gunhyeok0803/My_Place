# 2단계 · 가짜 값으로 공개 MQTT 전송

센서 배선 없이 ESP32-S3의 Wi-Fi와 MQTT 전송만 확인한다.
`fake_mqtt.py` → `broker.emqx.io:1883` → 웹의 WSS 구독 → 센서 숫자 표시.
공개 브로커는 누구나 읽고 쓸 수 있으므로 개인정보·비밀번호를 메시지로 보내지 않는다.

## 1. 실행 준비 (사용자가 로컬에서)

- 다른 시리얼 도구의 보드 연결을 닫는다. 아래 `COM4`는 이전 기록 기준이며 실제 포트를 확인한다.
- `mpremote connect COM4 fs ls`로 **파일 이름만** 확인한다.
- 기존 파일을 바꾸기 전에는 먼저 백업한다. `main.py`가 있으면 로컬 `esp32/backup/` 폴더를 만들고 다음으로 저장한다. `boot.py` 등 다른 파일도 덮어쓸 일이 있으면 같은 방식으로 먼저 백업한다.

```powershell
mpremote connect COM4 fs cp :main.py esp32/backup/main.py
```

이번 실행은 `main.py`/`boot.py`를 수정하지 않고 RAM에서 실행한다.
`secrets.py`가 이미 보드에 있다면 **덮어쓰지 말고 사용자가 직접 확인**한다. 에이전트에 내용을 보여 주거나 채팅에 붙이지 않는다.

PC의 `esp32/secrets.py`에 사용자가 직접 두 변수를 정의한다.

- `WIFI_SSID`: 2.4GHz Wi-Fi 이름을 담은 문자열
- `WIFI_PASSWORD`: 해당 Wi-Fi 비밀번호를 담은 문자열

이 파일은 git 제외 대상이다. 보드의 기존 `secrets.py`를 교체해야 한다면 사용자가 직접 안전한 로컬 위치에 백업한 후 진행한다.
처음 만드는 경우 아래로 복사한다.

```powershell
mpremote connect COM4 fs cp esp32/secrets.py :secrets.py
mpremote connect COM4 mip install umqtt.simple
```

`mpremote mip install`은 **PC 인터넷**으로 패키지를 받아 USB로 보드에 복사한다. 보드 Wi-Fi를 미리 연결할 필요는 없다.
기존 `/lib/umqtt/simple.py`가 있다면 설치 전에 사용자가 백업한다.

## 2. 웹부터 연결

기존 GitHub Pages 또는 로컬 HTTP 서버로 `posture-twin.html`을 연다.
로컬 서버는 저장소 루트에서 `python -m http.server 8000 --bind 127.0.0.1`,
주소는 `http://localhost:8000/posture-twin.html?id=seogh`이다.

1. 브로커를 **공개 (broker.emqx.io)** 로 선택한다. 기존 기본값은 클라우드일 수 있다.
2. 연결 ID를 `seogh`로 맞추고 **연결**을 누른다.
3. `연결됨 ✔ (공개) · khu/pcomp/seogh/sensor`를 확인한다.
4. `posture-send.html` 등 같은 토픽으로 보내는 다른 송신기는 끊는다.

공개 토픽 충돌이 의심되면 `fake_mqtt.py`의 `DEVICE_ID`와 웹 ID를 함께 바꾼다.

## 3. 보드 실행

```powershell
mpremote connect COM4 run esp32/fake_mqtt.py
```

- 200ms마다 QoS 0, retain 끔으로 전송한다. 네트워크 지연에 따라 실제 간격은 늘어날 수 있다.
- `[1000, 2000, 3000, 4000]`과 `[1500, 2500, 3500, 450]`이 25회(약 5초)마다 바뀐다.
- `sent 5 ...`, `sent 10 ...`처럼 약 1초마다 로그가 나온다. QoS 0의 `sent`는 브로커/화면 수신 보장이 아니라 발행 호출 횟수다.
- `Ctrl+C`로 중지를 시도하고 로그가 멈추는지 확인한다. 계속 전송되면 보드 리셋 버튼으로 멈춘다. 이 코드는 재부팅하면 자동 실행되지 않는다.
- 자동 재연결은 아직 구현하지 않았다. 실패하면 네트워크를 확인한 뒤 다시 실행한다. 최초 MQTT 연결이 오래 멈추면 `Ctrl+C`로 중지한다 (연결 이후 소켓 시간 제한은 8초).

NTP 성공 시 `t`는 Unix 밀리초로 보낸다. **보드의 `time.time()` 정밀도와 PC 시계 차이 때문에 웹의 지연 숫자만으로 1초 기준을 판정하지 않는다.**
NTP 실패 시 잘못된 부팅 시간을 보내지 않고 `t`를 생략한다. 기존 웹은 이를 허용하며 값 표시만 한다.

## 4. 사용자가 확인할 통과 기준

- [ ] 네 숫자가 순서대로 왼 허벅지 / 오른 허벅지 / 왼 엉덩이 / 오른 엉덩이에 대응한다.
- [ ] 두 값 묶음이 약 5초마다 바뀌고 로그가 계속 늘어난다.
- [ ] 발행 직전의 `switching to [...]` 로그와 웹 숫자 변화를 함께 촬영해, **웹이 로그보다 1초 이상 뒤늦지 않는지** 확인한다. 정밀한 송신→수신 지연 측정은 별도 시계 검증이 필요하다.
- [ ] 센서값 제어판으로도 공개 브로커 수신을 확인한다면 ESP32를 먼저 멈춘다. 같은 PC에서 트윈과 제어판을 나란히 띄우고, 제어판의 **0.2초마다 계속 보내기**를 켠 뒤 값을 바꿔 본다. 같은 PC의 `Date.now()`이므로 이때 지연 표시는 보드보다 직접 비교하기 쉽다 (탭을 전면에 둔다).

확인 결과는 사용자 보고를 받은 뒤 `PROGRESS.md`에 기록한다. 아직 실제 장비·화면 통과로 표시하지 않는다.

**확인 질문:** `DEVICE_ID`만 바꾸고 웹 ID를 그대로 두면 숫자가 안 바뀌는 이유는 무엇일까?
