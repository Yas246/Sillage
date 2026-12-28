// La mascotte de ZeDriver : le rétroviseur. Il pend à un bord, il a deux yeux, et son
// regard dit la vérité sur ce que fait l'app. Tout le monde l'anime d'ici : la bande, le
// site, le film. Des nombres entrent, des chemins SVG sortent ; rien n'est gardé d'une
// image à l'autre. Les règles sont dans `IDENTITE.md`, « La mascotte ».

import { COULEURS } from "./marque.ts";

/** Une paire : son œil gauche à l'image, puis le droit. */
export type Paire = readonly [gauche: number, droite: number];

export interface Pose {
  /** Où il regarde, de -1 à 1 : vers la droite, vers le bas. */
  x: number;
  y: number;
  /** Paupières du haut : 0 fermé, 1 ouvert, 1,3 les yeux ronds. */
  ouvert: Paire;
  /** Paupières du bas, qui montent quand il est content : 0 au repos, 1 des yeux en arc. */
  joue: Paire;
  /** Pente des paupières, en degrés : plus, il s'excuse ; moins, il se concentre. */
  pente: number;
  /** Les deux pupilles se rapprochent : il te regarde, toi, et pas au loin. */
  serre: number;
  /** Il penche la tête sur sa rotule, en degrés. Plus : vers la droite. */
  penche: number;
  /** Il se balance au bout de sa tige, en degrés. */
  balance: number;
  /** Il tourne la tête, de -1 à 1. */
  tourne: number;
  /** 1 au repos ; plus, il s'étire vers le bas ; moins, il s'écrase. Le volume ne change pas. */
  etire: number;
  /** Longueur de tige : 1 au repos, 0 tout contre le bord, moins : rentré derrière lui. */
  tige: number;
}

export const NEUTRE: Pose = {
  x: 0,
  y: 0,
  ouvert: [0.92, 0.92],
  joue: [0, 0],
  pente: 0,
  serre: 0.2,
  penche: 0,
  balance: 0,
  tourne: 0,
  etire: 1,
  tige: 1,
};

const pose = (p: Partial<Pose>): Pose => ({ ...NEUTRE, ...p });

/** Les douze expressions, au point où elles se lisent le mieux. */
export const EXPRESSIONS = {
  /** Micro fermé, rien ne tourne. Rien ne bouge. */
  dort: pose({ ouvert: [0, 0], penche: -9, etire: 1.03 }),
  /** « On va où ? » : il attend ta voix, les yeux sur la ligne où tes mots vont se poser. */
  ecoute: pose({ x: 0.35, y: 0.6, ouvert: [0.9, 0.9], penche: 5 }),
  /** Tu parles : il te regarde. */
  entend: pose({ y: -0.05, ouvert: [1.08, 1.08], serre: 0.34, penche: -6 }),
  /** « On y va. » : un clin d'œil, une fois. */
  compris: pose({ ouvert: [1.02, 0], joue: [0.12, 0.9], serre: 0.3, penche: 9 }),
  /** Il agit : `versLaMain` remplace le regard. */
  travaille: pose({ x: 0.85, y: 0.35, ouvert: [0.84, 0.84], pente: -7, serre: 0, tourne: 0.45, penche: 3 }),
  /** Il cherche, sans main à l'écran. */
  reflechit: pose({ x: -0.6, y: -0.75, ouvert: [1, 0.86], serre: 0, penche: -11, tourne: -0.25 }),
  /** « Ton feu vert ? » : tourné vers toi, les yeux ronds, et plus rien ne bouge. */
  demande: pose({ y: 0.02, ouvert: [1.3, 1.3], serre: 0.36, etire: 1.04 }),
  /** Tu as dit oui. */
  accord: pose({ ouvert: [1.2, 1.2], joue: [0.48, 0.48], serre: 0.2, etire: 1.07, y: -0.3 }),
  /** « On y est. » */
  arrive: pose({ ouvert: [0, 0], joue: [1, 1], penche: 6, etire: 0.96 }),
  /** « Ça bloque. » : désolé, il regarde à côté. */
  bloque: pose({ x: -0.8, y: 0.45, ouvert: [0.78, 0.78], pente: 15, serre: 0, penche: 8, tourne: -0.3, etire: 0.97 }),
  /** « Je m'arrête. », « On n'y va pas. » : il freine, et la tige se balance une fois. */
  freine: pose({ ouvert: [1.22, 1.22], serre: 0.15, balance: 14, penche: 7, y: 0.1 }),
  /** « Pardon ? » : il penche la tête et tend l'œil. */
  pardon: pose({ ouvert: [1.2, 0.74], serre: 0.34, penche: 15, y: 0.12 }),
} as const satisfies Record<string, Pose>;

