"""Build a commanded/reconstructed pose snapshot without importing hardware.

The dict is the robot's software belief, not encoder or motion-capture truth.
This module must not import Control, Server, IMU, Servo, or PCA9685.
"""

from __future__ import annotations

from datetime import datetime, timezone

BELIEF_LABEL = "commanded/reconstructed; not measured ground truth"
SCHEMA = "robo-doge-pose-v1"
COMMANDED = "commanded"
RECONSTRUCTED = "reconstructed"


def _copy_legs(value):
    if value is None:
        return None
    return [list(leg) for leg in value]


def _field(value, source, **extra):
    payload = {"value": value, "source": source}
    payload.update(extra)
    return payload


def build_pose_snapshot(state, now=None):
    """Return a JSON-ready snapshot from a duck-typed state object.

    Expected attributes on *state*:
    point, angle, height, relax_flag, move_flag, head_angle
    imu_updated, and optionally imu_roll, imu_pitch, imu_yaw
    """
    if now is None:
        now = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    imu_updated = bool(getattr(state, "imu_updated", False))
    if imu_updated:
        imu = _field(
            {
                "roll": getattr(state, "imu_roll", None),
                "pitch": getattr(state, "imu_pitch", None),
                "yaw": getattr(state, "imu_yaw", None),
            },
            RECONSTRUCTED,
            updated=True,
            note="MPU6050 fusion while balance mode has called imuUpdate",
        )
    else:
        imu = _field(
            {"roll": None, "pitch": None, "yaw": None},
            RECONSTRUCTED,
            updated=False,
            note="IMU unused until CMD_BALANCE runs imuUpdate; zeros are not streamed as live",
        )

    return {
        "schema": SCHEMA,
        "timestamp_unix_ms": int(now.timestamp() * 1000),
        "timestamp_utc": now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "label": BELIEF_LABEL,
        "point": _field(_copy_legs(state.point), COMMANDED),
        "angle": _field(_copy_legs(state.angle), COMMANDED),
        "head": _field(getattr(state, "head_angle", 90), COMMANDED, channel=15),
        "height": _field(getattr(state, "height", None), COMMANDED),
        "relax_flag": _field(bool(getattr(state, "relax_flag", False)), COMMANDED),
        "move_flag": _field(getattr(state, "move_flag", None), COMMANDED),
        "imu": imu,
    }
