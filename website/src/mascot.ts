import { COLORS } from "./brand.ts";

export type Pair = readonly [left: number, right: number];

export interface Pose {
  x: number;
  y: number;
  open: Pair;
  cheek: Pair;
  slope: number;
  converge: number;
  tilt: number;
  swing: number;
  turn: number;
  stretch: number;
  stem: number;
}

export const NEUTRAL: Pose = {
  x: 0,
  y: 0,
  open: [0.92, 0.92],
  cheek: [0, 0],
  slope: 0,
  converge: 0.2,
  tilt: 0,
  swing: 0,
  turn: 0,
  stretch: 1,
  stem: 1,
};

const pose = (p: Partial<Pose>): Pose => ({ ...NEUTRAL, ...p });

export const EXPRESSIONS = {
  sleeping: pose({ open: [0, 0], tilt: -9, stretch: 1.03 }),
  listening: pose({ x: 0.35, y: 0.6, open: [0.9, 0.9], tilt: 5 }),
  hearing: pose({ y: -0.05, open: [1.08, 1.08], converge: 0.34, tilt: -6 }),
  understood: pose({ open: [1.02, 0], cheek: [0.12, 0.9], converge: 0.3, tilt: 9 }),
  working: pose({ x: 0.85, y: 0.35, open: [0.84, 0.84], slope: -7, converge: 0, turn: 0.45, tilt: 3 }),
  thinking: pose({ x: -0.6, y: -0.75, open: [1, 0.86], converge: 0, tilt: -11, turn: -0.25 }),
  asking: pose({ y: 0.02, open: [1.3, 1.3], converge: 0.36, stretch: 1.04 }),
  approved: pose({ open: [1.2, 1.2], cheek: [0.48, 0.48], converge: 0.2, stretch: 1.07, y: -0.3 }),
  arrived: pose({ open: [0, 0], cheek: [1, 1], tilt: 6, stretch: 0.96 }),
  blocked: pose({ x: -0.8, y: 0.45, open: [0.78, 0.78], slope: 15, converge: 0, tilt: 8, turn: -0.3, stretch: 0.97 }),
  braking: pose({ open: [1.22, 1.22], converge: 0.15, swing: 14, tilt: 7, y: 0.1 }),
  pardon: pose({ open: [1.2, 0.74], converge: 0.34, tilt: 15, y: 0.12 }),
} as const satisfies Record<string, Pose>;

export type Expression = keyof typeof EXPRESSIONS;

export interface Drawing {
  mount: string;
  body: string;
  glass: string;
  whites: string;
  pupils: string;
  glints: string;
  single: string;
}

export const MEASURES = {
  width: 200,
  stem: 62,
  height: 178,
} as const;

const SMALL = 56;

type Point = readonly [x: number, y: number];
type Project = (x: number, y: number) => Point;

const round = (n: number): number => Math.round(n * 100) / 100;
const clamp = (n: number, bottom: number, top: number): number => Math.min(top, Math.max(bottom, n));
const mix = (a: number, b: number, k: number): number => a + (b - a) * k;
const write = ([x, y]: Point): string => `${round(x)} ${round(y)}`;

function angle(deg: number): Point {
  return [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180)];
}

function curves(project: Project, start: Point, rest: ReadonlyArray<Point>): string {
  const points = rest.map(([x, y]) => write(project(x, y)));
  return `M${write(project(start[0], start[1]))}C${points.join(" ")}Z`;
}

function circle(project: Project, cx: number, cy: number, r: number): string {
  if (r <= 0) {
    return "";
  }
  const k = r * 0.5523;
  return curves(project, [cx + r, cy], [
    [cx + r, cy + k], [cx + k, cy + r], [cx, cy + r],
    [cx - k, cy + r], [cx - r, cy + k], [cx - r, cy],
    [cx - r, cy - k], [cx - k, cy - r], [cx, cy - r],
    [cx + k, cy - r], [cx + r, cy - k], [cx + r, cy],
  ]);
}

const BODY: ReadonlyArray<Point> = [
  [62, 0], [84, 2], [94, 12],
  [102, 20], [102, 36], [98, 52],
  [94, 72], [90, 84], [82, 98],
  [74, 112], [56, 116], [0, 116],
  [-56, 116], [-74, 112], [-82, 98],
  [-90, 84], [-94, 72], [-98, 52],
  [-102, 36], [-102, 20], [-94, 12],
  [-84, 2], [-62, 0], [0, 0],
];

const FOOT: ReadonlyArray<Point> = [
  [-20, -1], [20, -1], [34, -1],
  [30, 9], [20, 13], [0, 13],
  [-20, 13], [-30, 9], [-34, -1],
];

