// Port of Control.py coordinateToAngle / angleToCoordinate / postureBalance
// hip pairing. Software-only: this module never talks to hardware.

export const LINK_1 = 23;
export const LINK_2 = 55;
export const LINK_3 = 55;
export const BODY_LENGTH = 136;
export const BODY_WIDTH = 76;
export const POINT_X_OFFSET = 10;
export const REACH_MIN = 25;
export const REACH_MAX = 130;

// body_struc columns in postureBalance, then the Attitude Angle remap in
// changeCoordinates: point[0] <- col 0, point[1] <- col 2, point[2] <- col 3,
// point[3] <- col 1. Do not "fix" this into a neater FR/FL/RR/RL layout.
const HALF_L = BODY_LENGTH / 2;
const HALF_B = BODY_WIDTH / 2;
const BODY_STRUC = [
  [HALF_L, HALF_B, 0],
  [HALF_L, -HALF_B, 0],
  [-HALF_L, HALF_B, 0],
  [-HALF_L, -HALF_B, 0],
];

export const LEG_HIPS = [
  BODY_STRUC[0],
  BODY_STRUC[2],
  BODY_STRUC[3],
  BODY_STRUC[1],
];

export const CANNED_POSES = {
  default: [
    [0, 99, 10],
    [0, 99, 10],
    [0, 99, -10],
    [0, 99, -10],
  ],
  stop: [
    [10, 99, 10],
    [10, 99, 10],
    [10, 99, -10],
    [10, 99, -10],
  ],
  relax: [
    [55, 78, 0],
    [55, 78, 0],
    [55, 78, 0],
    [55, 78, 0],
  ],
};

export function pyRound(value, ndigits) {
  if (ndigits === undefined) {
    const sign = Math.sign(value) || 1;
    const abs = Math.abs(value);
    const floored = Math.floor(abs);
    const frac = abs - floored;
    let nearest;
    if (frac > 0.5) {
      nearest = floored + 1;
    } else if (frac < 0.5) {
      nearest = floored;
    } else {
      nearest = floored % 2 === 0 ? floored : floored + 1;
    }
    return sign * nearest;
  }
  const factor = 10 ** ndigits;
  return pyRound(value * factor) / factor;
}

export function coordinateToAngle(x, y, z) {
  const aRad = Math.PI / 2 - Math.atan2(z, y);
  const hipY = LINK_1 * Math.sin(aRad);
  const hipZ = LINK_1 * Math.cos(aRad);
  const link2To3 = Math.sqrt((z - hipZ) ** 2 + (y - hipY) ** 2 + x ** 2);
  if (link2To3 === 0) {
    throw new Error("IK failed: zero thigh-shank span");
  }
  const w = x / link2To3;
  const v =
    (LINK_2 * LINK_2 + link2To3 * link2To3 - LINK_3 * LINK_3) /
    (2 * LINK_2 * link2To3);
  const kneeArg =
    (LINK_2 ** 2 + LINK_3 ** 2 - link2To3 ** 2) / (2 * LINK_3 * LINK_2);
  const bRad = Math.asin(pyRound(w, 5)) - Math.acos(pyRound(v, 5));
  const cRad = Math.PI - Math.acos(pyRound(kneeArg, 2));
  if (![aRad, bRad, cRad].every(Number.isFinite)) {
    throw new Error("IK failed: non-finite angle");
  }
  return [
    pyRound((aRad * 180) / Math.PI),
    pyRound((bRad * 180) / Math.PI),
    pyRound((cRad * 180) / Math.PI),
  ];
}

export function angleToCoordinate(aDeg, bDeg, cDeg) {
  const a = (Math.PI / 180) * aDeg;
  const b = (Math.PI / 180) * bDeg;
  const c = (Math.PI / 180) * cDeg;
  const x = LINK_3 * Math.sin(b + c) + LINK_2 * Math.sin(b);
  const y =
    LINK_3 * Math.sin(a) * Math.cos(b + c) +
    LINK_2 * Math.sin(a) * Math.cos(b) +
    LINK_1 * Math.sin(a);
  const z =
    LINK_3 * Math.cos(a) * Math.cos(b + c) +
    LINK_2 * Math.cos(a) * Math.cos(b) +
    LINK_1 * Math.cos(a);
  return [x, y, z];
}

export function jointPositionsLocal(aDeg, bDeg, cDeg) {
  const a = (Math.PI / 180) * aDeg;
  const b = (Math.PI / 180) * bDeg;
  const c = (Math.PI / 180) * cDeg;
  const hip = [0, 0, 0];
  const afterHip = [0, LINK_1 * Math.sin(a), LINK_1 * Math.cos(a)];
  const knee = [
    LINK_2 * Math.sin(b),
    LINK_2 * Math.sin(a) * Math.cos(b) + LINK_1 * Math.sin(a),
    LINK_2 * Math.cos(a) * Math.cos(b) + LINK_1 * Math.cos(a),
  ];
  const foot = angleToCoordinate(aDeg, bDeg, cDeg);
  return [hip, afterHip, knee, foot];
}

export function pointToBody(localPoint, hip) {
  return [
    hip[0] + localPoint[0] - POINT_X_OFFSET,
    hip[1] + localPoint[2],
    hip[2] + localPoint[1],
  ];
}

export function checkPoint(point) {
  for (const [x, y, z] of point) {
    const length = Math.sqrt(x * x + y * y + z * z);
    if (length > REACH_MAX || length < REACH_MIN) {
      return false;
    }
  }
  return true;
}

export function parsePose(text) {
  const trimmed = text.trim();
  if (!trimmed) {
    throw new Error("Paste 12 numbers for Control.point.");
  }
  const withoutCommand = trimmed.replace(
    /^CMD_CALIBRATION(?:#current)?#/i,
    "",
  );
  const tokens = withoutCommand.split(/[#,\s]+/).filter(Boolean);
  if (tokens.length !== 12) {
    throw new Error(
      `Need 12 numbers (4 legs x X Y Z), got ${tokens.length}.`,
    );
  }
  const values = tokens.map((token) => {
    const value = Number(token);
    if (!Number.isFinite(value)) {
      throw new Error(`Not a number: ${token}`);
    }
    return value;
  });
  const point = [];
  for (let index = 0; index < 12; index += 3) {
    point.push(values.slice(index, index + 3));
  }
  return point;
}

export function formatPose(point) {
  return point.map((leg) => leg.join("\t")).join("\n");
}

export function solveLeg(localPoint) {
  try {
    const angles = coordinateToAngle(
      localPoint[0],
      localPoint[1],
      localPoint[2],
    );
    return { ok: true, angles, joints: jointPositionsLocal(...angles) };
  } catch (error) {
    return { ok: false, error: error.message, angles: null, joints: null };
  }
}

export function solvePose(point) {
  if (!Array.isArray(point) || point.length !== 4) {
    throw new Error("Pose must be four [x, y, z] legs.");
  }
  return {
    inReach: checkPoint(point),
    legs: point.map((localPoint, index) => {
      const solved = solveLeg(localPoint);
      const hip = LEG_HIPS[index];
      const jointsNative = solved.ok
        ? solved.joints.map((joint) => pointToBody(joint, hip))
        : [pointToBody([0, 0, 0], hip), pointToBody(localPoint, hip)];
      return {
        index,
        localPoint,
        hip,
        foot: pointToBody(localPoint, hip),
        ...solved,
        jointsNative,
      };
    }),
  };
}
