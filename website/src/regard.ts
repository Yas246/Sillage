// Ce que fait le rétroviseur dans la page. Les poses et leur mouvement viennent de
// `mascotte.ts` ; ici, on dit seulement quand il joue laquelle.
import type { Expression, Pose } from "./mascotte";
import { anime, dessine, ENTREE, entre, entreDeux, EXPRESSIONS, freiner, REPOS, sort, SORTIE, suivre, versLaMain } from "./mascotte";

const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
const PARTS = ["attache", "corps", "verre", "blancs", "pupilles", "reflets"] as const;

interface Actor {
  /** Joue `frame` pendant `ms`, puis plus rien. */
  play: (frame: (t: number) => Pose, ms: number) => void;
  /** Passe à une expression, et s'arrête à `ms` si on ne veut pas la suite. */
  become: (name: Expression, ms?: number) => void;
  /** Tourne les yeux vers un élément de la page. */
  look: (target: Element) => void;
  toward: (target: Element) => Pose;
  /** Tout à fait hors de vue, ou là. */
  show: (visible: boolean) => void;
  /** Suit un point qui bouge, dans l'écran. */
  follow: (x: number, y: number) => void;
  now: () => Pose;
}

/** `tige` : la longueur de sa tige ici, quand ce n'est pas la sienne. */
function actor(name: string, first: Pose, tige = 1): Actor | undefined {
  const svg = document.querySelector<SVGSVGElement>(`.mascotte.${name}`);
  if (svg === null) {
    return undefined;
  }
  const paths = [...svg.querySelectorAll<SVGPathElement>("[data-parts]")].map((path) => ({
    path,
    parts: PARTS.filter((part) => path.dataset["parts"]?.split(" ").includes(part)),
  }));
  let current = first;
  let clock = 0;

  const paint = (pose: Pose): void => {
    current = pose;
    const drawing = dessine({ ...pose, tige: pose.tige * tige });
    for (const { path, parts } of paths) {
      path.setAttribute("d", parts.map((part) => drawing[part]).join(""));
    }
  };

  const play = (frame: (t: number) => Pose, ms: number): void => {
    cancelAnimationFrame(clock);
    // Sans animations, il change de pose d'un coup, comme une couleur.
    if (calm.matches || ms === 0) {
      paint(frame(ms));
      return;
    }
    let start: number | undefined;
    const tick = (time: number): void => {
      start ??= time;
      const t = Math.min(time - start, ms);
      paint(frame(t));
      if (t < ms) {
        clock = requestAnimationFrame(tick);
      }
    };
    clock = requestAnimationFrame(tick);
  };

  const towardPoint = (x: number, y: number): Pose => {
    const eyes = svg.getBoundingClientRect();
    return versLaMain(x - eyes.x - eyes.width / 2, y - eyes.y - eyes.height * 0.6);
  };

  const toward = (target: Element): Pose => {
    const { x, y, width, height } = target.getBoundingClientRect();
    return towardPoint(x + width / 2, y + height / 2);
  };

  let goal = first;
  const follow = (x: number, y: number): void => {
    goal = towardPoint(x, y);
    // Tant que la main bouge, on repart pour un peu ; elle s'arrête, il s'arrête.
    let last = 0;
    play((t) => {
      const next = suivre(current, goal, t - last);
      last = t;
      return next;
    }, 700);
  };

  return {
    play,
    toward,
    follow,
    show: (visible) => {
      svg.style.visibility = visible ? "" : "hidden";
    },
    now: () => current,
    become: (expression, ms = REPOS[expression]) => {
      const avant = current;
      play((t) => anime(expression, t, { avant }), ms);
    },
    look: (target) => {
      const avant = current;
      const main = toward(target);
      play((t) => anime("travaille", t, { avant, main }), 400);
    },
  };
}

/** Une seule fois, quand `target` est entré dans l'écran de la part voulue. */
function whenSeen(target: Element | null, share: number, then: () => void): void {
  if (target === null) {
    return;
  }
  const watch = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        watch.disconnect();
        then();
      }
    },
    { threshold: share },
  );
  watch.observe(target);
}

