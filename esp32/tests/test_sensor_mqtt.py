"""PC에서 실행하는 테스트. 보드 · secrets.py · 네트워크에 접근하지 않는다."""
import importlib.util
from pathlib import Path
import re
import sys
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "sensor_mqtt.py"


class FakeTlsContext:
    def __init__(self, protocol):
        self.protocol = protocol
        self.verify_mode = "default"


class FakeMqttException(Exception):
    pass


class FakeSock:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakeMqttClient:
    fail_connect = None   # 시험마다 connect에서 낼 예외 (None이면 성공)

    def __init__(self, client_id, server, **kwargs):
        self.client_id, self.server, self.kwargs, self.callback = client_id, server, kwargs, None
        self.sock, self.subscribed, self.timeout = None, [], None
        FakeMqttClient.last = self

    def set_callback(self, callback):
        self.callback = callback

    def connect(self, timeout=None):
        self.sock, self.timeout = FakeSock(), timeout
        if FakeMqttClient.fail_connect:
            raise FakeMqttClient.fail_connect

    def subscribe(self, topic):
        self.subscribed.append(topic)


class FakeClock:
    """time.ticks_ms · sleep_ms 대신: 잠든 만큼 시계가 간다."""
    def __init__(self):
        self.now = 0

    def ticks_ms(self):
        return self.now

    def ticks_diff(self, a, b):
        return a - b

    def sleep_ms(self, ms):
        self.now += ms


class FakeWlan:
    def __init__(self, joins_after_ms=None, clock=None):
        self.joins_after_ms, self.clock, self.calls = joins_after_ms, clock, []
        self.started = None

    def isconnected(self):
        return self.started is not None and self.joins_after_ms is not None and self.clock.now - self.started >= self.joins_after_ms

    def disconnect(self):
        self.calls.append("disconnect")

    def connect(self, ssid, password):
        self.calls.append("connect")
        self.started = self.clock.now


def load_module():
    stubs = {name: types.ModuleType(name) for name in
             ("network", "ntptime", "ubinascii", "machine", "neopixel", "umqtt", "umqtt.simple", "secrets", "ssl")}
    stubs["machine"].ADC = stubs["machine"].Pin = object
    stubs["neopixel"].NeoPixel = object
    stubs["umqtt.simple"].MQTTClient = FakeMqttClient
    stubs["umqtt.simple"].MQTTException = FakeMqttException
    stubs["ubinascii"].hexlify = lambda data: data.hex().encode()
    stubs["secrets"].WIFI_SSID = stubs["secrets"].WIFI_PASSWORD = ""
    stubs["secrets"].MQTT_USER, stubs["secrets"].MQTT_PASSWORD = "board", "pw"
    stubs["ssl"].SSLContext = FakeTlsContext
    stubs["ssl"].PROTOCOL_TLS_CLIENT = "tls-client"
    stubs["ssl"].CERT_NONE = "cert-none"
    with patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("sensor_mqtt", SOURCE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class SensorMqttTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def test_topics_and_pins(self):
        self.assertEqual(self.m.SENSOR_TOPIC, b"khu/pcomp/seogh/sensor")
        self.assertEqual(self.m.POSTURE_TOPIC, b"khu/pcomp/seogh/posture")
        self.assertEqual(self.m.PINS, [1, 7, 3, 5])   # 11/30 트윈에서 1 · 2번(앞 좌우)이 반대여서 바꿈

    def test_publish_rate_stays_under_serverless_limit(self):
        self.assertGreaterEqual(self.m.PUBLISH_MS, 100)    # 클라이언트당 초당 10개 상한

    def test_client_uses_cloud_tls_and_keeps_callback(self):
        callback = lambda topic, msg: None
        client = self.m.make_client(callback)
        self.assertTrue(client.server.endswith(".emqxsl.com"))
        self.assertEqual((client.kwargs["port"], client.kwargs["user"], client.kwargs["password"]), (8883, "board", "pw"))
        self.assertEqual(client.kwargs["ssl"].verify_mode, "cert-none")
        self.assertIs(client.callback, callback)

    def test_posture_colors(self):
        self.assertEqual(self.m.posture_to_rgb("cross_left", brightness=1), (255, 64, 0))
        self.assertEqual(self.m.posture_to_rgb("cross_right", brightness=1), (255, 64, 0))
        self.assertEqual(self.m.posture_to_rgb("good"), (0, 26, 0))      # 기본 밝기 0.1
        self.assertEqual(self.m.posture_to_rgb("empty"), (0, 0, 0))      # 자리 비움은 끔

    def test_parse_posture(self):
        self.assertEqual(self.m.parse_posture(b'{"posture": "cross_left", "t": 1}'), "cross_left")
        self.assertEqual(self.m.parse_posture(b'{"posture": "cross_right", "t": 1}'), "cross_right")
        for bad in (b'{"posture": "sleep"}', b'{"posture": "lean"}', b'{"posture": "cross"}', b'{"posture": ["lean"]}', b'{"yaw": 90}', b'not json', b'[1]', b'null'):
            self.assertIsNone(self.m.parse_posture(bad), bad)   # 숙임은 12/2에 뺐고, 다리 꼬기는 12/6부터 왼 · 오른만

    def test_alert_topic_and_color(self):
        self.assertEqual(self.m.ALERT_TOPIC, b"khu/pcomp/seogh/alert")
        self.assertEqual(self.m.scale(self.m.ALERT_COLOR), (26, 0, 0))   # 빨강, 자세 색과 같은 밝기 0.1

    def test_parse_alert(self):
        self.assertIs(self.m.parse_alert(b'{"alert": true, "t": 1}'), True)
        self.assertIs(self.m.parse_alert(b'{"alert": false, "t": 1}'), False)
        for bad in (b'{"alert": 1}', b'{"alert": "true"}', b'{"posture": "good"}', b'not json', b'[1]', b'null'):
            self.assertIsNone(self.m.parse_alert(bad), bad)

    def test_twin_publishes_the_alert_topic(self):
        html = (SOURCE.parents[1] / "posture-twin.html").read_text(encoding="utf-8")
        self.assertIn("alert: base + '/alert'", html)
        self.assertIn("JSON.stringify({ alert: on", html)

    def test_twin_sends_the_same_posture_keys(self):
        html = (SOURCE.parents[1] / "posture-twin.html").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"key: '(\w+)'", html)), set(self.m.POSTURE_COLORS))


