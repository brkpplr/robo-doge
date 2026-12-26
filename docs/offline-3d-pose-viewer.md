# Commanded-pose viewer (offline and live read-only)

A browser stick-figure of the pose the software believes: four `Control.point` feet, hips from `postureBalance`, and joints from `coordinateToAngle`. It is **commanded / reconstructed**, not encoder or motion-capture ground truth. There is no world position; the model stays in the body frame.

Canned poses work with **no robot**. Optional live data uses a **dedicated read-only HTTP port 5002**. Do not open TCP 5001 or 8001 from this page. A viewer disconnect on 5002 does not send `CMD_RELAX` and does not move servos. Multiple readers are allowed; the stream does not take the single control client on 5001.

Do not SSH to the Pi merely to open the viewer. Do not start `code/server/main.py` unless you intend to initialize hardware.

## Open the viewer (offline)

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

## Live read-only stream (port 5002)

The Pi server, once started for real hardware work, also binds HTTP **5002**:

- `GET /pose.json` — latest snapshot
- `GET /stream` — Server-Sent Events (`event: pose`)
- `GET /health` — `{ "read_only": true }`

Snapshots include `point`, `angle`, `head`, `height`, `relax_flag`, `move_flag`, timestamps, and IMU roll/pitch/yaw **only after** balance mode has called `imuUpdate`. Every numeric field is labeled `commanded` or `reconstructed`.

TCP **5001 is unchanged**: it still accepts one control client, and that client's disconnect still issues `CMD_RELAX`. Do not point the viewer at 5001. The viewer refuses ports 5001 and 8001.

### Fake publisher (no robot)

To exercise the live viewer without the Pi or servos:

```powershell
Set-Location C:\Users\bruno\code\robo-doge\tools\offline-pose-viewer
python fake_pose_publisher.py --host 127.0.0.1 --port 5002
```

Keep the viewer HTTP server on 8765, click **Connect live**, and watch default / stop / relax cycle. **Disconnect live** only closes the EventSource.

## Checks

Software-only, no hardware:

```powershell
Set-Location C:\Users\bruno\code\robo-doge\tools\offline-pose-viewer
python -m unittest test_kinematics.py test_pose_stream.py
```

These tests do not import `Control`, `Server`, `IMU`, or `PCA9685`, and they do not open TCP 5001.