export type Expression = keyof typeof EXPRESSIONS;

export interface Dessin {
  /** Ce qui le tient : le pied collé au bord, la tige, la rotule. */
  attache: string;
  corps: string;
  /** Deux éclats de verre sur le miroir. Vide en petit. */
  verre: string;
  blancs: string;
  pupilles: string;
  reflets: string;
  /** Tout en un seul chemin, à remplir en `evenodd` : le corps, et les yeux découpés. */
  uni: string;
}

/** Ses mesures, pour un corps large de 200. L'origine est le point du bord où il pend. */
export const MESURES = {
  largeur: 200,
  /** Du bord jusqu'au haut du corps, tige à 1. */
  tige: 62,
  /** Du bord jusqu'en bas, tige à 1. */
  hauteur: 178,
} as const;

/** Sous cette largeur, il change de dessin : yeux plus gros, plus de rotule ni de verre. */
const PETIT = 56;

type Point = readonly [x: number, y: number];
type Trace = (x: number, y: number) => Point;

const net = (n: number): number => Math.round(n * 100) / 100;
const borne = (n: number, bas: number, haut: number): number => Math.min(haut, Math.max(bas, n));
const mele = (a: number, b: number, k: number): number => a + (b - a) * k;
const ecrit = ([x, y]: Point): string => `${net(x)} ${net(y)}`;

function angle(deg: number): Point {
  return [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180)];
}

/** Un chemin en courbes : un départ, puis des triplets de points. */
function courbes(trace: Trace, depart: Point, suite: ReadonlyArray<Point>): string {
  const points = suite.map(([x, y]) => ecrit(trace(x, y)));
  return `M${ecrit(trace(depart[0], depart[1]))}C${points.join(" ")}Z`;
}

function rond(trace: Trace, cx: number, cy: number, r: number): string {
  if (r <= 0) {
    return "";
  }
  const k = r * 0.5523;
  return courbes(trace, [cx + r, cy], [
    [cx + r, cy + k], [cx + k, cy + r], [cx, cy + r],
    [cx - k, cy + r], [cx - r, cy + k], [cx - r, cy],
    [cx - r, cy - k], [cx - k, cy - r], [cx, cy - r],
    [cx + k, cy - r], [cx + r, cy - k], [cx + r, cy],
  ]);
}

/** Le corps : un miroir plus large en haut, aux coins ronds, sans une seule droite dure. */
const CORPS: ReadonlyArray<Point> = [
  [62, 0], [84, 2], [94, 12],
  [102, 20], [102, 36], [98, 52],
  [94, 72], [90, 84], [82, 98],
  [74, 112], [56, 116], [0, 116],
  [-56, 116], [-74, 112], [-82, 98],
  [-90, 84], [-94, 72], [-98, 52],
  [-102, 36], [-102, 20], [-94, 12],
  [-84, 2], [-62, 0], [0, 0],
];

/** Le pied : une pastille collée au bord. */
const PIED: ReadonlyArray<Point> = [
  [-20, -1], [20, -1], [34, -1],
  [30, 9], [20, 13], [0, 13],
  [-20, 13], [-30, 9], [-34, -1],
];

interface Yeux {
  blanc: string;
  pupille: string;
  reflet: string;
}

/** Un disque, vu entre les deux paupières : colonne par colonne, de gauche à droite. */
function visible(
  trace: Trace,
  disque: { x: number; y: number; r: number },
  haut: (x: number) => number,
  bas: (x: number) => number,
): string {
  const N = 26;
  const dessus: Array<string> = [];
  const dessous: Array<string> = [];
  for (let i = 0; i <= N; i += 1) {
    const u = -Math.cos((Math.PI * i) / N);
    const x = disque.x + u * disque.r;
    const demi = Math.sqrt(Math.max(0, 1 - u * u)) * disque.r;
    const t = Math.max(disque.y - demi, haut(x));
    const b = Math.min(disque.y + demi, bas(x));
    if (t <= b) {
      dessus.push(ecrit(trace(x, t)));
      dessous.push(ecrit(trace(x, b)));
    }
  }
  return dessus.length < 3 ? "" : `M${[...dessus, ...dessous.toReversed()].join("L")}Z`;
}