interface Eye {
  white: string;
  pupil: string;
  glint: string;
}

function visible(
  project: Project,
  disc: { x: number; y: number; r: number },
  top: (x: number) => number,
  bottom: (x: number) => number,
): string {
  const N = 26;
  const upper: Array<string> = [];
  const lower: Array<string> = [];
  for (let i = 0; i <= N; i += 1) {
    const u = -Math.cos((Math.PI * i) / N);
    const x = disc.x + u * disc.r;
    const half = Math.sqrt(Math.max(0, 1 - u * u)) * disc.r;
    const t = Math.max(disc.y - half, top(x));
    const b = Math.min(disc.y + half, bottom(x));
    if (t <= b) {
      upper.push(write(project(x, t)));
      lower.push(write(project(x, b)));
    }
  }
  return upper.length < 3 ? "" : `M${[...upper, ...lower.toReversed()].join("L")}Z`;
}

function eye(project: Project, p: Pose, side: 0 | 1, small: boolean): Eye {
  const sign = side === 0 ? -1 : 1;
  const open = p.open[side];
  const cheek = p.cheek[side];
  const far = 1 - 0.14 * Math.max(0, p.turn * sign);
  const r = (small ? 42 : 38) * (1 + Math.max(0, open - 1) * 0.3) * far;
  const cx = sign * (small ? 46 : 43) + p.turn * 13 + p.x * 3;
  const cy = 58 + p.y * 3;
  const slit = small ? 0.36 : 0.27;
  const lid = clamp(open, 0, 1);
  const hollow = mix(mix(0.52, 1, Math.min(1, lid * 1.8)), -0.5, cheek);
  const ceiling = mix(slit - hollow, 1, lid);
  const slope = sign * Math.tan((p.slope * Math.PI) / 180) * Math.min(1, lid * 2);
  const arc = (x: number): number => Math.sqrt(Math.max(0, 1 - ((x - cx) / r) ** 2)) * r;
  const drop = cheek * mix(0.12, 0.34, Math.min(1, lid * 2.5)) * r;
  const bottom = (x: number): number => cy + drop + hollow * arc(x);
  const top = (x: number): number =>
    Math.min(Math.max(cy - arc(x), cy + drop - ceiling * arc(x) + (slope * (x - cx) * arc(x)) / r), bottom(x) - slit * arc(x) * 0.5);
  const rp = r * (small ? 0.6 : 0.57);
  const px = cx + (p.x - sign * p.converge) * (r - rp) * 0.94;
  const py = cy + p.y * (r - rp) * 0.94;
  const sees = lid > 0.16;
  const sparkle = r * 0.17;
  const ex = px + rp * 0.34;
  const ey = py - rp * 0.36;
  const clear = sees && [ex - sparkle, ex, ex + sparkle].every((x) => ey - sparkle > top(x) && ey + sparkle < bottom(x));
  return {
    white: visible(project, { x: cx, y: cy, r }, top, bottom),
    pupil: sees ? visible(project, { x: px, y: py, r: rp }, top, bottom) : "",
    glint: clear ? circle(project, ex, ey, sparkle) : "",
  };
}

export function draw(p: Pose, size = 200): Drawing {
  const small = size < SMALL;
  const scale = size / MEASURES.width;
  const span = MEASURES.stem * p.stem;
  const [cb, sb] = angle(-p.swing);
  const [cp, sp] = angle(p.tilt);
  const hang: Project = (x, y) => [(x * cb - y * sb) * scale, (x * sb + y * cb) * scale];
  const foot: Project = (x, y) => [x * scale, (y + 14 * Math.min(0, p.stem)) * scale];
  const widthScale = (1 / Math.sqrt(p.stretch)) * (1 - 0.07 * Math.abs(p.turn));
  const head: Project = (x, y) => {
    const [u, v] = [x * widthScale, y * p.stretch];
    return hang(u * cp - v * sp, span + u * sp + v * cp);
  };
  const [left, right] = [eye(head, p, 0, small), eye(head, p, 1, small)];
  const e = small ? 13 : 8;
  const stemEnd = Math.max(span + 10, -40);
  const stripe = (a: number, b: number, l: number): string =>
    `M${write(head(a, 14))}L${write(head(a + l, 14))}L${write(head(b + l, 102))}L${write(head(b, 102))}Z`;
  const body = curves(head, [0, 0], BODY);
  const [whites, pupils, glints] = [left.white + right.white, left.pupil + right.pupil, left.glint + right.glint];
  return {
    mount: [
      `M${[hang(-e, -40), hang(e, -40), hang(e, stemEnd), hang(-e, stemEnd)].map(write).join("L")}Z`,
      small ? "" : circle(head, 0, -3, 17) + curves(foot, [-34, -1], FOOT),
    ].join(""),
    body,
    glass: small ? "" : stripe(40, 10, 16) + stripe(66, 36, 7),
    whites,
    pupils,
    glints,
    single: body + whites + pupils + glints,
  };
}

