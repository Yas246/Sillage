// Données du site, en un seul endroit.
const REPO = "https://github.com/Yas246/Sillage";

export const SITE = {
  githubUrl: REPO,
  // Les fichiers réellement servis. Pas encore de fichier Linux : le jour où il
  // existe, sa case dans `Installer.astro` devient un lien.
  mac: { url: `${REPO}/releases/download/v0.4.9/ZeDriver-0.4.9-Mac.dmg` },
  // Le film de l'affiche, fait dans Motion Studio (« zedriver-demo-route »).
  // Le navigateur garde un film une heure : change `v` à chaque nouveau film.
  film: { url: "/film.mp4?v=2", poster: "/film.jpg?v=2", captions: "/film.vtt?v=2" },
  // Un dossier à extraire, puis `zedriver.exe`. L'ancien lien, vers Flash STT, y mène
  // aussi (worker/index.js).
  windows: { url: `${REPO}/releases/download/v0.4.9/ZeDriver-0.4.9-Windows.zip` },
  // Les visites, chez Owlee (metrics.devalade.me). Cette clé est publique.
  mesure: { id: "pub_3ypHTsAoB8LBI36gNzgB", domaine: "zedriver.zecreator.com", script: "https://metrics.devalade.me/data.js" },
};
