// Dessine l'image des liens partagés (`public/partage.png`, 1200 sur 630) avec la route,
// la mascotte et les polices du site. Elle se lit petite, dans une discussion : une
// phrase, lui, et ce que c'est. Il faut Chrome. À relancer après une retouche :
// node partage.mjs
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import sharp from "sharp";
import { COULEURS, contour } from "./src/marque.ts";
import { EXPRESSIONS, traces } from "./src/mascotte.ts";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const { jaune, nuit } = COULEURS;
const font = (name) => readFileSync(new URL(`./src/fonts/${name}.woff2`, import.meta.url)).toString("base64");

/** La barre du haut, puis la diagonale qui descend vers la gauche et sort de l'image. */
const HAUT = 190;
const BAS = HAUT + 70;
const PENTE = 0.55;
const droite = (y) => 1168 - PENTE * (y - HAUT - 90);
const road = contour([
  [32, HAUT, 20],
  [1168, HAUT, 48],
  [1168, HAUT + 90, 40],
  [droite(700), 700, 0],
  [droite(700) - 124, 700, 0],
  [droite(BAS) - 124, BAS, 22],
  [32, BAS, 20],
]);
/** Les traits de la diagonale : son milieu, d'une hauteur à une autre. */
const dash = (de, a) => `<path d="M${droite(de) - 62} ${de}L${droite(a) - 62} ${a}"/>`;

const words = "Dis-le, ton ordi le fait.".split(" ").map((word) => `<span>${word}<i></i></span>`).join(" ");
const page = `<!doctype html><meta charset="utf-8"><style>
@font-face { font-family: G; font-weight: 900; src: url(data:font/woff2;base64,${font("gabarito")}) }
@font-face { font-family: F; font-weight: 500 700; src: url(data:font/woff2;base64,${font("figtree")}) }
body { margin: 0; width: 1200px; height: 630px; overflow: hidden; background: ${jaune}; color: ${nuit}; position: relative }
svg { position: absolute; inset: 0 }
h1 { position: absolute; left: 52px; top: 46px; margin: 0; font: 900 109.5px/1 G; letter-spacing: -.01em; white-space: nowrap }
h1 span { position: relative; display: inline-block }
h1 i { position: absolute; left: 2px; right: 2px; top: ${HAUT + 35 - 46 - 9}px; height: 18px; border-radius: 9px; background: ${jaune} }
div { position: absolute; left: 474px; top: 348px }
b { display: block; font: 900 74px/1 G }
p { margin: 14px 0 0; font: 600 33px/1.25 F }
</style>
<svg width="1200" height="630"><path d="${road}" fill="${nuit}"/>
<g stroke="${jaune}" stroke-width="26" stroke-linecap="round">${dash(322, 392)}${dash(460, 482)}${dash(550, 660)}</g>
<g transform="translate(246 ${BAS - 2})">${traces(EXPRESSIONS.entend, 340)}</g></svg>
<h1>${words}</h1><div><b>ZeDriver</b><p>Une app gratuite<br>pour ton ordinateur.</p></div>`;

const folder = mkdtempSync(join(tmpdir(), "partage-"));
const html = join(folder, "partage.html");
const shot = join(folder, "partage.png");
writeFileSync(html, page);
execFileSync(CHROME, ["--headless", "--hide-scrollbars", `--user-data-dir=${join(folder, "profil")}`, "--window-size=1200,630", `--screenshot=${shot}`, `file://${html}`], { stdio: "ignore" });
await sharp(shot).png({ compressionLevel: 9 }).toFile(new URL("./public/partage.png", import.meta.url).pathname);
rmSync(folder, { recursive: true, force: true });
