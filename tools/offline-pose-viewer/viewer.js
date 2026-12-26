import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import {
  BODY_LENGTH,
  BODY_WIDTH,
  CANNED_POSES,
  formatPose,
  parsePose,
  solvePose,
} from "./kinematics.js";

const LEG_COLORS = [0xf59e0b, 0x22d3ee, 0xa3e635, 0xe879f9];
const BODY_COLOR = 0x94a3b8;

const canvasHost = document.getElementById("canvas-host");
const poseInput = document.getElementById("pose-input");
const statusEl = document.getElementById("status");
const tableBody = document.getElementById("leg-table");
const poseNameEl = document.getElementById("pose-name");
const streamUrlEl = document.getElementById("stream-url");
const liveStatusEl = document.getElementById("live-status");
const liveTelemetryEl = document.getElementById("live-telemetry");
const FORBIDDEN_LIVE_PORTS = new Set(["5001", "8001"]);
let liveSource = null;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0f172a);

const camera = new THREE.PerspectiveCamera(40, 1, 1, 2000);
camera.up.set(0, 1, 0);
camera.position.set(320, 200, 340);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
canvasHost.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.target.set(0, 55, 0);

scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const keyLight = new THREE.DirectionalLight(0xffffff, 0.9);
keyLight.position.set(120, 220, 80);
scene.add(keyLight);
scene.add(new THREE.HemisphereLight(0xbfdbfe, 0x1e293b, 0.35));

const grid = new THREE.GridHelper(400, 20, 0x334155, 0x1e293b);
scene.add(grid);

const nativeGroup = new THREE.Group();
scene.add(nativeGroup);

const body = new THREE.Mesh(
  new THREE.BoxGeometry(BODY_LENGTH, 28, BODY_WIDTH),
  new THREE.MeshStandardMaterial({
    color: BODY_COLOR,
    metalness: 0.15,
    roughness: 0.55,
  }),
);
body.position.y = 14;
nativeGroup.add(body);

const head = new THREE.Mesh(
  new THREE.BoxGeometry(28, 20, 36),
  new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.5 }),
);
head.position.set(BODY_LENGTH / 2 + 10, 18, 0);
nativeGroup.add(head);

const axes = new THREE.AxesHelper(60);
axes.position.set(-BODY_LENGTH / 2 - 20, 0, -BODY_WIDTH / 2 - 20);
nativeGroup.add(axes);

const robotGroup = new THREE.Group();
nativeGroup.add(robotGroup);

function nativeToThree(point) {
  return new THREE.Vector3(point[0], -point[2], point[1]);
}

function addSegment(parent, from, to, color, radius) {
  const start = nativeToThree(from);
  const end = nativeToThree(to);
  const direction = new THREE.Vector3().subVectors(end, start);
  const length = direction.length();
  if (length < 0.001) {
    return;
  }
  const mesh = new THREE.Mesh(
    new THREE.CylinderGeometry(radius, radius, length, 10),
    new THREE.MeshStandardMaterial({ color, roughness: 0.4 }),
  );
  mesh.position.copy(start).add(end).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(
    new THREE.Vector3(0, 1, 0),
    direction.clone().normalize(),
  );
  parent.add(mesh);
}

function addJoint(parent, point, color, radius) {
  const mesh = new THREE.Mesh(
    new THREE.SphereGeometry(radius, 16, 12),
    new THREE.MeshStandardMaterial({ color, roughness: 0.35 }),
  );
  mesh.position.copy(nativeToThree(point));
  parent.add(mesh);
}

function restOnGround(solved) {
  let lowestNativeZ = 0;
  for (const leg of solved.legs) {
    lowestNativeZ = Math.max(lowestNativeZ, leg.foot[2]);
  }
  nativeGroup.position.y = lowestNativeZ;
}

