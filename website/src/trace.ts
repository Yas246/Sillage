import { contour, traits } from "./marque";

export interface Mot {
  de: number;
  a: number;
}

export function mots(phrase: string, haut: number, large: number, marge = large): Array<Mot> {
  const place = haut - marge * 2;
  return traits(phrase, place, large).map(({ de, a }) => ({
    de: arrondi((de + marge) / haut),
    a: arrondi((a + marge) / haut),
  }));
}

function arrondi(n: number): number {
  return Math.round(n * 1000) / 1000;
}

export const PENTE = 0.338;

export const DEPART = {
  large: 1440,
  barre: 73,
  fond: 140,
  d: depart({ bord: 1400, debut: 40, barre: 73, route: 92, fond: 140, pente: PENTE }),
};

export const DEPART_PETIT = {
  large: 390,
  barre: 36,
  fond: 70,
  d: depart({ bord: 381, debut: 9, barre: 36, route: 42, fond: 70, pente: 0 }),
};

interface Virage {
  bord: number;
  debut: number;
  barre: number;
  route: number;
  fond: number;
  pente: number;
}

function depart({ bord, debut, barre, route, fond, pente }: Virage): string {
  const r = barre / 56;
  const coude = barre * 1.3;
  const loin = bord - pente * (fond - coude);
  return contour([
    [debut, 0, 18 * r],
    [bord, 0, 32 * r],
    [bord, coude, pente === 0 ? 0 : 19 * r],
    [loin, fond, 0],
    [loin - route, fond, 0],
    [bord - route + pente * (coude - barre), barre, 14 * r],
    [debut, barre, 18 * r],
  ]);
}

export const TRAVERSEE = {
  large: 390,
  avant: {
    haut: 96,
    d: contour([
      [332, -1, 0],
      [380, -1, 0],
      [380, 14, 18],
      [312, 120, 0],
      [244, 120, 0],
      [332, 4, 22],
    ]),
  },
  apres: {
    haut: 132,
    d: contour([
      [130, -20, 0],
      [194, -20, 0],
      [65, 130, 22],
      [65, 133, 0],
      [12, 133, 0],
      [12, 114, 18],
    ]),
  },
};

interface Pied {
  large: number;
  bord: number;
  route: number;
  pente: number;
  haut: number;
  bas: number;
}

export function pied({ large, bord, route, pente, haut, bas }: Pied): string {
  const x = (y: number): number => bord - pente * y;
  const r = route / 130;
  return contour([
    [x(-haut), -haut, 0],
    [x(-haut) + route, -haut, 0],
    [x(0) + route, 0, 24 * r],
    [large + 2, 0, 0],
    [large + 2, bas, 0],
    [bord, bas, 0],
    [bord, 0, pente === 0 ? 0 : 60 * r],
  ]);
}
