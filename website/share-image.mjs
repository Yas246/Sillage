import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import sharp from "sharp";
import { COLORS, outline } from "./src/brand.ts";
import { EXPRESSIONS, toPaths } from "./src/mascot.ts";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const { yellow, night } = COLORS;
const font = (name) => readFileSync(new URL(`./src/fonts/${name}.woff2`, import.meta.url)).toString("base64");

const TOP = 190;
const BOTTOM = TOP + 70;
const SLOPE = 0.55;
const edgeAt = (y) => 1168 - SLOPE * (y - TOP - 90);
const road = outline([
  [32, TOP, 20],
  [1168, TOP, 48],
  [1168, TOP + 90, 40],
  [edgeAt(700), 700, 0],
  [edgeAt(700) - 124, 700, 0],
  [edgeAt(BOTTOM) - 124, BOTTOM, 22],
  [32, BOTTOM, 20],
]);
const dash = (from, to) => `<path d="M${edgeAt(from) - 62} ${from}L${edgeAt(to) - 62} ${to}"/>`;

const words = "Dis-le, ton ordi le fait.".split(" ").map((word) => `<span>${word}<i></i></span>`).join(" ");
const page = `<!doctype html><meta charset="utf-8"><style>
@font-face { font-family: G; font-weight: 900; src: url(data:font/woff2;base64,${font("gabarito")}) }
@font-face { font-family: F; font-weight: 500 700; src: url(data:font/woff2;base64,${font("figtree")}) }
body { margin: 0; width: 1200px; height: 630px; overflow: hidden; background: ${yellow}; color: ${night}; position: relative }
svg { position: absolute; inset: 0 }
h1 { position: absolute; left: 52px; top: 46px; margin: 0; font: 900 109.5px/1 G; letter-spacing: -.01em; white-space: nowrap }
h1 span { position: relative; display: inline-block }
h1 i { position: absolute; left: 2px; right: 2px; top: ${TOP + 35 - 46 - 9}px; height: 18px; border-radius: 9px; background: ${yellow} }
div { position: absolute; left: 474px; top: 348px }
b { display: block; font: 900 74px/1 G }
p { margin: 14px 0 0; font: 600 33px/1.25 F }
</style>
<svg width="1200" height="630"><path d="${road}" fill="${night}"/>
<g stroke="${yellow}" stroke-width="26" stroke-linecap="round">${dash(322, 392)}${dash(460, 482)}${dash(550, 660)}</g>
<g transform="translate(246 ${BOTTOM - 2})">${toPaths(EXPRESSIONS.hearing, 340)}</g></svg>
<h1>${words}</h1><div><b>ZeDriver</b><p>Une app gratuite<br>pour ton ordinateur.</p></div>`;

const folder = mkdtempSync(join(tmpdir(), "partage-"));
const html = join(folder, "partage.html");
const shot = join(folder, "partage.png");
writeFileSync(html, page);
execFileSync(CHROME, ["--headless", "--hide-scrollbars", `--user-data-dir=${join(folder, "profile")}`, "--window-size=1200,630", `--screenshot=${shot}`, `file://${html}`], { stdio: "ignore" });
await sharp(shot).png({ compressionLevel: 9 }).toFile(new URL("./public/partage.png", import.meta.url).pathname);
rmSync(folder, { recursive: true, force: true });
