// La marque de ZeDriver : un Z qui est une route, vue par celui qui conduit. Large
// à tes pieds, fine au loin. Tout ce qui la dessine part d'ici : les icônes
// (`icons.mjs`), la page, le film. Les règles sont dans `IDENTITE.md`.

export const COULEURS = {
  /** L'app elle-même, et ce qui est déjà parcouru. */
  jaune: "#ffc91f",
  /** La route : la bande, et l'encre sur le jaune. */
  nuit: "#161b4d",
  /** Les traits au sol, et les mots sur la nuit. */
  blanc: "#ffffff",
  /** L'arrêt, et rien d'autre : il attend ta réponse, ou il est bloqué. */
  corail: "#ff7a63",
  /** Ton feu vert, une demi-seconde. */
  vert: "#2fd08a",
  /** Ce qui n'est pas ZeDriver : ton écran, tes apps. */
  ciel: "#8ab6ff",
  /** Le micro est ouvert, dans la barre des menus seulement. */
  rouge: "#d92d3a",
  /** En pause, dans la barre des menus seulement. */
  gris: "#6b6f86",
} as const;

type Point = readonly [x: number, y: number];
type Coin = readonly [x: number, y: number, rayon: number];

/** Un contour droit dont chaque coin a son rayon. */
export function contour(coins: ReadonlyArray<Coin>): string {
  const parts = coins.map(([x, y, rayon], i) => {
    const avant = coins.at(i - 1) ?? [x, y, 0];
    const apres = coins[(i + 1) % coins.length] ?? [x, y, 0];
    const vers = ([px, py]: Coin) => {
      const long = Math.hypot(px - x, py - y) || 1;
      return { long, dir: [(px - x) / long, (py - y) / long] as const };
    };
    const a = vers(avant);
    const b = vers(apres);
    const angle = Math.acos(Math.min(1, Math.max(-1, a.dir[0] * b.dir[0] + a.dir[1] * b.dir[1])));
    const recul = Math.min(rayon / Math.tan(angle / 2), a.long / 2, b.long / 2);
    const vrai = net(recul * Math.tan(angle / 2));
    const sens = a.dir[0] * b.dir[1] - a.dir[1] * b.dir[0] < 0 ? 1 : 0;
    const debut = `${net(x + a.dir[0] * recul)} ${net(y + a.dir[1] * recul)}`;
    const fin = `${net(x + b.dir[0] * recul)} ${net(y + b.dir[1] * recul)}`;
    return `${i === 0 ? "M" : "L"}${debut}${vrai === 0 ? "" : `A${vrai} ${vrai} 0 0 ${sens} ${fin}`}`;
  });
  return `${parts.join("")}Z`;
}

function net(n: number): number {
  return Math.round(n * 10) / 10;
}

/** La route sur une grille de 512, qui finit en `fin` : 640 la fait sortir du cadre. */
export function route(fin: number): string {
  const bout = fin > 512 ? 0 : 14;
  return contour([
    [120, 104, 18],
    [400, 104, 32],
    [400, 168, 19],
    [276, 290, 16],
    [fin, 290, bout],
    [fin, 420, bout],
    [84, 420, 50],
    [84, 294, 35],
    [276, 160, 10],
    [120, 160, 18],
  ]);
}

/** Les trois traits au sol : « On va où ». De loin en près : départ, arrivée, épaisseur. */
export const SOL: ReadonlyArray<{ de: Point; a: Point; large: number }> = [
  { de: [306, 196], a: [240, 248], large: 20 },
  { de: [170, 355], a: [262, 355], large: 32 },
  { de: [366, 355], a: [548, 355], large: 32 },
];

/** À 16 et 32 px : tout tombe sur la grille de 16 (un pixel fait 32 unités). */
export const PETITE = {
  /** Seule sur sa tuile. */
  route: contour([
    [96, 96, 8],
    [384, 96, 20],
    [384, 172, 10],
    [262, 256, 4],
    [640, 256, 0],
    [640, 416, 0],
    [64, 416, 34],
    [64, 276, 20],
    [244, 160, 4],
    [96, 160, 8],
  ]),
  /** Plus étroite en haut : elle laisse la place du feu. */
  serree: contour([
    [64, 96, 8],
    [320, 96, 20],
    [320, 166, 10],
    [224, 256, 4],
    [640, 256, 0],
    [640, 416, 0],
    [64, 416, 34],
    [64, 276, 20],
    [186, 160, 4],
    [64, 160, 8],
  ]),
  /** Les traits au sol : x, y, largeur, hauteur. */
  sol: [
    [160, 320, 128, 32],
    [352, 320, 192, 32],
  ],
  /** Le feu allumé, dans le creux de la route. */
  feu: { x: 432, y: 176, rayon: 56 },
  /** Les deux barres de la pause, au même endroit. */
  pause: [
    [384, 96, 32, 128],
    [448, 96, 32, 128],
  ],
} as const;

/** À 24 px, la même sur sa propre grille : celle de 16 y tomberait entre deux pixels. */
const PX = 512 / 24;
export const MOYENNE = {
  route: contour([
    [5 * PX, 4 * PX, 6],
    [18 * PX, 4 * PX, 22],
    [18 * PX, 7.8 * PX, 10],
    [12.6 * PX, 12 * PX, 4],
    [30 * PX, 12 * PX, 0],
    [30 * PX, 20 * PX, 0],
    [3 * PX, 20 * PX, 34],
    [3 * PX, 12.9 * PX, 20],
    [11.6 * PX, 7 * PX, 4],
    [5 * PX, 7 * PX, 6],
  ]),
  sol: [
    [7 * PX, 15 * PX, 6 * PX, 2 * PX],
    [16 * PX, 15 * PX, 9 * PX, 2 * PX],
  ],
} as const;

