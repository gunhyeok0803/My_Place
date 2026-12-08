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


class FakeMqttClient:
    def __init__(self, client_id, server, **kwargs):
        self.client_id, self.server, self.kwargs, self.callback = client_id, server, kwargs, None

    def set_callback(self, callback):
        self.callback = callback


def load_module():
    stubs = {name: types.ModuleType(name) for name in
             ("network", "ntptime", "ubinascii", "machine", "neopixel", "umqtt", "umqtt.simple", "secrets", "ssl")}
    stubs["machine"].ADC = stubs["machine"].Pin = object
    stubs["neopixel"].NeoPixel = object
    stubs["umqtt.simple"].MQTTClient = FakeMqttClient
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


if __name__ == "__main__":
    unittest.main()
