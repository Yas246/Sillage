export const COLORS = {
  yellow: "#ffc91f",
  night: "#161b4d",
  white: "#ffffff",
  coral: "#ff7a63",
  green: "#2fd08a",
  sky: "#8ab6ff",
  red: "#d92d3a",
  grey: "#6b6f86",
} as const;

type Point = readonly [x: number, y: number];
type Corner = readonly [x: number, y: number, radius: number];

export function outline(corners: ReadonlyArray<Corner>): string {
  const parts = corners.map(([x, y, radius], i) => {
    const before = corners.at(i - 1) ?? [x, y, 0];
    const after = corners[(i + 1) % corners.length] ?? [x, y, 0];
    const toward = ([px, py]: Corner) => {
      const span = Math.hypot(px - x, py - y) || 1;
      return { span, dir: [(px - x) / span, (py - y) / span] as const };
    };
    const a = toward(before);
    const b = toward(after);
    const angle = Math.acos(Math.min(1, Math.max(-1, a.dir[0] * b.dir[0] + a.dir[1] * b.dir[1])));
    const setback = Math.min(radius / Math.tan(angle / 2), a.span / 2, b.span / 2);
    const actual = round(setback * Math.tan(angle / 2));
    const sweep = a.dir[0] * b.dir[1] - a.dir[1] * b.dir[0] < 0 ? 1 : 0;
    const start = `${round(x + a.dir[0] * setback)} ${round(y + a.dir[1] * setback)}`;
    const end = `${round(x + b.dir[0] * setback)} ${round(y + b.dir[1] * setback)}`;
    return `${i === 0 ? "M" : "L"}${start}${actual === 0 ? "" : `A${actual} ${actual} 0 0 ${sweep} ${end}`}`;
  });
  return `${parts.join("")}Z`;
}

function round(n: number): number {
  return Math.round(n * 10) / 10;
}

export function road(end: number): string {
  const tip = end > 512 ? 0 : 14;
  return outline([
    [120, 104, 18],
    [400, 104, 32],
    [400, 168, 19],
    [276, 290, 16],
    [end, 290, tip],
    [end, 420, tip],
    [84, 420, 50],
    [84, 294, 35],
    [276, 160, 10],
    [120, 160, 18],
  ]);
}

export const GROUND: ReadonlyArray<{ from: Point; to: Point; width: number }> = [
  { from: [306, 196], to: [240, 248], width: 20 },
  { from: [170, 355], to: [262, 355], width: 32 },
  { from: [366, 355], to: [548, 355], width: 32 },
];

export const NAME = {
  width: 3841,
  capHeight: 681,
  z: "M379 -585 372 -505H39V-681H566V-558L221 -94L179 -176H570V0H32V-124Z",
  rest:
    "M857 9Q782 9 726 -22Q670 -53 639 -110Q608 -167 608 -245Q608 -320 639 -378.5Q670 -437 726 -470.5Q782 -504 857 -504Q935 -504 990.5 -468.5Q1046 -433 1076 -375Q1106 -317 1106 -248Q1106 -230 1105 -215Q1104 -200 1102 -192H736V-309H960L951 -279Q951 -318 928.5 -342Q906 -366 859 -366Q816 -366 790.5 -341.5Q765 -317 765 -275V-219Q765 -173 793.5 -149Q822 -125 872 -125Q910 -125 933.5 -139.5Q957 -154 973 -176L1090 -115Q1060 -59 998.5 -25Q937 9 857 9ZM1162 0V-681H1411Q1522 -681 1598.5 -640.5Q1675 -600 1715 -524Q1755 -448 1755 -341Q1755 -234 1715 -157.5Q1675 -81 1598 -40.5Q1521 0 1410 0ZM1343 -96 1264 -176H1396Q1452 -176 1490.5 -192.5Q1529 -209 1549.5 -245.5Q1570 -282 1570 -341Q1570 -400 1550 -436Q1530 -472 1491.5 -488.5Q1453 -505 1397 -505H1257L1343 -552ZM1944 -490 1992 -352V0H1811V-490ZM1947 -241 1921 -252V-396L1931 -408Q1944 -425 1967.5 -447.5Q1991 -470 2022 -487Q2053 -504 2087 -504Q2104 -504 2116.5 -501.5Q2129 -499 2137 -494V-329H2103Q2042 -329 2001.5 -308Q1961 -287 1947 -241ZM2378 0H2196V-490H2378ZM2185 -647Q2185 -694 2213 -722Q2241 -750 2287 -750Q2334 -750 2361.5 -722Q2389 -694 2389 -647Q2389 -602 2361.5 -574.5Q2334 -547 2287 -547Q2241 -547 2213 -574.5Q2185 -602 2185 -647ZM2950 -490 2781 0H2605L2426 -490H2607L2723 -124H2663L2774 -490ZM3193 9Q3118 9 3062 -22Q3006 -53 2975 -110Q2944 -167 2944 -245Q2944 -320 2975 -378.5Q3006 -437 3062 -470.5Q3118 -504 3193 -504Q3271 -504 3326.5 -468.5Q3382 -433 3412 -375Q3442 -317 3442 -248Q3442 -230 3441 -215Q3440 -200 3438 -192H3072V-309H3296L3287 -279Q3287 -318 3264.5 -342Q3242 -366 3195 -366Q3152 -366 3126.5 -341.5Q3101 -317 3101 -275V-219Q3101 -173 3129.5 -149Q3158 -125 3208 -125Q3246 -125 3269.5 -139.5Q3293 -154 3309 -176L3426 -115Q3396 -59 3334.5 -25Q3273 9 3193 9ZM3633 -490 3681 -352V0H3500V-490ZM3636 -241 3610 -252V-396L3620 -408Q3633 -425 3656.5 -447.5Q3680 -470 3711 -487Q3742 -504 3776 -504Q3793 -504 3805.5 -501.5Q3818 -499 3826 -494V-329H3792Q3731 -329 3690.5 -308Q3650 -287 3636 -241Z",
} as const;

export function signature(end: number): string {
  return outline([
    [40, -691, 40],
    [590, -691, 70],
    [590, -560, 40],
    [300, 44, 34],
    [end, 44, 0],
    [end, 254, 0],
    [-30, 254, 96],
    [-30, 60, 70],
    [276, -561, 22],
    [40, -561, 40],
  ]);
}

export interface Dash {
  from: number;
  to: number;
}

export function toDashes(phrase: string, length: number, width = 4): Array<Dash> {
  const letters = phrase
    .split(/\s+/u)
    .map((word) => word.replaceAll(/[^\p{L}\p{N}]/gu, "").length)
    .filter((n) => n > 0);
  while (letters.length > 24) {
    for (let i = 0; i < letters.length - 1; i += 1) {
      letters.splice(i, 2, (letters[i] ?? 0) + (letters[i + 1] ?? 0));
    }
  }
  const gap = width * 2;
  const extra = letters.reduce((n, word) => n + word - 1, 0);
  const room = length - letters.length * width - (letters.length - 1) * gap;
  const step = extra === 0 ? 0 : Math.max(0, room) / extra;
  let x = 0;
  return letters.map((word) => {
    const from = x;
    const to = from + width + (word - 1) * step;
    x = to + gap;
    return { from, to };
  });
}
