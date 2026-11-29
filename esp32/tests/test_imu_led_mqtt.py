"""PC에서 실행하는 계산 테스트. 보드 · secrets.py · 네트워크에 접근하지 않는다."""
import importlib.util
import math
from pathlib import Path
import re
import sys
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "imu_led_mqtt.py"


class FakeTlsContext:
    """MicroPython ssl.SSLContext 흉내. 보드처럼 verify_mode만 바꿀 수 있게 둔다."""
    def __init__(self, protocol):
        self.protocol = protocol
        self.verify_mode = "default"


class FakeMqttClient:
    """umqtt.simple.MQTTClient 흉내. 받은 인자와 콜백만 기억한다."""
    def __init__(self, client_id, server, **kwargs):
        self.client_id, self.server, self.kwargs, self.callback = client_id, server, kwargs, None

    def set_callback(self, callback):
        self.callback = callback


def load_module():
    stubs = {name: types.ModuleType(name) for name in
             ("network", "ntptime", "ubinascii", "machine", "neopixel", "umqtt", "umqtt.simple", "secrets", "ssl")}
    stubs["machine"].I2C = stubs["machine"].Pin = object
    stubs["neopixel"].NeoPixel = object
    stubs["umqtt.simple"].MQTTClient = FakeMqttClient
    stubs["ubinascii"].hexlify = lambda data: data.hex().encode()
    stubs["secrets"].WIFI_SSID = stubs["secrets"].WIFI_PASSWORD = ""
    stubs["secrets"].MQTT_USER, stubs["secrets"].MQTT_PASSWORD = "board", "pw"
    stubs["ssl"].SSLContext = FakeTlsContext
    stubs["ssl"].PROTOCOL_TLS_CLIENT = "tls-client"
    stubs["ssl"].CERT_NONE = "cert-none"
    with patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("imu_led_mqtt", SOURCE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class ImuLedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def test_accel_angles_flat_and_tilted(self):
        self.assertEqual(self.m.accel_angles(0, 0, 1), (0.0, 0.0))
        s = math.sin(math.radians(30)); c = math.cos(math.radians(30))
        roll, pitch = self.m.accel_angles(0, s, c)      # X축으로 +30도 돌린 중력
        self.assertAlmostEqual(roll, 30, places=6); self.assertAlmostEqual(pitch, 0, places=6)
        roll, pitch = self.m.accel_angles(-s, 0, c)     # Y축으로 +30도 돌린 중력
        self.assertAlmostEqual(roll, 0, places=6); self.assertAlmostEqual(pitch, 30, places=6)

    def test_filter_follows_gyro_then_settles_to_gravity(self):
        angles = (0.0, 0.0, 0.0)
        for _ in range(100):                             # 1초 동안 X축 30도/초, 중력은 아직 평평
            angles = self.m.update_angles(angles, (0, 0, 1), (30, 0, 0), 0.01)
        self.assertGreater(angles[0], 10)                # 자이로를 따라 돌았다
        s = math.sin(math.radians(30)); c = math.cos(math.radians(30))
        for _ in range(1000):                            # 10초 동안 멈춰 있음 (자이로 0, 중력은 30도)
            angles = self.m.update_angles(angles, (0, s, c), (0, 0, 0), 0.01)
        self.assertAlmostEqual(angles[0], 30, delta=0.1) # 가속도 쪽으로 수렴
        self.assertAlmostEqual(angles[2], 0, delta=1e-9)

    def test_yaw_integrates_and_wraps(self):
        angles = (0.0, 0.0, 170.0)
        angles = self.m.update_angles(angles, (0, 0, 1), (0, 0, 20), 1.0)
        self.assertAlmostEqual(angles[2], -170, places=6)

    def test_posture_colors(self):
        self.assertEqual(self.m.posture_to_rgb("lean", brightness=1), (255, 0, 0))
        self.assertEqual(self.m.posture_to_rgb("good"), (0, 26, 0))      # 기본 밝기 0.1
        self.assertEqual(self.m.posture_to_rgb("empty"), (0, 0, 0))      # 자리 비움은 끔

    def test_twin_sends_the_same_posture_keys(self):
        html = (SOURCE.parents[1] / "posture-twin.html").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"key: '(\w+)'", html)), set(self.m.POSTURE_COLORS))

    def test_client_uses_cloud_tls_and_board_account(self):
        callback = lambda topic, msg: None
        client = self.m.make_client(callback)
        self.assertTrue(client.server.endswith(".emqxsl.com"))
        self.assertEqual((client.kwargs["port"], client.kwargs["user"], client.kwargs["password"]), (8883, "board", "pw"))
        tls = client.kwargs["ssl"]
        self.assertEqual((tls.protocol, tls.verify_mode), ("tls-client", "cert-none"))
        self.assertIs(client.callback, callback)

    def test_topics(self):
        self.assertEqual(self.m.IMU_TOPIC, b"khu/pcomp/seogh/imu")
        self.assertEqual(self.m.POSTURE_TOPIC, b"khu/pcomp/seogh/posture")

    def test_publish_rate_stays_under_serverless_limit(self):
        self.assertGreaterEqual(self.m.PUBLISH_MS, 100)    # 클라이언트당 초당 10개 상한

    def test_parse_posture(self):
        self.assertEqual(self.m.parse_posture(b'{"posture": "cross", "t": 1}'), "cross")
        for bad in (b'{"posture": "sleep"}', b'{"posture": ["lean"]}', b'{"yaw": 90}', b'not json', b'[1]', b'null'):
            self.assertIsNone(self.m.parse_posture(bad), bad)


if __name__ == "__main__":
    unittest.main()
