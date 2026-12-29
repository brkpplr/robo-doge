#!/usr/bin/env python3
"""Publish canned Control.point poses on the read-only stream. No hardware."""

from __future__ import annotations

import argparse
import sys
import time
import types
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "code" / "server"
sys.path.insert(0, str(SERVER))

from PoseStream import POSE_STREAM_PORT, PoseStream  # noqa: E402
from pose_snapshot import build_pose_snapshot  # noqa: E402

CANNED = {
    "default": {
        "point": [[0, 99, 10], [0, 99, 10], [0, 99, -10], [0, 99, -10]],
        "angle": [[84, -46, 92], [84, -46, 92], [96, -46, 92], [96, -46, 92]],
        "height": 99,
        "relax_flag": False,
        "move_flag": 0,
        "head_angle": 90,
    },
    "stop": {
        "point": [[10, 99, 10], [10, 99, 10], [10, 99, -10], [10, 99, -10]],
        "angle": [[84, -38, 91], [84, -38, 91], [96, -38, 91], [96, -38, 91]],
        "height": 99,
        "relax_flag": False,
        "move_flag": 0,
        "head_angle": 90,
    },
    "relax": {
        "point": [[55, 78, 0], [55, 78, 0], [55, 78, 0], [55, 78, 0]],
        "angle": [[90, 0, 90], [90, 0, 90], [90, 0, 90], [90, 0, 90]],
        "height": 78,
        "relax_flag": True,
        "move_flag": 0,
        "head_angle": 90,
    },
}


def state_for(name, imu_updated=False):
    fields = dict(CANNED[name])
    fields["imu_updated"] = imu_updated
    if imu_updated:
        fields["imu_roll"] = 2.5
        fields["imu_pitch"] = -1.0
        fields["imu_yaw"] = 0.0
    return types.SimpleNamespace(**fields)


def main():
    parser = argparse.ArgumentParser(
        description="Fake read-only pose publisher (no robot, no TCP 5001)."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=POSE_STREAM_PORT)
    parser.add_argument("--interval", type=float, default=2.0)
    args = parser.parse_args()
    stream = PoseStream(host=args.host, port=args.port)
    stream.start()
    names = ["default", "stop", "relax"]
    print(
        "fake pose publisher on http://%s:%s/stream (read-only, no servos)"
        % (args.host, args.port),
        flush=True,
    )
    try:
        index = 0
        while True:
            name = names[index % len(names)]
            snapshot = build_pose_snapshot(
                state_for(name, imu_updated=(name == "stop")),
                now=datetime.now(timezone.utc),
            )
            snapshot["fake_pose"] = name
            stream.publish(snapshot)
            time.sleep(args.interval)
            index += 1
    except KeyboardInterrupt:
        pass
    finally:
        stream.stop()


if __name__ == "__main__":
    main()
