"""Software-only checks for the offline pose viewer kinematics port.

Copies Control.coordinateToAngle / angleToCoordinate / checkPoint math without
importing Control.py (that import constructs IMU and servo hardware).
"""

from __future__ import annotations

import json
import math
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent


def coordinate_to_angle(x, y, z):
    link_1 = 23
    link_2 = 55
    link_3 = 55
    a = math.pi / 2 - math.atan2(z, y)
    x_4 = link_1 * math.sin(a)
    x_5 = link_1 * math.cos(a)
    link_2_to_3 = math.sqrt((z - x_5) ** 2 + (y - x_4) ** 2 + x**2)
    w = x / link_2_to_3
    v = (link_2 * link_2 + link_2_to_3 * link_2_to_3 - link_3 * link_3) / (
        2 * link_2 * link_2_to_3
    )
    b = math.asin(round(w, 5)) - math.acos(round(v, 5))
    c = math.pi - math.acos(
        round((link_2**2 + link_3**2 - link_2_to_3**2) / (2 * link_3 * link_2), 2)
    )
    return (
        round(math.degrees(a)),
        round(math.degrees(b)),
        round(math.degrees(c)),
    )


def check_point(point):
    for x, y, z in point:
        length = math.sqrt(x**2 + y**2 + z**2)
        if length > 130 or length < 25:
            return False
    return True


CANNED = {
    "default": [[0, 99, 10], [0, 99, 10], [0, 99, -10], [0, 99, -10]],
    "stop": [[10, 99, 10], [10, 99, 10], [10, 99, -10], [10, 99, -10]],
    "relax": [[55, 78, 0], [55, 78, 0], [55, 78, 0], [55, 78, 0]],
}

EXPECTED_IK = {
    "default": [(84, -46, 92), (84, -46, 92), (96, -46, 92), (96, -46, 92)],
    "stop": [(84, -38, 91), (84, -38, 91), (96, -38, 91), (96, -38, 91)],
    "relax": [(90, 0, 90), (90, 0, 90), (90, 0, 90), (90, 0, 90)],
}


class KinematicsTests(unittest.TestCase):
    def test_canned_poses_match_control_math(self):
        for name, point in CANNED.items():
            self.assertTrue(check_point(point), name)
            for index, local in enumerate(point):
                self.assertEqual(
                    coordinate_to_angle(*local),
                    EXPECTED_IK[name][index],
                    f"{name} leg {index}",
                )

    def test_javascript_port_matches_python(self):
        script = """
import { CANNED_POSES, coordinateToAngle, parsePose, pointToBody, LEG_HIPS } from './kinematics.js';
const out = {};
for (const [name, point] of Object.entries(CANNED_POSES)) {
  out[name] = point.map((local) => coordinateToAngle(...local));
}
out.stopFoot0 = pointToBody(CANNED_POSES.stop[0], LEG_HIPS[0]);
out.parsed = parsePose('CMD_CALIBRATION#current#10#99#10#10#99#10#10#99#-10#10#99#-10');
console.log(JSON.stringify(out));
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout)
        for name, angles in EXPECTED_IK.items():
            self.assertEqual(payload[name], [list(item) for item in angles], name)
        self.assertEqual(payload["stopFoot0"], [68, 48, 99])
        self.assertEqual(
            payload["parsed"],
            [[10, 99, 10], [10, 99, 10], [10, 99, -10], [10, 99, -10]],
        )


if __name__ == "__main__":
    unittest.main()
