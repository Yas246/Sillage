import { outline, toDashes } from "./brand";

export interface Dash {
  from: number;
  to: number;
}

export function roadDashes(phrase: string, height: number, width: number, margin = width): Array<Dash> {
  const room = height - margin * 2;
  return toDashes(phrase, room, width).map(({ from, to }) => ({
    from: round((from + margin) / height),
    to: round((to + margin) / height),
  }));
}

function round(n: number): number {
  return Math.round(n * 1000) / 1000;
}

export const SLOPE = 0.338;

export const START = {
  width: 1440,
  bar: 73,
  bottom: 140,
  d: startPath({ edge: 1400, start: 40, bar: 73, road: 92, bottom: 140, slope: SLOPE }),
};

export const START_NARROW = {
  width: 390,
  bar: 36,
  bottom: 70,
  d: startPath({ edge: 381, start: 9, bar: 36, road: 42, bottom: 70, slope: 0 }),
};

interface Bend {
  edge: number;
  start: number;
  bar: number;
  road: number;
  bottom: number;
  slope: number;
}

function startPath({ edge, start, bar, road, bottom, slope }: Bend): string {
  const r = bar / 56;
  const elbow = bar * 1.3;
  const far = edge - slope * (bottom - elbow);
  return outline([
    [start, 0, 18 * r],
    [edge, 0, 32 * r],
    [edge, elbow, slope === 0 ? 0 : 19 * r],
    [far, bottom, 0],
    [far - road, bottom, 0],
    [edge - road + slope * (elbow - bar), bar, 14 * r],
    [start, bar, 18 * r],
  ]);
}

export const CROSSING = {
  width: 390,
  before: {
    height: 96,
    d: outline([
      [332, -1, 0],
      [380, -1, 0],
      [380, 14, 18],
      [312, 120, 0],
      [244, 120, 0],
      [332, 4, 22],
    ]),
  },
  after: {
    height: 132,
    d: outline([
      [130, -20, 0],
      [194, -20, 0],
      [65, 130, 22],
      [65, 133, 0],
      [12, 133, 0],
      [12, 114, 18],
    ]),
  },
};

interface Foot {
  width: number;
  edge: number;
  road: number;
  slope: number;
  height: number;
  depth: number;
}

export function foot({ width, edge, road, slope, height, depth }: Foot): string {
  const x = (y: number): number => edge - slope * y;
  const r = road / 130;
  return outline([
    [x(-height), -height, 0],
    [x(-height) + road, -height, 0],
    [x(0) + road, 0, 24 * r],
    [width + 2, 0, 0],
    [width + 2, depth, 0],
    [edge, depth, 0],
    [edge, 0, slope === 0 ? 0 : 60 * r],
  ]);
}