function applyBeliefOrientation(snapshot) {
  nativeGroup.rotation.set(0, 0, 0);
  const imu = snapshot && snapshot.imu;
  if (!imu || !imu.updated || !imu.value) {
    return;
  }
  const deg = THREE.MathUtils.degToRad;
  nativeGroup.rotation.x = deg(Number(imu.value.pitch) || 0);
  nativeGroup.rotation.y = deg(Number(imu.value.yaw) || 0);
  nativeGroup.rotation.z = deg(Number(imu.value.roll) || 0);
}

function renderRobot(solved) {
  robotGroup.clear();
  restOnGround(solved);
  for (const leg of solved.legs) {
    const color = LEG_COLORS[leg.index];
    const chain = leg.ok ? leg.jointsNative : [leg.hip, leg.foot];
    for (let i = 0; i < chain.length - 1; i += 1) {
      addSegment(robotGroup, chain[i], chain[i + 1], color, i === 0 ? 3.2 : 2.4);
    }
    for (const joint of chain) {
      addJoint(robotGroup, joint, color, 4.2);
    }
    addJoint(robotGroup, leg.foot, 0xf8fafc, 5.2);
  }
}

function setStatus(message, kind) {
  statusEl.textContent = message;
  statusEl.dataset.kind = kind || "ok";
}

function fillTable(solved, snapshot) {
  tableBody.replaceChildren();
  const streamed = snapshot && snapshot.angle && snapshot.angle.value;
  for (const leg of solved.legs) {
    const row = document.createElement("tr");
    const angles = streamed
      ? streamed[leg.index].join("°, ") + "°"
      : leg.ok
        ? `${leg.angles[0]}°, ${leg.angles[1]}°, ${leg.angles[2]}°`
        : "IK failed";
    const source = streamed
      ? "commanded"
      : leg.ok
        ? "commanded IK"
        : "foot XYZ only";
    row.innerHTML = `
      <td><span class="swatch" style="background:#${LEG_COLORS[leg.index]
        .toString(16)
        .padStart(6, "0")}"></span>${leg.index}</td>
      <td>${leg.localPoint.map((value) => Number(value).toFixed(1)).join(", ")}</td>
      <td>${angles}</td>
      <td>${source}</td>`;
    tableBody.appendChild(row);
  }
}

