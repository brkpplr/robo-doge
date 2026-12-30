"""Software-only tests for the read-only pose stream. No Server/Control/IMU."""

from __future__ import annotations

import ast
import json
import pathlib
import sys
import time
import types
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent
SERVER = ROOT.parents[1] / "code" / "server"
sys.path.insert(0, str(SERVER))

from PoseStream import FORBIDDEN_PORTS, POSE_STREAM_PORT, PoseStream
from pose_snapshot import BELIEF_LABEL, build_pose_snapshot

HARDWARE_NAMES = {"Control", "Server", "IMU", "Servo", "PCA9685", "ADS7830", "Ultrasonic"}


def _forbidden_imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name.split(".")[0]
                if name in HARDWARE_NAMES:
                    found.append(name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                name = node.module.split(".")[0]
                if name in HARDWARE_NAMES:
                    found.append(name)
    return found


class SnapshotTests(unittest.TestCase):
    def test_commanded_fields_and_null_imu(self):
        state = types.SimpleNamespace(
            point=[[10, 99, 10], [10, 99, 10], [10, 99, -10], [10, 99, -10]],
            angle=[[84, -38, 91], [84, -38, 91], [96, -38, 91], [96, -38, 91]],
            height=99,
            relax_flag=False,
            move_flag=0,
            head_angle=90,
            imu_updated=False,
        )
        now = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)
        snap = build_pose_snapshot(state, now=now)
        self.assertEqual(snap["label"], BELIEF_LABEL)
        self.assertEqual(snap["point"]["source"], "commanded")
        self.assertEqual(snap["angle"]["source"], "commanded")
        self.assertEqual(snap["head"]["value"], 90)
        self.assertEqual(snap["head"]["channel"], 15)
        self.assertFalse(snap["imu"]["updated"])
        self.assertIsNone(snap["imu"]["value"]["roll"])
        self.assertEqual(snap["timestamp_unix_ms"], int(now.timestamp() * 1000))

    def test_imu_only_when_updated(self):
        state = types.SimpleNamespace(
            point=[[0, 99, 10]] * 4,
            angle=[[90, 0, 90]] * 4,
            height=99,
            relax_flag=True,
            move_flag=1,
            head_angle=70,
            imu_updated=True,
            imu_roll=1.5,
            imu_pitch=-2.0,
            imu_yaw=3.25,
        )
        snap = build_pose_snapshot(state)
        self.assertTrue(snap["imu"]["updated"])
        self.assertEqual(snap["imu"]["source"], "reconstructed")
        self.assertEqual(snap["imu"]["value"]["yaw"], 3.25)
        self.assertTrue(snap["relax_flag"]["value"])


class StreamTests(unittest.TestCase):
    def test_modules_do_not_import_hardware(self):
        for name in ("PoseStream.py", "pose_snapshot.py"):
            found = _forbidden_imports(SERVER / name)
            self.assertEqual(found, [], name)
        publisher = (ROOT / "fake_pose_publisher.py").read_text(encoding="utf-8")
        self.assertNotIn("import Control", publisher)
        self.assertNotIn("import Server", publisher)

    def test_control_port_still_relaxes_on_disconnect_not_pose_port(self):
        server_src = (SERVER / "Server.py").read_text(encoding="utf-8")
        stream_src = (SERVER / "PoseStream.py").read_text(encoding="utf-8")
        self.assertIn("self.control.order[0]=cmd.CMD_RELAX", server_src)
        self.assertIn("listen(1)", server_src)
        self.assertNotIn("setServoAngle", stream_src)
        self.assertNotIn("control.order", stream_src)

    def test_refuses_control_and_video_ports(self):
        for port in FORBIDDEN_PORTS:
            with self.assertRaises(ValueError):
                PoseStream(host="127.0.0.1", port=port)

    def test_default_port_is_not_5001(self):
        self.assertEqual(POSE_STREAM_PORT, 5002)
        self.assertNotIn(POSE_STREAM_PORT, FORBIDDEN_PORTS)

    def test_multiple_readers_and_disconnect_is_read_only(self):
        stream = PoseStream(host="127.0.0.1", port=0)
        stream.start()
        self.addCleanup(stream.stop)
        port = stream._httpd.server_address[1]
        dummy_order = ["KEEP", "", "", "", ""]
        state = types.SimpleNamespace(
            point=[[0, 99, 10], [0, 99, 10], [0, 99, -10], [0, 99, -10]],
            angle=[[84, -46, 92]] * 4,
            height=99,
            relax_flag=False,
            move_flag=0,
            head_angle=90,
            imu_updated=False,
        )
        stream.publish(build_pose_snapshot(state))
        url = "http://127.0.0.1:%s/pose.json" % port
        bodies = []
        for _ in range(2):
            with urllib.request.urlopen(url, timeout=2) as response:
                bodies.append(json.loads(response.read().decode("utf-8")))
        self.assertEqual(bodies[0]["point"]["value"][0], [0, 99, 10])
        self.assertEqual(bodies[1]["point"]["value"][0], [0, 99, 10])
        self.assertEqual(dummy_order[0], "KEEP")
        health = json.loads(
            urllib.request.urlopen(
                "http://127.0.0.1:%s/health" % port, timeout=2
            ).read().decode("utf-8")
        )
        self.assertTrue(health["read_only"])
        self.assertTrue(health["clients_may_disconnect"])

        class _Handler(urllib.request.BaseHandler):
            pass

        req = urllib.request.Request("http://127.0.0.1:%s/stream" % port)
        opener = urllib.request.build_opener()
        conn = opener.open(req, timeout=2)
        conn.close()
        deadline = time.time() + 2
        while stream.disconnect_count < 1 and time.time() < deadline:
            time.sleep(0.05)
        self.assertGreaterEqual(stream.disconnect_count, 1)
        self.assertEqual(dummy_order[0], "KEEP")
        with urllib.request.urlopen(url, timeout=2) as response:
            after = json.loads(response.read().decode("utf-8"))
        self.assertEqual(after["point"]["value"][0], [0, 99, 10])


if __name__ == "__main__":
    unittest.main()
