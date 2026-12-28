import cloudflare from "@cloudflare/oxlint-config";
import { defineConfig } from "oxlint";

export default defineConfig({
  ...cloudflare,
  ignorePatterns: [...(cloudflare.ignorePatterns ?? []), "out/**", ".astro/**"],
  // `Astro` existe dans toute page .astro, sans import.
  overrides: [...(cloudflare.overrides ?? []), { files: ["**/*.astro"], globals: { Astro: "readonly" } }],
});
