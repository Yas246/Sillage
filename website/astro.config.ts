import { defineConfig } from "astro/config";

// Site statique : Cloudflare sert le dossier `out/` tel quel.
export default defineConfig({
  // Le style voyage dans la page : juste après une mise en ligne, une partie des
  // serveurs a encore l'ancienne version, et la page s'affichait sans son style.
  build: { inlineStylesheets: "always" },
  // Adresse officielle, pour les aperçus de partage et les moteurs de recherche.
  site: "https://zedriver.zecreator.com",
  outDir: "./out",
  // Une classe par composant : plus court dans la page qu'un attribut.
  scopedStyleStrategy: "class",
});