class ReconnectTests(unittest.TestCase):
    """칸 ⑧ (12/10): 끊겨도 멈추지 않고 다시 붙는 부분."""
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def setUp(self):
        self.clock = FakeClock()
        self.m.time = self.clock
        FakeMqttClient.fail_connect = None

    def test_wifi_timeout_returns_false_instead_of_stopping(self):
        wlan = FakeWlan(joins_after_ms=None, clock=self.clock)   # 핫스팟이 꺼져 있음
        self.assertFalse(self.m.connect_wifi(wlan))               # 예전에는 RuntimeError로 보드가 멈췄다
        self.assertGreaterEqual(self.clock.now, self.m.WIFI_TIMEOUT_MS)

    def test_wifi_joins_when_hotspot_comes_back(self):
        wlan = FakeWlan(joins_after_ms=3000, clock=self.clock)
        self.assertTrue(self.m.connect_wifi(wlan))
        self.assertEqual(wlan.calls, ["disconnect", "connect"])   # 남은 시도를 정리하고 새로 붙는다

    def test_mqtt_reconnect_subscribes_both_topics_again(self):
        client = self.m.connect_mqtt(lambda t, m: None)
        self.assertEqual(client.subscribed, [self.m.POSTURE_TOPIC, self.m.ALERT_TOPIC])   # retain된 자세 · 알림이 다시 들어온다
        self.assertEqual(client.timeout, self.m.MQTT_TIMEOUT_S)

    def test_failed_mqtt_connect_closes_its_socket(self):
        for err in (OSError("no route"), FakeMqttException(3)):
            FakeMqttClient.fail_connect = err
            with self.assertRaises(type(err)):
                self.m.connect_mqtt(lambda t, m: None)
            self.assertTrue(FakeMqttClient.last.sock.closed)   # 반쯤 열린 소켓을 남기지 않는다

    def test_close_quietly_ignores_dead_or_missing_socket(self):
        client = FakeMqttClient(b"id", "host")
        self.m.close_quietly(client)          # sock이 None이어도 그냥 넘어간다
        client.sock = FakeSock()
        self.m.close_quietly(client)
        self.assertTrue(client.sock.closed)

    def test_retry_matches_twin_and_link_color_is_blue(self):
        html = (SOURCE.parents[1] / "posture-twin.html").read_text(encoding="utf-8")
        self.assertIn(f"reconnectPeriod: {self.m.RETRY_MS}", html)
        self.assertEqual(self.m.scale(self.m.LINK_COLOR), (0, 0, 26))


if __name__ == "__main__":
    unittest.main()
