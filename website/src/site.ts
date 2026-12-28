// Données du site, en un seul endroit.
const REPO = "https://github.com/Yas246/Sillage";

export const SITE = {
  githubUrl: REPO,
  // Les fichiers réellement servis. Pas encore de fichier Linux : le jour où il
  // existe, sa case dans `Installer.astro` devient un lien.
  mac: { url: `${REPO}/releases/download/v0.4.9/ZeDriver-0.4.9-Mac.dmg` },
  // Le film de l'affiche, fait dans Motion Studio (« zedriver-demo-route »).
  film: { url: "/film.mp4", poster: "/film.jpg", captions: "/film.vtt" },
  // L'installeur Windows en ligne est encore l'ancien : dictée seulement.
  // Servi depuis Cloudflare R2 par worker/index.js.
  windows: { url: "/telecharger/Flash-STT-Setup-x64.exe" },
};