function oeil(trace: Trace, p: Pose, cote: 0 | 1, petit: boolean): Yeux {
  const signe = cote === 0 ? -1 : 1;
  const ouvert = p.ouvert[cote];
  const joue = p.joue[cote];
  // L'œil du côté où il tourne la tête s'éloigne : il rétrécit un peu.
  const loin = 1 - 0.14 * Math.max(0, p.tourne * signe);
  const r = (petit ? 42 : 38) * (1 + Math.max(0, ouvert - 1) * 0.3) * loin;
  const cx = signe * (petit ? 46 : 43) + p.tourne * 13 + p.x * 3;
  const cy = 58 + p.y * 3;
  // Les paupières sont deux arcs qui se rejoignent aux coins de l'œil. Fermées, il
  // reste un trait courbe : vers le bas s'il dort, vers le haut s'il est content.
  const trait = petit ? 0.36 : 0.27;
  const reste = borne(ouvert, 0, 1);
  const creux = mele(mele(0.52, 1, Math.min(1, reste * 1.8)), -0.5, joue);
  const plafond = mele(trait - creux, 1, reste);
  const pente = signe * Math.tan((p.pente * Math.PI) / 180) * Math.min(1, reste * 2);
  const arc = (x: number): number => Math.sqrt(Math.max(0, 1 - ((x - cx) / r) ** 2)) * r;
  // Une joue qui monte pousse l'œil : on le redescend, sinon il se colle au front.
  const baisse = joue * mele(0.12, 0.34, Math.min(1, reste * 2.5)) * r;
  const bas = (x: number): number => cy + baisse + creux * arc(x);
  const haut = (x: number): number =>
    Math.min(Math.max(cy - arc(x), cy + baisse - plafond * arc(x) + (pente * (x - cx) * arc(x)) / r), bas(x) - trait * arc(x) * 0.5);
  const rp = r * (petit ? 0.6 : 0.57);
  const px = cx + (p.x - signe * p.serre) * (r - rp) * 0.94;
  const py = cy + p.y * (r - rp) * 0.94;
  const voit = reste > 0.16;
  const eclat = r * 0.17;
  const ex = px + rp * 0.34;
  const ey = py - rp * 0.36;
  const libre = voit && [ex - eclat, ex, ex + eclat].every((x) => ey - eclat > haut(x) && ey + eclat < bas(x));
  return {
    blanc: visible(trace, { x: cx, y: cy, r }, haut, bas),
    pupille: voit ? visible(trace, { x: px, y: py, r: rp }, haut, bas) : "",
    reflet: libre ? rond(trace, ex, ey, eclat) : "",
  };
}

/**
 * Il se dessine. `taille` est la largeur de son corps ; l'origine (0, 0) est le point du
 * bord où il pend, et il descend de `MESURES.hauteur / 200 * taille`.
 */
export function dessine(p: Pose, taille = 200): Dessin {
  const petit = taille < PETIT;
  const echelle = taille / MESURES.largeur;
  const long = MESURES.tige * p.tige;
  const [cb, sb] = angle(-p.balance);
  const [cp, sp] = angle(p.penche);
  const pend: Trace = (x, y) => [(x * cb - y * sb) * echelle, (x * sb + y * cb) * echelle];
  // Il rentre avec lui quand la tige passe derrière le bord.
  const pied: Trace = (x, y) => [x * echelle, (y + 14 * Math.min(0, p.tige)) * echelle];
  const large = (1 / Math.sqrt(p.etire)) * (1 - 0.07 * Math.abs(p.tourne));
  const tete: Trace = (x, y) => {
    const [u, v] = [x * large, y * p.etire];
    return pend(u * cp - v * sp, long + u * sp + v * cp);
  };
  const [g, d] = [oeil(tete, p, 0, petit), oeil(tete, p, 1, petit)];
  const e = petit ? 13 : 8;
  const tigeEnBas = Math.max(long + 10, -40);
  const bande = (a: number, b: number, l: number): string =>
    `M${ecrit(tete(a, 14))}L${ecrit(tete(a + l, 14))}L${ecrit(tete(b + l, 102))}L${ecrit(tete(b, 102))}Z`;
  const corps = courbes(tete, [0, 0], CORPS);
  const [blancs, pupilles, reflets] = [g.blanc + d.blanc, g.pupille + d.pupille, g.reflet + d.reflet];
  return {
    attache: [
      `M${[pend(-e, -40), pend(e, -40), pend(e, tigeEnBas), pend(-e, tigeEnBas)].map(ecrit).join("L")}Z`,
      petit ? "" : rond(tete, 0, -3, 17) + courbes(pied, [-34, -1], PIED),
    ].join(""),
    corps,
    verre: petit ? "" : bande(40, 10, 16) + bande(66, 36, 7),
    blancs,
    pupilles,
    reflets,
    uni: corps + blancs + pupilles + reflets,
  };
}

