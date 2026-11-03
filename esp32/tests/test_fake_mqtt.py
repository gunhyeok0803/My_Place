"""PC에서 실행하는 모의 테스트. 실제 secrets.py나 보드에 접근하지 않는다."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch
import json

SOURCE = Path(__file__).resolve().parents[1] / "fake_mqtt.py"


class FakeMqttTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.messages = []
        self.disconnected = False
        self.epoch_year = 1970
        self.wifi_up = True
        self.wifi_disconnected = False
        self.ntp_fail = False
        owner = self

        class WLAN:
            def active(self, value): pass
            def isconnected(self): return owner.wifi_up
            def connect(self, ssid, password): pass
            def disconnect(self): owner.wifi_disconnected = True

        class Client:
            def __init__(self, client_id, host, **kwargs):
                owner.host = host
                owner.options = kwargs
                self.sock = types.SimpleNamespace(settimeout=lambda value: None)
            def connect(self): pass
            def publish(self, topic, payload, **kwargs):
                if len(owner.messages) == 51:
                    raise KeyboardInterrupt
                owner.messages.append((owner.now, topic, json.loads(payload), kwargs))
            def disconnect(self): owner.disconnected = True

        def sleep(ms): self.now += ms
        def ntp():
            if self.ntp_fail: raise OSError("mock NTP outage")

        modules = {
            "network": types.SimpleNamespace(STA_IF=0, WLAN=lambda mode: WLAN()),
            "ntptime": types.SimpleNamespace(settime=ntp),
            "time": types.SimpleNamespace(ticks_ms=lambda: self.now,
                ticks_diff=lambda a, b: a-b, sleep_ms=sleep,
                time=lambda: 100, gmtime=lambda value: (self.epoch_year,)),
            "os": types.SimpleNamespace(urandom=lambda size: b"test"[:size]),
            "ubinascii": types.SimpleNamespace(hexlify=lambda value: b"74657374"),
            "umqtt": types.ModuleType("umqtt"),
            "umqtt.simple": types.SimpleNamespace(MQTTClient=Client),
            # 모의 모듈로 실제 비밀 파일 import를 차단한다.
            "secrets": types.SimpleNamespace(WIFI_SSID="mock", WIFI_PASSWORD=""),
        }
        with patch.dict(sys.modules, modules):
            spec = importlib.util.spec_from_file_location("fake_mqtt_test_target", SOURCE)
            self.app = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.app)

    def test_publish_contract_and_cadence(self):
        with self.assertRaises(KeyboardInterrupt): self.app.main()
        self.assertEqual(self.host, "broker.emqx.io")
        self.assertEqual(self.options["port"], 1883)
        self.assertEqual(len(self.messages), 51)
        for i, (when, topic, data, flags) in enumerate(self.messages):
            self.assertEqual(when, i * 200)
            self.assertEqual(topic, b"khu/pcomp/seogh/sensor")
            self.assertEqual(data["seat"], list(self.app.FAKE_SEATS[(i // 25) % 2]))
            self.assertEqual(data["t"], 100000)
            self.assertTrue(all(0 <= v <= 4095 for v in data["seat"]))
            self.assertEqual(flags, {"retain": False, "qos": 0})
        self.assertTrue(self.disconnected)

    def test_ntp_failure_omits_timestamp(self):
        self.ntp_fail = True
        with self.assertRaises(KeyboardInterrupt): self.app.main()
        self.assertTrue(all("t" not in msg[2] for msg in self.messages))

    def test_epoch_conversion(self):
        self.assertEqual(self.app.unix_ms(), 100000)
        self.epoch_year = 2000
        self.assertEqual(self.app.unix_ms(), 946684900000)

    def test_wifi_timeout(self):
        self.wifi_up = False
        with self.assertRaises(RuntimeError): self.app.connect_wifi()
        self.assertEqual(self.now, 20000)
        self.assertTrue(self.wifi_disconnected)

    def test_invalid_id_rejected(self):
        for value in ("", "bad/id", "a" * 13):
            self.app.DEVICE_ID = value
            with self.assertRaises(ValueError): self.app.main()
        self.assertEqual(self.messages, [])


if __name__ == "__main__":
    unittest.main()
