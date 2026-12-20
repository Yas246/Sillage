import { invoke } from "@tauri-apps/api/core";

export const ACCENTS: Record<string, { dark: string; light: string; label: string }> = {
  blue: { dark: "#60cdff", light: "#0067c0", label: "Bleu" },
  purple: { dark: "#b596ff", light: "#7141c8", label: "Violet" },
  green: { dark: "#6ccb5f", light: "#0f7b0f", label: "Vert" },
  orange: { dark: "#fcc66d", light: "#9d5d00", label: "Orange" },
  pink: { dark: "#ff99c8", light: "#c9367f", label: "Rose" },
};

export function appliquerApparence(theme: string, accent: string) {
  const root = document.documentElement;
  root.dataset.theme = theme || "system";
  const sombre =
    theme === "dark"
      ? true
      : theme === "light"
        ? false
        : !window.matchMedia("(prefers-color-scheme: light)").matches;
  const c = (ACCENTS[accent] || ACCENTS.blue)[sombre ? "dark" : "light"];
  root.style.setProperty("--accent", c);
  root.style.setProperty("--accent-soft", sombre ? c + "1f" : c + "1a");
}

export async function synchroniserThemeFenetre(theme: string, accent: string) {
  appliquerApparence(theme, accent);
  try {
    await invoke("set_window_theme", { theme });
  } catch {
    // aperçu hors Tauri éventuel
  }
}
