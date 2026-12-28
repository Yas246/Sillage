// Combien de personnes viennent, d'où, et combien téléchargent. Tout va chez Owlee,
// l'outil d'Alade, sans cookie. Rien ne part si le navigateur demande à ne pas être suivi.
import { SITE } from "./site";

declare global {
  interface Window {
    owleeEvent?: (name: string, data: Record<string, string>) => void;
  }
  interface Navigator {
    readonly globalPrivacyControl?: boolean;
  }
}

const accepte = (): boolean => navigator.doNotTrack !== "1" && navigator.globalPrivacyControl !== true;

/** « mac » ou « windows », si ce lien est un téléchargement. */
const systeme = (href: string | null): string | undefined => {
  if (href === SITE.mac.url) {
    return "mac";
  }
  return href === SITE.windows.url ? "windows" : undefined;
};

export const mesure = (): void => {
  const { id, domaine, script } = SITE.mesure;
  if (id === "" || location.hostname !== domaine || !accepte()) {
    return;
  }
  const outil = document.createElement("script");
  outil.src = script;
  outil.defer = true;
  Object.assign(outil.dataset, { site: id, domains: domaine, excludeSearch: "true", excludeHash: "true" });
  document.head.append(outil);

  for (const lien of document.querySelectorAll("a")) {
    const pour = systeme(lien.getAttribute("href"));
    if (pour !== undefined) {
      lien.addEventListener("click", () => window.owleeEvent?.("telechargement", { systeme: pour }));
    }
  }
};
