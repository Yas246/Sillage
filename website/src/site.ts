// Données du site, en un seul endroit.
const REPO = "https://github.com/Yas246/Sillage";

export const SITE = {
  githubUrl: REPO,
  // Les fichiers réellement servis. Pas encore de fichier Linux : le jour où il
  // existe, sa case dans `Installer.astro` devient un lien.
  mac: { url: `${REPO}/releases/download/v0.4.8/ZeDriver-0.4.8-Mac.dmg` },
  // L'installeur Windows en ligne est encore l'ancien : dictée seulement.
  // Servi depuis Cloudflare R2 par worker/index.js.
  windows: { url: "/telecharger/Flash-STT-Setup-x64.exe" },
};