export interface Couleurs {
  corps: string;
  verre: string;
  oeil: string;
  pupille: string;
  /** Le contour, sur la nuit : sans lui il disparaît. */
  bord?: string;
}

/** Sur quoi il pend. Le corps reste nuit partout ; sur la nuit, un liseré jaune le détache. */
export const SUR = {
  clair: { corps: COULEURS.nuit, verre: "#20276a", oeil: COULEURS.blanc, pupille: COULEURS.nuit },
  nuit: { corps: COULEURS.nuit, verre: "#20276a", oeil: COULEURS.blanc, pupille: COULEURS.nuit, bord: COULEURS.jaune },
} as const satisfies Record<string, Couleurs>;

// ------------------------------------------------------------------ Le mouvement
//
// Une image ne dépend que de l'heure : `anime(nom, t)` rend la pose `t` millisecondes
// après l'entrée dans l'expression. Les yeux partent d'abord, la tête suit.

/** `cubic-bezier(0.65, 0, 0.35, 1)` : pour aller d'un endroit à l'autre. */
export function rouler(k: number): number {
  const u = borne(k, 0, 1);
  return u < 0.5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2;
}

/** `cubic-bezier(0.23, 1, 0.32, 1)`, à très peu près : pour arriver et se poser. */
export function freiner(k: number): number {
  return 1 - (1 - borne(k, 0, 1)) ** 4;
}

/** D'une pose à l'autre. `yeux` et `tete` vont de 0 à 1, chacun à son heure. */
export function entreDeux(a: Pose, b: Pose, yeux: number, tete = yeux): Pose {
  const y = (u: number, v: number): number => mele(u, v, yeux);
  const t = (u: number, v: number): number => mele(u, v, tete);
  return {
    x: y(a.x, b.x),
    y: y(a.y, b.y),
    ouvert: [y(a.ouvert[0], b.ouvert[0]), y(a.ouvert[1], b.ouvert[1])],
    joue: [y(a.joue[0], b.joue[0]), y(a.joue[1], b.joue[1])],
    pente: y(a.pente, b.pente),
    serre: y(a.serre, b.serre),
    penche: t(a.penche, b.penche),
    balance: t(a.balance, b.balance),
    tourne: t(a.tourne, b.tourne),
    etire: t(a.etire, b.etire),
    tige: t(a.tige, b.tige),
  };
}

/** Un battement : 70 ms pour fermer, 40 fermé, 130 pour rouvrir. 1 ouvert, 0 fermé. */
export function battement(t: number): number {
  if (t <= 0 || t >= BATTEMENT) {
    return 1;
  }
  return t < 110 ? 1 - rouler(t / 70) : rouler((t - 110) / 130);
}
export const BATTEMENT = 240;

/** Les battements de l'attente : quatre en 26 secondes, à des heures inégales. */
const HEURES = [4800, 11_900, 12_220, 19_600];
const TOUR = 26_000;
export function attente(t: number): number {
  return HEURES.reduce((k, heure) => k * battement((t % TOUR) - heure), 1);
}

/** Le coup de frein : la tige part en avant, revient, s'arrête. Une fois, 1 100 ms. */
export function balancement(t: number, force = 17): number {
  const reste = 1 - rouler((t - 300) / 800);
  return t <= 0 ? 0 : force * Math.sin((2 * Math.PI * t) / 760) * Math.exp(-t / 520) * reste;
}

/** Un ressort bref : 0, puis 1 à mi-chemin, puis 0. */
const bosse = (t: number, debut: number, duree: number): number =>
  Math.sin(Math.PI * borne((t - debut) / duree, 0, 1));

