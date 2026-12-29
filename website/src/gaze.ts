import type { Expression, Pose } from "./mascot";
import { animate, draw, ENTER, enter, between, EXPRESSIONS, brake, REST, leave, EXIT, track, towardHand } from "./mascot";

const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
const PARTS = ["mount", "body", "glass", "whites", "pupils", "glints"] as const;

interface Actor {
  play: (frame: (t: number) => Pose, ms: number) => void;
  become: (name: Expression, ms?: number) => void;
  look: (target: Element) => void;
  toward: (target: Element) => Pose;
  show: (visible: boolean) => void;
  follow: (x: number, y: number) => void;
  now: () => Pose;
}

function actor(name: string, first: Pose, stem = 1): Actor | undefined {
  const svg = document.querySelector<SVGSVGElement>(`.mascot.${name}`);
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
    const drawing = draw({ ...pose, stem: pose.stem * stem });
    for (const { path, parts } of paths) {
      path.setAttribute("d", parts.map((part) => drawing[part]).join(""));
    }
  };

  const play = (frame: (t: number) => Pose, ms: number): void => {
    cancelAnimationFrame(clock);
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
    return towardHand(x - eyes.x - eyes.width / 2, y - eyes.y - eyes.height * 0.6);
  };

  const toward = (target: Element): Pose => {
    const { x, y, width, height } = target.getBoundingClientRect();
    return towardPoint(x + width / 2, y + height / 2);
  };

  let goal = first;
  const follow = (x: number, y: number): void => {
    goal = towardPoint(x, y);
    let last = 0;
    play((t) => {
      const next = track(current, goal, t - last);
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
    become: (expression, ms = REST[expression]) => {
      const before = current;
      play((t) => animate(expression, t, { before }), ms);
    },
    look: (target) => {
      const before = current;
      const hand = toward(target);
      play((t) => animate("working", t, { before, hand }), 400);
    },
  };
}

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

export function guide(): void {
  const film = document.querySelector<HTMLElement>(".film");
  const button = document.querySelector(".hero .download");
  const he = actor("guide", EXPRESSIONS.working, 0.3);
  if (he === undefined || film === null || button === null) {
    return;
  }
  const dashes = [...document.querySelectorAll(".dash--word")].filter((dash) => dash.getClientRects().length > 0);
  const stops = [...dashes, film].map((target, i) => ({ pose: he.toward(target), at: 200 + i * 110 }));
  const first = he.now();
  he.play(
    (t) => stops.reduce((from, { pose, at }) => between(from, pose, brake((t - at) / 160), brake((t - at - 40) / 320)), first),
    stops.length * 110 + 600,
  );

  film.addEventListener("pointermove", (event) => {
    if (event.pointerType === "mouse") {
      he.follow(event.clientX, event.clientY);
    }
  });
  film.addEventListener("pointerleave", () => he.look(film));
  aimAndGo(he, [button], film);
}

function aimAndGo(he: Actor, targets: Iterable<Element>, rest?: Element): void {
  const back = (): void => {
    if (rest === undefined) {
      he.become("hearing");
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
    target.addEventListener("click", () => he.become("understood"));
  }
}

export function witness(): void {
  const card = document.querySelector(".card");
  const form = document.querySelector<HTMLFormElement>(".stop-form");
  const road = document.querySelector(".approach");
  const he = actor("witness", EXPRESSIONS.asking);
  if (he === undefined || card === null || form === null || road === null) {
    return;
  }
  if (!calm.matches) {
    he.play(() => he.toward(road), 0);
  }
  let answered = false;
  whenSeen(card, 0.5, () => {
    if (!answered) {
      he.become("asking");
    }
  });
  let later = 0;
  form.addEventListener("change", () => {
    answered = true;
    clearTimeout(later);
    if (new FormData(form).get("approval") === "yes") {
      he.become("approved");
      later = window.setTimeout(() => he.become("arrived"), 1200);
    } else {
      he.become("braking");
    }
  });
  const again = form.querySelector("button");
  form.addEventListener("change", () => again?.focus({ preventScroll: true }));
  form.addEventListener("reset", () => {
    clearTimeout(later);
    he.become("asking");
    requestAnimationFrame(() => form.querySelector("input")?.focus({ preventScroll: true }));
  });
  for (const choice of form.querySelectorAll("input")) {
    choice.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        choice.click();
      }
    });
  }
}

export function sleeper(): void {
  const he = actor("sleeper", EXPRESSIONS.sleeping);
  const other = document.querySelector(".mascot.witness");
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
      he.play((t) => enter(t, EXPRESSIONS.sleeping), ENTER);
    } else {
      he.play((t) => leave(t, EXPRESSIONS.sleeping), EXIT);
      later = window.setTimeout(() => he.show(false), EXIT);
    }
  }).observe(other);
}

export function happy(): void {
  const he = actor("happy", EXPRESSIONS.hearing);
  if (he === undefined) {
    return;
  }
  whenSeen(document.querySelector(".mascot.happy"), 0.95, () => {
    he.become("arrived");
  });
  aimAndGo(he, document.querySelectorAll(".systems a"));
}
