# Offline 3D commanded-pose viewer

A browser stick-figure of the pose the software believes: four `Control.point` feet, hips from `postureBalance`, and joints from `coordinateToAngle`. It is **commanded / reconstructed**, not encoder or motion-capture ground truth. There is no world position; the model stays in the body frame.

This page does not talk to the robot. Do not open TCP 5001, SSH, or start `code/server/main.py` to use it.

## Open the viewer

From the repository root, serve the folder (ES modules will not load from `file://`):

```powershell
Set-Location C:\Users\bruno\code\robo-doge\tools\offline-pose-viewer
python -m http.server 8765
```

Then open `http://127.0.0.1:8765/` in a browser. The page loads Three.js from a CDN, so the machine needs outbound HTTPS.

Canned poses from `Control.py`:

- Default stand: `Control.point` at init (`[0, 99, ±10]`)
- Stop: `Control.stop` at height 99 (`[10, 99, ±10]`)
- Relax: `Control.relax(True)` target (`[55, 78, 0]`)

Paste twelve numbers (whitespace, commas, or `#`, including a `CMD_CALIBRATION#current#…` line) and click **Load pose**.

## Checks

Software-only, no hardware:

```powershell
Set-Location C:\Users\bruno\code\robo-doge\tools\offline-pose-viewer
python -m unittest test_kinematics.py
```

That compares the JavaScript IK port to the `Control.py` angle math without importing `Control` (importing `Control` constructs IMU and servo objects).

## Live stream

Not implemented. A later read-only telemetry path must not share the control socket that sends `CMD_RELAX` on disconnect.
