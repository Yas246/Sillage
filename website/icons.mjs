// Dessine l'icône de l'app, celles de la zone de notification, le logo du site et
// les fichiers de la marque, à partir de `src/marque.ts` et de `src/mascotte.ts`. À
// relancer après une retouche : node icons.mjs
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import sharp from "sharp";
import { dessine, EXPRESSIONS, traces } from "./src/mascotte.ts";
import { COULEURS, NOM, signature, traits } from "./src/marque.ts";

const APP = new URL("../blood/app/assets/icons/", import.meta.url).pathname;
const SITE = new URL("./public/", import.meta.url).pathname;
const { jaune, nuit, blanc, rouge, gris } = COULEURS;

const svg = (box, inner) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}">\n  ${inner}\n</svg>\n`;
/** Une tuile, et ce qui pend à son bord du haut. */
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

/** Le logo : la mascotte, tournée vers toi. */
const portrait = { ...EXPRESSIONS.entend, tige: 1.02 };
const big = tile(`<g transform="translate(256 0)">${traces(portrait, 440)}</g>`, jaune);

/** En petit, elle est redessinée sur les pixels : `n` de côté, tout tombe juste. */
function pixels(n, { tige, corps, blancs, pupilles, reflets = "" }) {
  const [g, d, haut, bas, r] = corps;
  const biais = (d - g) * 0.085;
  const miroir = [
    `M${g + r} ${haut}H${d - r}Q${d} ${haut} ${d} ${haut + r}L${d - biais} ${bas - r}`,
    `Q${d - biais - r * 0.3} ${bas} ${d - biais - r} ${bas}H${g + biais + r}`,
    `Q${g + biais + r * 0.3} ${bas} ${g + biais} ${bas - r}L${g} ${haut + r}Q${g} ${haut} ${g + r} ${haut}Z`,
  ].join("");
  const k = 512 / n;
  return tile(
    `<g transform="scale(${k})"><path d="${tige}${miroir}" fill="${nuit}"/><path d="${blancs}" fill="${blanc}"/><path d="${pupilles}" fill="${nuit}"/><path d="${reflets}" fill="${blanc}"/></g>`,
    jaune,
  );
}
const carre = (x, y, w, h = w) => `M${x} ${y}h${w}v${h}h${-w}Z`;
const rond = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`;
/** Un œil de cinq pixels, sans ses quatre coins. */
const oeil5 = (x, y) => `M${x + 1} ${y}h3v1h1v3h-1v1h-3v-1h-1v-3h1Z`;

const minuscule = pixels(16, {
  tige: carre(7, 0, 2, 5),
  corps: [1, 15, 4, 14, 2.4],
  blancs: oeil5(2, 6) + oeil5(9, 6),
  pupilles: carre(4, 7, 2) + carre(11, 7, 2),
});
const moyenne = pixels(24, {
  tige: carre(11, 0, 2, 6),
  corps: [1, 23, 5, 20, 3.6],
  blancs: rond(7.5, 12.5, 4.5) + rond(16.5, 12.5, 4.5),
  pupilles: rond(8, 12, 2.7) + rond(17, 12, 2.7),
  reflets: carre(8, 10, 2) + carre(17, 10, 2),
});
const petite = pixels(32, {
  tige: carre(14, 0, 4, 8),
  corps: [1, 31, 7, 27, 5],
  blancs: rond(10, 17, 6) + rond(22, 17, 6),
  pupilles: rond(10.5, 16.5, 3.6) + rond(22.5, 16.5, 3.6),
  reflets: carre(11, 14, 2) + carre(23, 14, 2),
});

/** Sans tuile : elle pend au bord du haut de l'image. */
const seul = dessine(portrait, 440);
const SEUL = "-230 0 460 400";
const name = NOM.z + NOM.suite;
const under = traits("On va où", 3650, 44)
  .map(({ de, a }) => `<path d="M${142 + de} 149H${98 + a}"/>`)
  .join("");
const brand = {
  icone: big,
  "icone-petite": petite,
  marque: svg(SEUL, traces(portrait, 440)),
  "marque-une-couleur": svg(
    SEUL,
    `<g fill="currentColor"><path d="${seul.attache}"/><path fill-rule="evenodd" d="${seul.uni}"/></g>`,
  ),
  // Le logo : la mascotte sur sa tuile, et le nom à côté.
  logo: svg(
    "0 0 2300 512",
    `${big.replace("<svg ", '<svg width="512" height="512" ').trim()}\n  <path fill="${nuit}" transform="translate(600 392) scale(0.44)" d="${name}"/>`,
  ),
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

const drawn = (size) => (size <= 16 ? minuscule : size <= 24 ? moyenne : size <= 32 ? petite : big);
const art = (size) => png(drawn(size), size);

mkdirSync(`${SITE}marque`, { recursive: true });
for (const [file, drawing] of Object.entries(brand)) {
  writeFileSync(`${SITE}marque/${file}.svg`, drawing);
}
// L'onglet du navigateur le montre en 16 ou en 32 : le petit dessin, pas le grand.
writeFileSync(`${SITE}mark.svg`, petite);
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