export interface Colors {
  body: string;
  glass: string;
  eye: string;
  pupil: string;
  edge?: string;
}

export const ON = {
  light: { body: COLORS.night, glass: "#20276a", eye: COLORS.white, pupil: COLORS.night },
  night: { body: COLORS.night, glass: "#20276a", eye: COLORS.white, pupil: COLORS.night, edge: COLORS.yellow },
} as const satisfies Record<string, Colors>;

export function roll(k: number): number {
  const u = clamp(k, 0, 1);
  return u < 0.5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2;
}

export function brake(k: number): number {
  return 1 - (1 - clamp(k, 0, 1)) ** 4;
}

export function between(a: Pose, b: Pose, eyes: number, head = eyes): Pose {
  const y = (u: number, v: number): number => mix(u, v, eyes);
  const t = (u: number, v: number): number => mix(u, v, head);
  return {
    x: y(a.x, b.x),
    y: y(a.y, b.y),
    open: [y(a.open[0], b.open[0]), y(a.open[1], b.open[1])],
    cheek: [y(a.cheek[0], b.cheek[0]), y(a.cheek[1], b.cheek[1])],
    slope: y(a.slope, b.slope),
    converge: y(a.converge, b.converge),
    tilt: t(a.tilt, b.tilt),
    swing: t(a.swing, b.swing),
    turn: t(a.turn, b.turn),
    stretch: t(a.stretch, b.stretch),
    stem: t(a.stem, b.stem),
  };
}

export function blink(t: number): number {
  if (t <= 0 || t >= BLINK) {
    return 1;
  }
  return t < 110 ? 1 - roll(t / 70) : roll((t - 110) / 130);
}
export const BLINK = 240;

const TIMES = [4800, 11_900, 12_220, 19_600];
const CYCLE = 26_000;
export function idle(t: number): number {
  return TIMES.reduce((k, time) => k * blink((t % CYCLE) - time), 1);
}

export function sway(t: number, force = 17): number {
  const fade = 1 - roll((t - 300) / 800);
  return t <= 0 ? 0 : force * Math.sin((2 * Math.PI * t) / 760) * Math.exp(-t / 520) * fade;
}

const bump = (t: number, start: number, duration: number): number =>
  Math.sin(Math.PI * clamp((t - start) / duration, 0, 1));

const close = (p: Pose, k: Pair): Pose => ({ ...p, open: [p.open[0] * k[0], p.open[1] * k[1]] });

export const REST = {
  sleeping: 700,
  listening: CYCLE,
  hearing: 320,
  understood: 800,
  working: Infinity,
  thinking: Infinity,
  asking: 260,
  approved: 520,
  arrived: 1300,
  blocked: 520,
  braking: 1170,
  pardon: 420,
} as const satisfies Record<Expression, number>;

export interface Scene {
  before?: Pose;
  hand?: Pose;
}