function fillTelemetry(snapshot) {
  liveTelemetryEl.replaceChildren();
  if (!snapshot) {
    return;
  }
  const imu = snapshot.imu || {};
  const rows = [
    ["stamp", snapshot.timestamp_utc || String(snapshot.timestamp_unix_ms || "")],
    ["label", snapshot.label || ""],
    ["head", snapshot.head ? `${snapshot.head.value}° (${snapshot.head.source})` : ""],
    ["height", snapshot.height ? `${snapshot.height.value} (${snapshot.height.source})` : ""],
    [
      "relax",
      snapshot.relax_flag ? String(snapshot.relax_flag.value) : "",
    ],
    ["move_flag", snapshot.move_flag ? String(snapshot.move_flag.value) : ""],
    [
      "IMU",
      imu.updated
        ? `roll ${imu.value.roll}, pitch ${imu.value.pitch}, yaw ${imu.value.yaw} (${imu.source})`
        : "not updated (balance off)",
    ],
  ];
  for (const [key, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = key;
    const dd = document.createElement("dd");
    dd.textContent = value;
    liveTelemetryEl.append(dt, dd);
  }
}

function applyPose(point, label, snapshot) {
  const solved = solvePose(point);
  renderRobot(solved);
  applyBeliefOrientation(snapshot);
  if (snapshot && snapshot.head && Number.isFinite(Number(snapshot.head.value))) {
    const headDeg = Number(snapshot.head.value);
    head.rotation.z = THREE.MathUtils.degToRad(90 - headDeg);
  } else {
    head.rotation.z = 0;
  }
  fillTable(solved, snapshot);
  poseInput.value = formatPose(point);
  poseNameEl.textContent = label;
  const reach = solved.inReach
    ? "within Control.checkPoint reach"
    : "outside Control.checkPoint reach (25–130)";
  const ikFails = solved.legs.filter((leg) => !leg.ok).length;
  if (ikFails) {
    setStatus(
      `${label}: ${reach}. ${ikFails} leg(s) could not solve IK; feet still plotted from Control.point.`,
      "warn",
    );
  } else {
    setStatus(`${label}: ${reach}. Joints from Control.coordinateToAngle.`, "ok");
  }
}

function telemetryBaseUrl(raw) {
  const parsed = new URL(raw, window.location.href);
  if (FORBIDDEN_LIVE_PORTS.has(parsed.port)) {
    throw new Error(
      "Refusing TCP 5001/8001. Use the read-only pose port 5002.",
    );
  }
  return parsed.origin;
}

function stopLive(reason) {
  const wasLive = Boolean(liveSource);
  if (liveSource) {
    liveSource.close();
    liveSource = null;
  }
  liveStatusEl.textContent =
    reason ||
    "Offline canned poses. Live disconnect never sends CMD_RELAX.";
  if (
    wasLive &&
    poseNameEl.textContent.startsWith("Live")
  ) {
    poseNameEl.textContent = "Last live snapshot (disconnected)";
  }
}

function applySnapshot(snapshot, label) {
  const point = snapshot.point && snapshot.point.value;
  if (!point) {
    throw new Error("Snapshot missing commanded point.");
  }
  applyPose(point, label, snapshot);
  fillTelemetry(snapshot);
}

function startLive() {
  const origin = telemetryBaseUrl(streamUrlEl.value.trim());
  stopLive("Connecting…");
  const source = new EventSource(`${origin}/stream`);
  liveSource = source;
  source.addEventListener("pose", (event) => {
    try {
      const snapshot = JSON.parse(event.data);
      applySnapshot(snapshot, "Live commanded/reconstructed");
      liveStatusEl.textContent = `Live ${origin} — read-only port, not 5001.`;
    } catch (error) {
      setStatus(error.message, "error");
    }
  });
  source.onerror = () => {
    setStatus("Live stream error or disconnected (read-only; no CMD_RELAX).", "warn");
    liveStatusEl.textContent = "Live stream idle. Canned poses still work.";
  };
}

function loadCanned(name) {
  const point = CANNED_POSES[name];
  if (!point) {
    return;
  }
  stopLive();
  fillTelemetry(null);
  const labels = {
    default: "Default stand",
    stop: "Stop",
    relax: "Relax",
  };
  applyPose(point, labels[name] || name);
  history.replaceState(null, "", `#${name}`);
}

document.querySelectorAll("[data-pose]").forEach((button) => {
  button.addEventListener("click", () => loadCanned(button.dataset.pose));
});

document.getElementById("load-pose").addEventListener("click", () => {
  try {
    stopLive();
    fillTelemetry(null);
    const point = parsePose(poseInput.value);
    applyPose(point, "Loaded 12-number pose");
    history.replaceState(null, "", "#loaded");
  } catch (error) {
    setStatus(error.message, "error");
  }
});

document.getElementById("live-connect").addEventListener("click", () => {
  try {
    startLive();
  } catch (error) {
    setStatus(error.message, "error");
  }
});

document.getElementById("live-disconnect").addEventListener("click", () => {
  stopLive("Disconnected from live stream (read-only; servos unchanged).");
});

function resize() {
  const width = canvasHost.clientWidth;
  const height = canvasHost.clientHeight;
  camera.aspect = width / Math.max(height, 1);
  camera.updateProjectionMatrix();
  renderer.setSize(width, height);
}

window.addEventListener("resize", resize);
resize();

function animate() {
  requestAnimationFrame(animate);
  controls.update();
  renderer.render(scene, camera);
}
animate();

const hash = window.location.hash.replace("#", "");
if (hash && CANNED_POSES[hash]) {
  loadCanned(hash);
} else {
  loadCanned("default");
}