const ferme = (p: Pose, k: Paire): Pose => ({ ...p, ouvert: [p.ouvert[0] * k[0], p.ouvert[1] * k[1]] });

/** Quand plus rien ne bouge, en ms : passé cette heure, on ne redessine plus. */
export const REPOS = {
  dort: 700,
  /** Il ne fait plus que battre des paupières ; après 26 s sans un mot, plus rien. */
  ecoute: TOUR,
  entend: 320,
  compris: 800,
  /** Il suit sa main tant qu'elle bouge. */
  travaille: Infinity,
  reflechit: Infinity,
  demande: 260,
  accord: 520,
  arrive: 1300,
  bloque: 520,
  freine: 1170,
  pardon: 420,
} as const satisfies Record<Expression, number>;

export interface Scene {
  /** La pose qu'il quitte. */
  avant?: Pose;
  /** Où il regarde quand il travaille : `versLaMain(dx, dy)`. */
  main?: Pose;
}

/** La pose de l'expression `nom`, `t` ms après qu'elle a commencé. */
export function anime(nom: Expression, t: number, { avant = NEUTRE, main }: Scene = {}): Pose {
  const but = nom === "travaille" && main !== undefined ? main : EXPRESSIONS[nom];
  const vers = (p: Pose, yeux = 140, tete = 300): Pose =>
    entreDeux(avant, p, freiner(t / yeux), freiner((t - 40) / tete));
  switch (nom) {
    case "dort": {
      // Les yeux d'abord : le micro est déjà fermé. La tête tombe après.
      return entreDeux(avant, but, rouler(t / 260), rouler((t - 120) / 580));
    }
    case "ecoute": {
      return ferme(vers(but), [attente(t), attente(t)]);
    }
    case "entend": {
      return { ...vers(but, 120, 260), etire: 1 + 0.05 * bosse(t, 0, 320) };
    }
    case "compris": {
      // Il te regarde, cligne d'un œil, et repart vers la route.
      const clin = freiner((t - 140) / 90) - rouler((t - 400) / 160);
      const face = vers({ ...but, ouvert: [1.02, 1.02], joue: [0, 0] }, 110, 260);
      const part = entreDeux(face, EXPRESSIONS.ecoute, freiner((t - 480) / 160), rouler((t - 480) / 320));
      return {
        ...part,
        ouvert: [part.ouvert[0], part.ouvert[1] * (1 - clin)],
        joue: [0.12 * clin, 0.9 * clin],
      };
    }
    case "travaille": {
      return vers(but, 140, 320);
    }
    case "reflechit": {
      // D'un coin à l'autre : 900 ms posé, 300 ms pour changer, et il bat en chemin.
      const tour = t % 2400;
      const k = rouler((tour - 900) / 300) - rouler((tour - 2100) / 300);
      const bat = battement(tour - 940) * battement(tour - 2140);
      const ici = { ...but, x: mele(but.x, 0.6, k), penche: mele(but.penche, 8, k), tourne: mele(but.tourne, 0.25, k) };
      return ferme(vers(ici), [bat, bat]);
    }
    case "demande": {
      return { ...vers(but, 120, 220), tige: 1 + 0.12 * bosse(t, 0, 260) };
    }
    case "accord": {
      return {
        ...vers(but, 120, 200),
        etire: mele(1, but.etire, freiner(t / 160)) - 0.16 * bosse(t, 0, 160),
        tige: 1 - 0.3 * bosse(t, 90, 360),
      };
    }
    case "arrive": {
      // Un battement heureux : les yeux en arc, 700 ms, puis il te regarde.
      const k = freiner(t / 110) - rouler((t - 820) / 180);
      const rouvre = entreDeux(but, EXPRESSIONS.entend, 1, rouler((t - 820) / 420));
      const base = entreDeux(vers(but, 110, 280), rouvre, rouler((t - 820) / 60), rouler((t - 820) / 420));
      return { ...base, ouvert: [1 - k, 1 - k], joue: [k, k], tige: base.tige - 0.2 * bosse(t, 60, 320) };
    }
    case "bloque": {
      return vers(but, 200, 480);
    }
    case "freine": {
      const pose1 = vers({ ...but, balance: 0, penche: 0 }, 90, 260);
      return { ...pose1, balance: balancement(t), penche: pose1.penche + balancement(t - 70, 9) };
    }
    case "pardon": {
      return vers(but, 160, 380);
    }
    default: {
      const jamais: never = nom;
      return jamais;
    }
  }
}

