import cloudflare from "@cloudflare/oxlint-config";
import { defineConfig } from "oxlint";

export default defineConfig({
  ...cloudflare,
  ignorePatterns: [...(cloudflare.ignorePatterns ?? []), "out/**", ".astro/**"],
  overrides: [...(cloudflare.overrides ?? []), { files: ["**/*.astro"], globals: { Astro: "readonly" } }],
});