/** En haut : il suit la route qui naît, mot après mot, puis il regarde le film. */
export function guide(): void {
  const film = document.querySelector<HTMLElement>(".film");
  const button = document.querySelector(".affiche .prendre");
  const he = actor("guide", EXPRESSIONS.travaille, 0.3);
  if (he === undefined || film === null || button === null) {
    return;
  }
  const dashes = [...document.querySelectorAll(".trait--mot")].filter((dash) => dash.getClientRects().length > 0);
  // Il regarde où le prochain trait va se poser, juste avant qu'il se pose.
  const stops = [...dashes, film].map((target, i) => ({ pose: he.toward(target), at: 200 + i * 110 }));
  const first = he.now();
  he.play(
    (t) => stops.reduce((from, { pose, at }) => entreDeux(from, pose, freiner((t - at) / 160), freiner((t - at - 40) / 320)), first),
    stops.length * 110 + 600,
  );

  // Il ne te suit pas partout : le film est son travail, il y regarde ta main ; et le
  // bouton, quand tu le vises. Sinon, il garde les yeux sur le film.
  film.addEventListener("pointermove", (event) => {
    if (event.pointerType === "mouse") {
      he.follow(event.clientX, event.clientY);
    }
  });
  film.addEventListener("pointerleave", () => he.look(film));
  aimAndGo(he, [button], film);
}

/** Il regarde ce que tu vises. Tu cliques : « On y va », un clin d'œil. */
function aimAndGo(he: Actor, targets: Iterable<Element>, rest?: Element): void {
  const back = (): void => {
    if (rest === undefined) {
      he.become("entend");
    } else {
      he.look(rest);
    }
  };
  for (const target of targets) {
    const aim = (): void => he.look(target);
    target.addEventListener("pointerenter", aim);
    target.addEventListener("pointerleave", back);
    target.addEventListener("focus", aim);
    target.addEventListener("blur", back);
    target.addEventListener("click", () => he.become("compris"));
  }
}

/** À l'arrêt : il quitte la route des yeux et te regarde. Rien d'autre avant ta réponse. */
export function temoin(): void {
  const card = document.querySelector(".carte");
  const form = document.querySelector<HTMLFormElement>(".arret");
  const road = document.querySelector(".approche");
  const he = actor("temoin", EXPRESSIONS.demande);
  if (he === undefined || card === null || form === null || road === null) {
    return;
  }
  if (!calm.matches) {
    he.play(() => he.toward(road), 0);
  }
  let answered = false;
  whenSeen(card, 0.5, () => {
    if (!answered) {
      he.become("demande");
    }
  });
  let later = 0;
  form.addEventListener("change", () => {
    answered = true;
    clearTimeout(later);
    if (new FormData(form).get("accord") === "oui") {
      he.become("accord");
      later = window.setTimeout(() => he.become("arrive"), 1200);
    } else {
      he.become("freine");
    }
  });
  // Le bouton choisi disparaît : le clavier passe à celui qui le remplace.
  const again = form.querySelector("button");
  form.addEventListener("change", () => again?.focus({ preventScroll: true }));
  form.addEventListener("reset", () => {
    clearTimeout(later);
    he.become("demande");
    requestAnimationFrame(() => form.querySelector("input")?.focus({ preventScroll: true }));
  });
  // Ces choix ont l'air de boutons : la touche Entrée doit y répondre aussi.
  for (const choice of form.querySelectorAll("input")) {
    choice.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        choice.click();
      }
    });
  }
}

/** Le micro est fermé, ses yeux aussi. Il descend tout endormi quand celui de l'arrêt a
    quitté l'écran, et remonte si on y revient : il n'y en a jamais deux. */
export function dormeur(): void {
  const he = actor("dormeur", EXPRESSIONS.dort);
  const other = document.querySelector(".mascotte.temoin");
  if (he === undefined || other === null) {
    return;
  }
  let here = false;
  let later = 0;
  he.show(false);
  new IntersectionObserver((entries) => {
    const away = entries.every((entry) => !entry.isIntersecting && entry.boundingClientRect.top < 0);
    if (away === here) {
      return;
    }
    here = away;
    clearTimeout(later);
    if (calm.matches) {
      he.show(away);
    } else if (away) {
      he.show(true);
      he.play((t) => entre(t, EXPRESSIONS.dort), ENTREE);
    } else {
      he.play((t) => sort(t, EXPRESSIONS.dort), SORTIE);
      later = window.setTimeout(() => he.show(false), SORTIE);
    }
  }).observe(other);
}

/** On y est : un battement heureux, puis il te regarde choisir. */
export function content(): void {
  const he = actor("content", EXPRESSIONS.entend);
  if (he === undefined) {
    return;
  }
  whenSeen(document.querySelector(".mascotte.content"), 0.95, () => {
    he.become("arrive");
  });
  aimAndGo(he, document.querySelectorAll(".systemes a"));
}
