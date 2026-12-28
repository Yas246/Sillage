// La route de la page. Toute la page est le Z de ZeDriver : la barre du haut passe
// sous le titre, la diagonale traverse les parties, la barre du bas porte le
// téléchargement. Les parties ont une hauteur qui dépend du texte : la diagonale est
// donc découpée en CSS (`Route.astro`). Seuls les deux virages, de forme fixe, sont ici.
import { contour, traits } from "./marque";

export interface Mot {
  de: number;
  a: number;
}

/** Les mots d'une phrase le long d'un bout de route, de 0 à 1. `haut` : sa hauteur prévue,
    `marge` : ce qu'on laisse vide à chaque bout. */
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

/** De combien la route va vers la gauche quand elle descend de 1. */
export const PENTE = 0.338;

/** Le virage du titre, sur un écran large (1440 unités). La route y est épaisse de 73. */
export const DEPART = {
  large: 1440,
  barre: 73,
  fond: 140,
  d: depart({ bord: 1400, debut: 40, barre: 73, route: 92, fond: 140, pente: PENTE }),
};

/** Le même sur un téléphone (390 unités). */
export const DEPART_PETIT = {
  large: 390,
  barre: 36,
  fond: 70,
  d: depart({ bord: 381, debut: 9, barre: 36, route: 42, fond: 70, pente: 0 }),
};

interface Virage {
  /** Le bord droit et le début de la barre. */
  bord: number;
  debut: number;
  /** Son épaisseur, puis la largeur de la route qui descend. */
  barre: number;
  route: number;
  /** Où le dessin s'arrête, et la pente qu'il y a prise. */
  fond: number;
  pente: number;
}

/** Les mêmes coins que le haut de la marque, à la même proportion de la barre. */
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

/** À l'arrêt, sur un écran étroit : la route quitte la droite, passe sous la carte et
    ressort à gauche (390 unités). Le reste du temps, elle longe le texte. */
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
  /** La largeur du dessin et le bord gauche de la barre du bas. */
  large: number;
  bord: number;
  /** La largeur de la route qui arrive, et sa pente. */
  route: number;
  pente: number;
  /** De combien le dessin monte dans la partie du dessus, et descend dans la barre. */
  haut: number;
  bas: number;
}

/** L'arrivée : la diagonale entre dans la barre du bas, qui sort de la page à droite. */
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
