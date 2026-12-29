import { SITE } from "./site";

declare global {
  interface Window {
    owleeEvent?: (name: string, data: Record<string, string>) => void;
  }
  interface Navigator {
    readonly globalPrivacyControl?: boolean;
  }
}

const allowed = (): boolean => navigator.doNotTrack !== "1" && navigator.globalPrivacyControl !== true;

const systemOf = (href: string | null): string | undefined => {
  if (href === SITE.mac.url) {
    return "mac";
  }
  return href === SITE.windows.url ? "windows" : undefined;
};

export const trackVisits = (): void => {
  const { id, domain, script } = SITE.metrics;
  if (id === "" || location.hostname !== domain || !allowed()) {
    return;
  }
  const tracker = document.createElement("script");
  tracker.src = script;
  tracker.defer = true;
  Object.assign(tracker.dataset, { site: id, domains: domain, excludeSearch: "true", excludeHash: "true" });
  document.head.append(tracker);

  for (const link of document.querySelectorAll("a")) {
    const system = systemOf(link.getAttribute("href"));
    if (system !== undefined) {
      link.addEventListener("click", () => window.owleeEvent?.("telechargement", { systeme: system }));
    }
  }
};
