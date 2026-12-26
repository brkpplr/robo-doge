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

function fillTable(solved) {
  tableBody.replaceChildren();
  for (const leg of solved.legs) {
    const row = document.createElement("tr");
    const angles = leg.ok
      ? `${leg.angles[0]}°, ${leg.angles[1]}°, ${leg.angles[2]}°`
      : "IK failed";
    row.innerHTML = `
      <td><span class="swatch" style="background:#${LEG_COLORS[leg.index]
        .toString(16)
        .padStart(6, "0")}"></span>${leg.index}</td>
      <td>${leg.localPoint.map((value) => Number(value).toFixed(1)).join(", ")}</td>
      <td>${angles}</td>
      <td>${leg.ok ? "commanded IK" : "foot XYZ only"}</td>`;
    tableBody.appendChild(row);
  }
}

function applyPose(point, label) {
  const solved = solvePose(point);
  renderRobot(solved);
  fillTable(solved);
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

function loadCanned(name) {
  const point = CANNED_POSES[name];
  if (!point) {
    return;
  }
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
    const point = parsePose(poseInput.value);
    applyPose(point, "Loaded 12-number pose");
    history.replaceState(null, "", "#loaded");
  } catch (error) {
    setStatus(error.message, "error");
  }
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
