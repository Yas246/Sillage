// On entre dans une demande : ses mots posent leurs traits, les traits s'allument,
// puis ils partent faire le résultat. Une fois, et la page est complète sans.
const ROULER = "cubic-bezier(0.65, 0, 0.35, 1)";
const FREINER = "cubic-bezier(0.23, 1, 0.32, 1)";
const WORD = 110;
const LIGHT = 40;
const TRIP = 420;

/** Une couleur de la page, prise dans ses variables. */
const color = (name: string): string => getComputedStyle(document.documentElement).getPropertyValue(name);

function play(row: HTMLElement): void {
  const dashes = [...row.querySelectorAll<HTMLElement>("[data-trait]")];
  const said = dashes.length * WORD + 160;
  const leave = said + dashes.length * LIGHT + 120;
  dashes.forEach((dash, i) => {
    dash.animate([{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0)" }], { duration: 160, delay: i * WORD, easing: FREINER, fill: "backwards" });
    dash.animate([{ backgroundSize: "0 100%" }, { backgroundSize: "100% 100%" }], { duration: 120, delay: said + i * LIGHT, fill: "backwards" });
  });
  const parts = [...row.querySelectorAll<HTMLElement>("[data-suite]")];
  const trips = parts.map((part) => {
    const from = dashes[Number(part.dataset["suite"])]?.getBoundingClientRect();
    const to = part.getBoundingClientRect();
    return { part, from, to };
  });
  trips.forEach(({ part, from, to }, i) => {
    if (from === undefined) {
      return;
    }
    const delay = leave + i * LIGHT;
    const start = `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})`;
    part.animate([{ visibility: "hidden" }, { visibility: "hidden" }], { duration: delay });
    part.animate(
      [
        { transform: start, background: color("--jaune") },
        { transform: "none", background: color("--jaune") },
      ],
      { duration: TRIP, delay, easing: ROULER },
    );
  });
  const there = leave + TRIP + parts.length * LIGHT;
  for (const text of row.querySelectorAll("[data-texte]")) {
    text.animate([{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0)" }], { duration: 320, delay: there - 120, easing: FREINER, fill: "backwards" });
  }
  // La luminosité baisse trait après trait, puis la fenêtre passe au sombre.
  const off = [...row.querySelectorAll(".eteint")].toReversed();
  off.forEach((mark, i) => {
    mark.animate([{ background: color("--jaune") }, { background: color("--jaune") }], { duration: there + 160 + i * 70 });
  });
  const dark = there + 160 + off.length * 70;
  const screen = row.querySelector(".fen--sombre");
  screen?.animate(
    [
      { background: color("--blanc"), color: color("--nuit") },
      { background: color("--nuit"), color: color("--blanc") },
    ],
    { duration: 240, delay: dark, easing: ROULER, fill: "backwards" },
  );
  row.querySelector(".bascule")?.animate([{ backgroundColor: color("--nuit-reste") }, { backgroundColor: color("--jaune") }], { duration: 240, delay: dark, fill: "backwards" });
  row
    .querySelector(".bascule")
    ?.animate([{ transform: "translateX(-1.3em)" }, { transform: "none" }], { duration: 240, delay: dark, easing: ROULER, fill: "backwards", pseudoElement: "::before" });
}

/** Chaque demande se joue une fois, quand on arrive dessus. */
export function demandes(): void {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }
  for (const row of document.querySelectorAll<HTMLElement>(".trajets > li")) {
    const seen = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          seen.disconnect();
          play(row);
        }
      },
      { rootMargin: "0px 0px -22% 0px", threshold: 0.6 },
    );
    seen.observe(row);
  }
}