/** Le nom, en Gabarito 900 (OFL), 1000 unités par cadratin, ligne de base à 0. */
export const NOM = {
  largeur: 3841,
  capitale: 681,
  z: "M379 -585 372 -505H39V-681H566V-558L221 -94L179 -176H570V0H32V-124Z",
  suite:
    "M857 9Q782 9 726 -22Q670 -53 639 -110Q608 -167 608 -245Q608 -320 639 -378.5Q670 -437 726 -470.5Q782 -504 857 -504Q935 -504 990.5 -468.5Q1046 -433 1076 -375Q1106 -317 1106 -248Q1106 -230 1105 -215Q1104 -200 1102 -192H736V-309H960L951 -279Q951 -318 928.5 -342Q906 -366 859 -366Q816 -366 790.5 -341.5Q765 -317 765 -275V-219Q765 -173 793.5 -149Q822 -125 872 -125Q910 -125 933.5 -139.5Q957 -154 973 -176L1090 -115Q1060 -59 998.5 -25Q937 9 857 9ZM1162 0V-681H1411Q1522 -681 1598.5 -640.5Q1675 -600 1715 -524Q1755 -448 1755 -341Q1755 -234 1715 -157.5Q1675 -81 1598 -40.5Q1521 0 1410 0ZM1343 -96 1264 -176H1396Q1452 -176 1490.5 -192.5Q1529 -209 1549.5 -245.5Q1570 -282 1570 -341Q1570 -400 1550 -436Q1530 -472 1491.5 -488.5Q1453 -505 1397 -505H1257L1343 -552ZM1944 -490 1992 -352V0H1811V-490ZM1947 -241 1921 -252V-396L1931 -408Q1944 -425 1967.5 -447.5Q1991 -470 2022 -487Q2053 -504 2087 -504Q2104 -504 2116.5 -501.5Q2129 -499 2137 -494V-329H2103Q2042 -329 2001.5 -308Q1961 -287 1947 -241ZM2378 0H2196V-490H2378ZM2185 -647Q2185 -694 2213 -722Q2241 -750 2287 -750Q2334 -750 2361.5 -722Q2389 -694 2389 -647Q2389 -602 2361.5 -574.5Q2334 -547 2287 -547Q2241 -547 2213 -574.5Q2185 -602 2185 -647ZM2950 -490 2781 0H2605L2426 -490H2607L2723 -124H2663L2774 -490ZM3193 9Q3118 9 3062 -22Q3006 -53 2975 -110Q2944 -167 2944 -245Q2944 -320 2975 -378.5Q3006 -437 3062 -470.5Q3118 -504 3193 -504Q3271 -504 3326.5 -468.5Q3382 -433 3412 -375Q3442 -317 3442 -248Q3442 -230 3441 -215Q3440 -200 3438 -192H3072V-309H3296L3287 -279Q3287 -318 3264.5 -342Q3242 -366 3195 -366Q3152 -366 3126.5 -341.5Q3101 -317 3101 -275V-219Q3101 -173 3129.5 -149Q3158 -125 3208 -125Q3246 -125 3269.5 -139.5Q3293 -154 3309 -176L3426 -115Q3396 -59 3334.5 -25Q3273 9 3193 9ZM3633 -490 3681 -352V0H3500V-490ZM3636 -241 3610 -252V-396L3620 -408Q3633 -425 3656.5 -447.5Q3680 -470 3711 -487Q3742 -504 3776 -504Q3793 -504 3805.5 -501.5Q3818 -499 3826 -494V-329H3792Q3731 -329 3690.5 -308Q3650 -287 3636 -241Z",
} as const;

/** La signature : la route du Z passe sous le nom et s'en va jusqu'en `fin`. */
export function signature(fin: number): string {
  return contour([
    [40, -691, 40],
    [590, -691, 70],
    [590, -560, 40],
    [300, 44, 34],
    [fin, 44, 0],
    [fin, 254, 0],
    [-30, 254, 96],
    [-30, 60, 70],
    [276, -561, 22],
    [40, -561, 40],
  ]);
}

export interface Trait {
  de: number;
  a: number;
}

/**
 * Ce que tu dis devient la route : un trait par mot, long comme le mot. Un mot d'une
 * lettre est un point. Les traits remplissent `largeur`, bouts ronds compris.
 */
export function traits(phrase: string, largeur: number, large = 4): Array<Trait> {
  const lettres = phrase
    .split(/\s+/u)
    .map((mot) => mot.replaceAll(/[^\p{L}\p{N}]/gu, "").length)
    .filter((n) => n > 0);
  // Trop de mots pour qu'on les distingue : deux voisins font un seul trait.
  while (lettres.length > 24) {
    for (let i = 0; i < lettres.length - 1; i += 1) {
      lettres.splice(i, 2, (lettres[i] ?? 0) + (lettres[i + 1] ?? 0));
    }
  }
  const vide = large * 2;
  // Un point vaut son épaisseur ; le reste de la place se partage selon les lettres.
  const plus = lettres.reduce((n, mot) => n + mot - 1, 0);
  const place = largeur - lettres.length * large - (lettres.length - 1) * vide;
  const pas = plus === 0 ? 0 : Math.max(0, place) / plus;
  let x = 0;
  return lettres.map((mot) => {
    const de = x;
    const a = de + large + (mot - 1) * pas;
    x = a + vide;
    return { de, a };
  });
}
