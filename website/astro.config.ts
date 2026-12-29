import { defineConfig } from "astro/config";

export default defineConfig({
  build: { inlineStylesheets: "always" },
  site: "https://zedriver.zecreator.com",
  outDir: "./out",
  scopedStyleStrategy: "class",
});
