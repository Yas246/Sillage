const ROLL = "cubic-bezier(0.65, 0, 0.35, 1)";
const BRAKE = "cubic-bezier(0.23, 1, 0.32, 1)";
const WORD = 110;
const LIGHT = 40;
const TRIP = 420;

const color = (name: string): string => getComputedStyle(document.documentElement).getPropertyValue(name);

function play(row: HTMLElement): void {
  const dashes = [...row.querySelectorAll<HTMLElement>("[data-dash]")];
  const said = dashes.length * WORD + 160;
  const leave = said + dashes.length * LIGHT + 120;
  dashes.forEach((dash, i) => {
    dash.animate([{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0)" }], { duration: 160, delay: i * WORD, easing: BRAKE, fill: "backwards" });
    dash.animate([{ backgroundSize: "0 100%" }, { backgroundSize: "100% 100%" }], { duration: 120, delay: said + i * LIGHT, fill: "backwards" });
  });
  const parts = [...row.querySelectorAll<HTMLElement>("[data-from]")];
  const trips = parts.map((part) => {
    const from = dashes[Number(part.dataset["from"])]?.getBoundingClientRect();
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
        { transform: start, background: color("--yellow") },
        { transform: "none", background: color("--yellow") },
      ],
      { duration: TRIP, delay, easing: ROLL },
    );
  });
  const there = leave + TRIP + parts.length * LIGHT;
  for (const text of row.querySelectorAll("[data-text]")) {
    text.animate([{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0)" }], { duration: 320, delay: there - 120, easing: BRAKE, fill: "backwards" });
  }
  const off = [...row.querySelectorAll(".off")].toReversed();
  off.forEach((mark, i) => {
    mark.animate([{ background: color("--yellow") }, { background: color("--yellow") }], { duration: there + 160 + i * 70 });
  });
  const dark = there + 160 + off.length * 70;
  const screen = row.querySelector(".window--dark");
  screen?.animate(
    [
      { background: color("--white"), color: color("--night") },
      { background: color("--night"), color: color("--white") },
    ],
    { duration: 240, delay: dark, easing: ROLL, fill: "backwards" },
  );
  row.querySelector(".toggle")?.animate([{ backgroundColor: color("--night-ahead") }, { backgroundColor: color("--yellow") }], { duration: 240, delay: dark, fill: "backwards" });
  row
    .querySelector(".toggle")
    ?.animate([{ transform: "translateX(-1.3em)" }, { transform: "none" }], { duration: 240, delay: dark, easing: ROLL, fill: "backwards", pseudoElement: "::before" });
}

export function requests(): void {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }
  for (const row of document.querySelectorAll<HTMLElement>(".trips > li")) {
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