/** La même, sans mouvement : pour « réduire les animations », et pour une image fixe. */
export function posee(nom: Expression): Pose {
  return anime(nom, Math.min(REPOS[nom], nom === "reflechit" ? 600 : 1300));
}

/** Rentré tout entier derrière son bord. */
export const CACHE = -1.95;
export const ENTREE = 420;
export const SORTIE = 340;

/** Il entre : il descend les yeux fermés, dépasse un peu, une fois, et les ouvre un par un. */
export function entre(t: number, but: Pose = EXPRESSIONS.ecoute): Pose {
  const descend = mele(CACHE, 1, freiner(t / 300)) + 0.16 * bosse(t, 120, 300);
  const p = entreDeux({ ...NEUTRE, ouvert: [0, 0] }, but, 1, freiner((t - 120) / 300));
  return { ...ferme(p, [rouler((t - 140) / 160), rouler((t - 230) / 160)]), tige: descend };
}

/** Il se réveille sans bouger de place : un œil, puis l'autre. 340 ms. */
export function reveil(t: number, but: Pose = EXPRESSIONS.ecoute): Pose {
  const p = entreDeux(EXPRESSIONS.dort, but, 1, freiner((t - 60) / 280));
  return ferme(p, [rouler(t / 160), rouler((t - 90) / 160)]);
}

/** Il part : les yeux se ferment, puis il remonte. La dernière chose qu'on voit est vraie. */
export function sort(t: number, avant: Pose = EXPRESSIONS.entend): Pose {
  const k = 1 - rouler(t / 110);
  return { ...ferme(avant, [k, k]), tige: mele(avant.tige, CACHE, borne((t - 100) / 240, 0, 1) ** 3) };
}

/** Il suit sa main : `dx` et `dy` vont de ses yeux au point qu'il touche, à l'écran. */
export function versLaMain(dx: number, dy: number): Pose {
  const loin = Math.max(Math.hypot(dx, dy), 160);
  const x = dx / loin;
  // Pas plus haut que -0,75 : au-delà, il lève les yeux au ciel.
  const y = Math.max(-0.75, dy / loin);
  return { ...EXPRESSIONS.travaille, x: x * 0.9, y, tourne: x * 0.5, penche: x * 5 };
}

/** Une image de plus vers `but`, `dt` ms après la précédente. Pour suivre ce qui bouge sans prévenir. */
export function suivre(avant: Pose, but: Pose, dt: number): Pose {
  return entreDeux(avant, but, 1 - Math.exp(-dt / 60), 1 - Math.exp(-dt / 150));
}

export interface Cadre {
  /** Largeur de son corps, et du dessin autour. */
  taille?: number;
  largeur?: number;
  hauteur?: number;
  couleurs?: Couleurs;
}

/** Un `<svg>` prêt à poser contre un bord : il pend au milieu du haut, coupé net là-haut. */
export function svg(p: Pose, { taille = 200, largeur = taille * 1.4, hauteur = taille, couleurs = SUR.clair }: Cadre = {}): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${net(largeur)}" height="${net(hauteur)}" viewBox="${net(-largeur / 2)} 0 ${net(largeur)} ${net(hauteur)}" style="overflow:hidden" aria-hidden="true">${traces(p, taille, couleurs)}</svg>`;
}

function un(chemin: string, fond: string): string {
  return chemin === "" ? "" : `<path d="${chemin}" fill="${fond}"/>`;
}

/** Les mêmes chemins, sans leur `<svg>` : à mettre dans un dessin plus grand. */
export function traces(p: Pose, taille = 200, couleurs: Couleurs = SUR.clair): string {
  const d = dessine(p, taille);
  const { bord } = couleurs;
  const contour =
    bord === undefined
      ? ""
      : `<path d="${d.attache}${d.corps}" fill="${bord}" stroke="${bord}" stroke-width="${net(Math.max(3, taille * 0.044))}" stroke-linejoin="round"/>`;
  return [
    contour,
    un(d.attache, couleurs.corps),
    un(d.corps, couleurs.corps),
    un(d.verre, couleurs.verre),
    un(d.blancs, couleurs.oeil),
    un(d.pupilles, couleurs.pupille),
    un(d.reflets, couleurs.oeil),
  ].join("");
}
