// La voix en points, comme dans la bande de l'app : une colonne par instant, haute
// quand on parle fort. L'unité est l'écart entre deux points.

export type Dot = readonly [x: number, y: number];

/** Moitié de la hauteur : une colonne va de 1 à 2 × REACH + 1 points. */
export const REACH = 4;

export function dots(levels: ReadonlyArray<number>): Array<Dot> {
  return levels.flatMap((level, x) => {
    const far = Math.round(Math.min(1, Math.max(0, level)) * REACH);
    return Array.from({ length: far * 2 + 1 }, (_, i): Dot => [x, i - far]);
  });
}

/** Des mots : des bosses séparées par un souffle, toujours les mêmes. */
export function speech(columns: number): Array<number> {
  return Array.from({ length: columns }, (_, x) => {
    const word = Math.abs(Math.sin(x * 0.31)) * (0.65 + 0.35 * Math.sin(x * 0.11 + 1));
    const grain = 0.8 + 0.2 * Math.sin(x * 2.3);
    return word * grain;
  });
}
