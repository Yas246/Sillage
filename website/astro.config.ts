import { defineConfig } from "astro/config";

// Site statique : Cloudflare sert le dossier `out/` tel quel.
export default defineConfig({
  // Adresse officielle, pour les aperçus de partage et les moteurs de recherche.
  site: "https://zedriver.zecreator.com",
  outDir: "./out",
});
