// Le trait de la voix, tracé comme dans l'app (app/src/ui/stage.rs) : une syllabe
// forte fait un grand « l », une faible un petit « e ». `icons.mjs` s'en sert aussi.
// L'unité est la largeur d'une boucle.

export const LOOP = 0.86;
/** Hauteur de la boîte. Un grand « l » dépasse un peu. */
export const LOOP_BOX = 2.6;

type Point = readonly [x: number, y: number];

export function loopWidth(word: ReadonlyArray<number>): number {
  return LOOP * (word.length + 0.7);
}

/** Une boucle, la `at`-ième du mot. Tracée en grand, il lui faut plus de points. */
export function loopPoints(level: number, at: number, base: number, steps = 18): string {
  const points: Array<string> = [];
  const h = 0.95 + 1.95 * Math.min(1, Math.max(0, level));
  const wide = LOOP * 0.24 + h * 0.07;
  for (let k = 0; k < steps; k += 1) {
    const a = (k / steps) * Math.PI * 2;
    const y = (h * (1 - Math.cos(a))) / 2;
    const x = LOOP * (at + 0.25 + k / steps) + wide * Math.sin(a) + y * 0.1;
    points.push(`${x.toFixed(3)} ${(base - y).toFixed(3)}`);
  }
  return points.join("L");
}

export function loopPath(word: ReadonlyArray<number>, base = LOOP_BOX, steps?: number): string {
  const end = LOOP * (word.length + 0.25);
  return `M${[
    ...word.map((level, i) => loopPoints(level, i, base, steps)),
    `${end.toFixed(3)} ${base}`,
    `${(end + LOOP * 0.4).toFixed(3)} ${(base - 0.18).toFixed(3)}`,
  ].join("L")}`;
}

type Turn = {
  /** Où le tour commence, en tours : 0 en bas, vers la droite ; 0.5 en haut, vers la gauche. */
  from?: number;
  /** Combien de tours. */
  turns?: number;
  /** De combien le trait avance pendant le tour. */
  drift?: number;
  /** De combien il penche vers la droite, comme une écriture. */
  lean?: number;
  /** De combien le tour s'élargit : un cercle fait à la main ne se referme pas juste. */
  grow?: number;
};

/** Le trait qui entoure un bouton. Les points se collent à la suite d'un tracé. */
export function ringAround([cx, cy]: Point, [rx, ry]: Point, { from = 0, turns = 1, drift = 0, lean = 0, grow = 0 }: Turn = {}): string {
  const steps = Math.round(72 * turns);
  const points: Array<string> = [];
  for (let k = 0; k <= steps; k += 1) {
    const done = k / steps;
    const a = (from + done * turns) * Math.PI * 2;
    const wide = 1 + grow * done;
    const y = ry * wide * Math.cos(a);
    const x = cx + rx * wide * Math.sin(a) + drift * (done - 0.5) - lean * y;
    points.push(`${x.toFixed(1)} ${(cy + y).toFixed(1)}`);
  }
  return `L${points.join("L")}`;
}
