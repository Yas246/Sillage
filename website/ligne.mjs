// La diagonale de la page est une seule droite. Elle passe d'une partie à l'autre à des
// endroits qui dépendent de leur hauteur, donc du texte : ce script mesure la page
// construite, à 1440 de large, et écrit ces passages dans `index.astro`, la pente dans
// `trace.ts`. Il faut Chrome. Après avoir changé un texte ou une hauteur :
// npm run build && node ligne.mjs && npm run build
import { execFile } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { promisify } from "node:util";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const here = (path) => new URL(path, import.meta.url);

/** Où commence et finit ce qui touche la route, en pixels depuis le haut. */
const measure = `<script>addEventListener("load", async () => {
  await document.fonts.ready;
  const y = (q, bas) => { const r = document.querySelector(q).getBoundingClientRect(); return (bas ? r.bottom : r.top) + scrollY; };
  document.title = "mesures" + JSON.stringify({
    depart: y(".depart"), b1: y(".demandes"), b2: y(".accord"), b3: y(".approche", true) + 16,
    b3b: y(".repart") - 16, b4: y(".chez"), b5: y(".questions"), b6: y(".questions", true) - 70,
  }) + "fin";
});</script>`;

const server = createServer((request, response) => {
  const path = here(`./out${request.url === "/" ? "/index.html" : request.url}`);
  if (!existsSync(path)) {
    response.writeHead(404).end();
    return;
  }
  response.end(request.url === "/" ? readFileSync(path, "utf8").replace("</body>", `${measure}</body>`) : readFileSync(path));
});
await new Promise((resolve) => {
  server.listen(0, "127.0.0.1", resolve);
});
const { stdout } = await promisify(execFile)(
  CHROME,
  ["--headless", "--window-size=1440,900", "--hide-scrollbars", "--virtual-time-budget=4000", "--dump-dom", `http://127.0.0.1:${server.address().port}/`],
  { maxBuffer: 1e8 },
);
server.closeAllConnections();
server.close();
const y = JSON.parse(/mesures(\{.*?\})fin/u.exec(stdout)[1]);

// Elle part du virage du titre (large de 92) et arrive à 46 du bord (large de 190).
const LARGE = { haut: 92, bas: 190 };
const haut = y.depart + 140;
let pente = 0.3;
let x0 = 0;
for (let i = 0; i < 20; i += 1) {
  x0 = 1400 - pente * 45 - LARGE.haut;
  pente = (x0 - (46 + pente * 70)) / (y.b6 - haut);
}
const line = (key, n) => `    --${key}: calc(${Math.round(n * 10) / 10} / 1440 * 100cqw);\n`;
const lines = [["b0", haut], ...Object.entries(y).slice(1)].flatMap(([name, at]) => {
  const large = LARGE.haut + ((LARGE.bas - LARGE.haut) * (at - haut)) / (y.b6 - haut);
  return [line(name, x0 - pente * (at - haut)), line(name.replace("b", "w"), large)];
});

const change = (file, from, to) => {
  writeFileSync(here(file), readFileSync(here(file), "utf8").replace(from, to));
};
change("./src/pages/index.astro", / {4}--b0:[\s\S]*?--w6:.*\n/u, lines.join(""));
change("./src/trace.ts", /PENTE = [\d.]+/u, `PENTE = ${pente.toFixed(3)}`);
process.stdout.write(`pente ${pente.toFixed(3)}\n${lines.join("")}`);
