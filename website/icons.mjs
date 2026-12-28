// Dessine l'icône de l'app, celles de la zone de notification, le logo du site et
// les fichiers de la marque, à partir de `src/marque.ts` et de `src/mascotte.ts`. À
// relancer après une retouche : node icons.mjs
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import sharp from "sharp";
import { EXPRESSIONS, traces } from "./src/mascotte.ts";
import { COULEURS, MOYENNE, NOM, PETITE, route, signature, SOL, traits } from "./src/marque.ts";

const APP = new URL("../blood/app/assets/icons/", import.meta.url).pathname;
const SITE = new URL("./public/", import.meta.url).pathname;
const { jaune, nuit, blanc, rouge, gris } = COULEURS;

const svg = (box, inner) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}">\n  ${inner}\n</svg>\n`;
const bar = ([x, y, w, h]) => `<path d="M${x} ${y}h${w}v${h}h${-w}Z"/>`;
const sol = SOL.map(({ de, a, large }) => `<path d="M${de.join(" ")}L${a.join(" ")}" stroke-width="${large}"/>`).join("");

/** La route sur sa tuile. Elle sort du cadre à droite : on est déjà dessus. */
function tile(inner, fond) {
  return svg(
    "0 0 512 512",
    `<clipPath id="tuile"><rect width="512" height="512" rx="112"/></clipPath>
  <g clip-path="url(#tuile)">
    <rect width="512" height="512" fill="${fond}"/>
    ${inner}
  </g>`,
  );
}

const big = tile(`<path d="${route(640)}" fill="${nuit}"/>\n    <g stroke="${blanc}" stroke-linecap="round">${sol}</g>`, jaune);
const lines = (from, color) => `<g fill="${color}">${from.sol.map(bar).join("")}</g>`;
const simple = (from) => tile(`<path d="${from.route}" fill="${nuit}"/>${lines(from, blanc)}`, jaune);
const small = simple(PETITE);

/** Un trait au sol en contour fermé, pour le découper dans la route. */
function hole({ de, a, large }) {
  const r = large / 2;
  const long = Math.hypot(a[0] - de[0], a[1] - de[1]);
  const nx = (-(a[1] - de[1]) / long) * r;
  const ny = ((a[0] - de[0]) / long) * r;
  const p = ([x, y], k) => `${(x + nx * k).toFixed(1)} ${(y + ny * k).toFixed(1)}`;
  return `M${p(de, 1)}A${r} ${r} 0 0 1 ${p(de, -1)}L${p(a, -1)}A${r} ${r} 0 0 1 ${p(a, 1)}Z`;
}

/** Sans tuile, la route s'arrête net et son dernier trait raccourcit. */
const END = 452;
const lone = SOL.map((t) => (t.a[0] > 512 ? { ...t, a: [END - 46, t.a[1]] } : t));
const BOX = `84 104 ${END - 84} 316`;
const name = NOM.z + NOM.suite;
const under = traits("On va où", 3650, 44)
  .map(({ de, a }) => `<path d="M${142 + de} 149H${98 + a}"/>`)
  .join("");
const brand = {
  icone: big,
  "icone-petite": small,
  marque: svg(
    BOX,
    `<path d="${route(END)}" fill="${nuit}"/>\n  <g stroke="${blanc}" stroke-linecap="round">${lone
      .map(({ de, a, large }) => `<path d="M${de.join(" ")}L${a.join(" ")}" stroke-width="${large}"/>`)
      .join("")}</g>`,
  ),
  "marque-une-couleur": svg(BOX, `<path fill="currentColor" fill-rule="evenodd" d="${route(END)}${lone.map(hole).join("")}"/>`),
  nom: svg(`32 -750 3794 760`, `<path fill="${nuit}" d="${name}"/>`),
  signature: svg(
    `-30 -760 4060 1014`,
    `<path fill="${nuit}" d="${signature(4030)}"/>\n  <path fill="${nuit}" transform="translate(60)" d="${NOM.suite}"/>\n  <g stroke="${blanc}" stroke-width="44" stroke-linecap="round">${under}</g>`,
  ),
};