export function animate(name: Expression, t: number, { before = NEUTRAL, hand }: Scene = {}): Pose {
  const goal = name === "working" && hand !== undefined ? hand : EXPRESSIONS[name];
  const toward = (p: Pose, eyes = 140, head = 300): Pose =>
    between(before, p, brake(t / eyes), brake((t - 40) / head));
  switch (name) {
    case "sleeping": {
      return between(before, goal, roll(t / 260), roll((t - 120) / 580));
    }
    case "listening": {
      return close(toward(goal), [idle(t), idle(t)]);
    }
    case "hearing": {
      return { ...toward(goal, 120, 260), stretch: 1 + 0.05 * bump(t, 0, 320) };
    }
    case "understood": {
      const wink = brake((t - 140) / 90) - roll((t - 400) / 160);
      const face = toward({ ...goal, open: [1.02, 1.02], cheek: [0, 0] }, 110, 260);
      const part = between(face, EXPRESSIONS.listening, brake((t - 480) / 160), roll((t - 480) / 320));
      return {
        ...part,
        open: [part.open[0], part.open[1] * (1 - wink)],
        cheek: [0.12 * wink, 0.9 * wink],
      };
    }
    case "working": {
      return toward(goal, 140, 320);
    }
    case "thinking": {
      const phase = t % 2400;
      const k = roll((phase - 900) / 300) - roll((phase - 2100) / 300);
      const lids = blink(phase - 940) * blink(phase - 2140);
      const spot = { ...goal, x: mix(goal.x, 0.6, k), tilt: mix(goal.tilt, 8, k), turn: mix(goal.turn, 0.25, k) };
      return close(toward(spot), [lids, lids]);
    }
    case "asking": {
      return { ...toward(goal, 120, 220), stem: 1 + 0.12 * bump(t, 0, 260) };
    }
    case "approved": {
      return {
        ...toward(goal, 120, 200),
        stretch: mix(1, goal.stretch, brake(t / 160)) - 0.16 * bump(t, 0, 160),
        stem: 1 - 0.3 * bump(t, 90, 360),
      };
    }
    case "arrived": {
      const k = brake(t / 110) - roll((t - 820) / 180);
      const reopen = between(goal, EXPRESSIONS.hearing, 1, roll((t - 820) / 420));
      const base = between(toward(goal, 110, 280), reopen, roll((t - 820) / 60), roll((t - 820) / 420));
      return { ...base, open: [1 - k, 1 - k], cheek: [k, k], stem: base.stem - 0.2 * bump(t, 60, 320) };
    }
    case "blocked": {
      return toward(goal, 200, 480);
    }
    case "braking": {
      const pose1 = toward({ ...goal, swing: 0, tilt: 0 }, 90, 260);
      return { ...pose1, swing: sway(t), tilt: pose1.tilt + sway(t - 70, 9) };
    }
    case "pardon": {
      return toward(goal, 160, 380);
    }
    default: {
      const unreachable: never = name;
      return unreachable;
    }
  }
}

export function still(name: Expression): Pose {
  return animate(name, Math.min(REST[name], name === "thinking" ? 600 : 1300));
}

export const HIDDEN = -1.95;
export const ENTER = 420;
export const EXIT = 340;

export function enter(t: number, goal: Pose = EXPRESSIONS.listening): Pose {
  const descend = mix(HIDDEN, 1, brake(t / 300)) + 0.16 * bump(t, 120, 300);
  const p = between({ ...NEUTRAL, open: [0, 0] }, goal, 1, brake((t - 120) / 300));
  return { ...close(p, [roll((t - 140) / 160), roll((t - 230) / 160)]), stem: descend };
}

export function wake(t: number, goal: Pose = EXPRESSIONS.listening): Pose {
  const p = between(EXPRESSIONS.sleeping, goal, 1, brake((t - 60) / 280));
  return close(p, [roll(t / 160), roll((t - 90) / 160)]);
}

export function leave(t: number, before: Pose = EXPRESSIONS.hearing): Pose {
  const k = 1 - roll(t / 110);
  return { ...close(before, [k, k]), stem: mix(before.stem, HIDDEN, clamp((t - 100) / 240, 0, 1) ** 3) };
}

export function towardHand(dx: number, dy: number): Pose {
  const far = Math.max(Math.hypot(dx, dy), 160);
  const x = dx / far;
  const y = Math.max(-0.75, dy / far);
  return { ...EXPRESSIONS.working, x: x * 0.9, y, turn: x * 0.5, tilt: x * 5 };
}

export function track(before: Pose, goal: Pose, dt: number): Pose {
  return between(before, goal, 1 - Math.exp(-dt / 60), 1 - Math.exp(-dt / 150));
}

export interface Frame {
  size?: number;
  width?: number;
  height?: number;
  colors?: Colors;
}

export function svg(p: Pose, { size = 200, width = size * 1.4, height = size, colors = ON.light }: Frame = {}): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${round(width)}" height="${round(height)}" viewBox="${round(-width / 2)} 0 ${round(width)} ${round(height)}" style="overflow:hidden" aria-hidden="true">${toPaths(p, size, colors)}</svg>`;
}

function pathTag(path: string, fill: string): string {
  return path === "" ? "" : `<path d="${path}" fill="${fill}"/>`;
}

export function toPaths(p: Pose, size = 200, colors: Colors = ON.light): string {
  const d = draw(p, size);
  const { edge } = colors;
  const outline =
    edge === undefined
      ? ""
      : `<path d="${d.mount}${d.body}" fill="${edge}" stroke="${edge}" stroke-width="${round(Math.max(3, size * 0.044))}" stroke-linejoin="round"/>`;
  return [
    outline,
    pathTag(d.mount, colors.body),
    pathTag(d.body, colors.body),
    pathTag(d.glass, colors.glass),
    pathTag(d.whites, colors.eye),
    pathTag(d.pupils, colors.pupil),
    pathTag(d.glints, colors.eye),
  ].join("");
}
