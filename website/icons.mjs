// Dessine l'icône de l'app, celles de la zone de notification et le logo du
// site à partir du même tracé. À relancer après une retouche : node icons.mjs
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import sharp from "sharp";

const APP = new URL("../blood/app/assets/icons/", import.meta.url).pathname;
const SITE = new URL("./public/", import.meta.url).pathname;
/** Ta voix, une colonne par instant : le nombre de points de chacune. */
const VOICE = [3, 7, 1, 5, 3];
const SILENCE = [1, 1, 1, 1, 1];

/** Un carré arrondi plein, et la voix en points blancs, comme dans l'app.
 *  Petit, les points se touchent et tombent sur la grille de 16 pixels. */
function mark(fill, { small = false, voice = VOICE } = {}) {
  const across = small ? 96 : 84;
  const down = small ? 64 : 52;
  const dot = small ? 62 : 42;
  const dots = voice.flatMap((count, col) =>
    Array.from({ length: count }, (_, row) => {
      const x = 256 + (col - (voice.length - 1) / 2) * across;
      const y = 256 + (row - (count - 1) / 2) * down;
      return `<circle cx="${x}" cy="${y}" r="${dot / 2}"/>`;
    }),
  );
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" rx="112" fill="${fill}"/>
  <g fill="#fff">${dots.join("")}</g>
</svg>`;
}

const png = (svg, size) => sharp(Buffer.from(svg), { density: 300 }).resize(size, size).png().toBuffer();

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

const BLUE = "#3b5bf0";
const big = mark(BLUE);
const small = mark(BLUE, { small: true });
const art = (size) => png(size <= 64 ? small : big, size);

writeFileSync(`${SITE}mark.svg`, big);
writeFileSync(`${SITE}logo.png`, await art(256));
const sizes = await Promise.all([16, 24, 32, 48, 64, 128, 256].map(async (size) => ({ size, data: await art(size) })));
writeFileSync(`${APP}icon.ico`, ico(sizes));
writeFileSync(new URL("./public/favicon.ico", import.meta.url), ico(sizes.slice(0, 4)));

const tray = { normal: small, rec: mark("#c2142f", { small: true }), pause: mark("#6b7080", { small: true, voice: SILENCE }) };
for (const [name, svg] of Object.entries(tray)) {
  writeFileSync(`${APP}tray-${name}.png`, await png(svg, 64));
}

if (process.platform === "darwin") {
  const set = `${APP}icon.iconset`;
  mkdirSync(set, { recursive: true });
  for (const size of [16, 32, 128, 256, 512]) {
    writeFileSync(`${set}/icon_${size}x${size}.png`, await art(size));
    writeFileSync(`${set}/icon_${size}x${size}@2x.png`, await art(size * 2));
  }
  execFileSync("iconutil", ["-c", "icns", set, "-o", `${APP}icon.icns`]);
  rmSync(set, { recursive: true });
}