const png = (art, size) => sharp(Buffer.from(art), { density: 300 }).resize(size, size).png().toBuffer();

/** Un .ico est une table suivie des PNG. */
function ico(images) {
  const head = Buffer.alloc(6 + images.length * 16);
  head.writeUInt16LE(1, 2);
  head.writeUInt16LE(images.length, 4);
  let at = head.length;
  images.forEach(({ size, data }, i) => {
    const e = 6 + i * 16;
    head.writeUInt8(size % 256, e);
    head.writeUInt8(size % 256, e + 1);
    head.writeUInt16LE(1, e + 4);
    head.writeUInt16LE(32, e + 6);
    head.writeUInt32LE(data.length, e + 8);
    head.writeUInt32LE(at, e + 12);
    at += data.length;
  });
  return Buffer.concat([head, ...images.map((i) => i.data)]);
}

const drawn = (size) => (size === 24 ? simple(MOYENNE) : size <= 32 ? small : big);
const art = (size) => png(drawn(size), size);

mkdirSync(`${SITE}marque`, { recursive: true });
for (const [file, drawing] of Object.entries(brand)) {
  writeFileSync(`${SITE}marque/${file}.svg`, drawing);
}
writeFileSync(`${SITE}mark.svg`, big);
writeFileSync(`${SITE}logo.png`, await art(256));
const sizes = await Promise.all([16, 24, 32, 48, 64, 128, 256].map(async (size) => ({ size, data: await art(size) })));
writeFileSync(`${APP}icon.ico`, ico(sizes));
writeFileSync(`${SITE}favicon.ico`, ico(sizes.slice(0, 4)));

// À côté de l'heure, c'est la mascotte : ses yeux disent si le micro est ouvert. La
// couleur change aussi, et la pause garde ses deux barres.
const face = { ...EXPRESSIONS.entend, penche: 0, x: 0.1, tige: 0.95 };
const asleep = { ...EXPRESSIONS.dort, penche: 0, etire: 1, tige: 0.95 };
const hung = (pose, fond, more = "") =>
  tile(`<g transform="translate(256 -16) scale(16)">${traces(pose, 29.4)}</g>${more}`, fond);
const bars = [352, 410].map((x) => `<rect x="${x}" y="35" width="32" height="77" rx="13" fill="${blanc}"/>`).join("");
const tray = {
  normal: hung(asleep, jaune),
  rec: hung(face, rouge),
  pause: hung(asleep, gris, bars),
};
for (const [state, drawing] of Object.entries(tray)) {
  writeFileSync(`${APP}tray-${state}.png`, await png(drawing, 64));
}

/** Sur Mac, une icône laisse une marge (100 points sur 1024) : pleine, elle paraît
 *  plus grosse que ses voisines jusqu'à macOS 15. macOS 26 affiche les deux pareil. */
async function mac(size) {
  const edge = Math.floor((size * 100) / 1024);
  const background = { r: 0, g: 0, b: 0, alpha: 0 };
  const inner = size - edge * 2;
  const drawing = await png(drawn(size), inner);
  return sharp(drawing).extend({ top: edge, bottom: edge, left: edge, right: edge, background }).png().toBuffer();
}

if (process.platform === "darwin") {
  const set = `${APP}icon.iconset`;
  mkdirSync(set, { recursive: true });
  for (const size of [16, 32, 128, 256, 512]) {
    writeFileSync(`${set}/icon_${size}x${size}.png`, await mac(size));
    writeFileSync(`${set}/icon_${size}x${size}@2x.png`, await mac(size * 2));
  }
  execFileSync("iconutil", ["-c", "icns", set, "-o", `${APP}icon.icns`]);
  rmSync(set, { recursive: true });
}
