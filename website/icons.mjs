import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import sharp from "sharp";
import { draw, EXPRESSIONS, toPaths } from "./src/mascot.ts";
import { COLORS, NAME, signature, toDashes } from "./src/brand.ts";

const APP = new URL("../blood/app/assets/icons/", import.meta.url).pathname;
const SITE = new URL("./public/", import.meta.url).pathname;
const { yellow, night, white, red, grey } = COLORS;

const svg = (box, inner) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}">\n  ${inner}\n</svg>\n`;
function tile(inner, ground) {
  return svg(
    "0 0 512 512",
    `<clipPath id="tuile"><rect width="512" height="512" rx="112"/></clipPath>
  <g clip-path="url(#tuile)">
    <rect width="512" height="512" fill="${ground}"/>
    ${inner}
  </g>`,
  );
}

const portrait = { ...EXPRESSIONS.hearing, stem: 1.02 };
const big = tile(`<g transform="translate(256 0)">${toPaths(portrait, 440)}</g>`, yellow);

function pixels(n, { stem, body, whites, pupils, glints = "" }) {
  const [left, right, top, bottom, r] = body;
  const slant = (right - left) * 0.085;
  const mirror = [
    `M${left + r} ${top}H${right - r}Q${right} ${top} ${right} ${top + r}L${right - slant} ${bottom - r}`,
    `Q${right - slant - r * 0.3} ${bottom} ${right - slant - r} ${bottom}H${left + slant + r}`,
    `Q${left + slant + r * 0.3} ${bottom} ${left + slant} ${bottom - r}L${left} ${top + r}Q${left} ${top} ${left + r} ${top}Z`,
  ].join("");
  const k = 512 / n;
  return tile(
    `<g transform="scale(${k})"><path d="${stem}${mirror}" fill="${night}"/><path d="${whites}" fill="${white}"/><path d="${pupils}" fill="${night}"/><path d="${glints}" fill="${white}"/></g>`,
    yellow,
  );
}
const square = (x, y, w, h = w) => `M${x} ${y}h${w}v${h}h${-w}Z`;
const circle = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`;
const eye5 = (x, y) => `M${x + 1} ${y}h3v1h1v3h-1v1h-3v-1h-1v-3h1Z`;

const tiny = pixels(16, {
  stem: square(7, 0, 2, 5),
  body: [1, 15, 4, 14, 2.4],
  whites: eye5(2, 6) + eye5(9, 6),
  pupils: square(4, 7, 2) + square(11, 7, 2),
});
const medium = pixels(24, {
  stem: square(11, 0, 2, 6),
  body: [1, 23, 5, 20, 3.6],
  whites: circle(7.5, 12.5, 4.5) + circle(16.5, 12.5, 4.5),
  pupils: circle(8, 12, 2.7) + circle(17, 12, 2.7),
  glints: square(8, 10, 2) + square(17, 10, 2),
});
const small = pixels(32, {
  stem: square(14, 0, 4, 8),
  body: [1, 31, 7, 27, 5],
  whites: circle(10, 17, 6) + circle(22, 17, 6),
  pupils: circle(10.5, 16.5, 3.6) + circle(22.5, 16.5, 3.6),
  glints: square(11, 14, 2) + square(23, 14, 2),
});

const alone = draw(portrait, 440);
const ALONE_BOX = "-230 0 460 400";
const name = NAME.z + NAME.rest;
const under = toDashes("On va où", 3650, 44)
  .map(({ from, to }) => `<path d="M${142 + from} 149H${98 + to}"/>`)
  .join("");
const brand = {
  icone: big,
  "icone-petite": small,
  marque: svg(ALONE_BOX, toPaths(portrait, 440)),
  "marque-une-couleur": svg(
    ALONE_BOX,
    `<g fill="currentColor"><path d="${alone.mount}"/><path fill-rule="evenodd" d="${alone.single}"/></g>`,
  ),
  logo: svg(
    "0 0 2300 512",
    `${big.replace("<svg ", '<svg width="512" height="512" ').trim()}\n  <path fill="${night}" transform="translate(600 392) scale(0.44)" d="${name}"/>`,
  ),
  nom: svg(`32 -750 3794 760`, `<path fill="${night}" d="${name}"/>`),
  signature: svg(
    `-30 -760 4060 1014`,
    `<path fill="${night}" d="${signature(4030)}"/>\n  <path fill="${night}" transform="translate(60)" d="${NAME.rest}"/>\n  <g stroke="${white}" stroke-width="44" stroke-linecap="round">${under}</g>`,
  ),
};

const png = (art, size) => sharp(Buffer.from(art), { density: 300 }).resize(size, size).png().toBuffer();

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

const drawn = (size) => (size <= 16 ? tiny : size <= 24 ? medium : size <= 32 ? small : big);
const art = (size) => png(drawn(size), size);

mkdirSync(`${SITE}marque`, { recursive: true });
for (const [file, drawing] of Object.entries(brand)) {
  writeFileSync(`${SITE}marque/${file}.svg`, drawing);
}
writeFileSync(`${SITE}mark.svg`, small);
writeFileSync(`${SITE}logo.png`, await art(256));
const sizes = await Promise.all([16, 24, 32, 48, 64, 128, 256].map(async (size) => ({ size, data: await art(size) })));
writeFileSync(`${APP}icon.ico`, ico(sizes));
writeFileSync(`${SITE}favicon.ico`, ico(sizes.slice(0, 4)));

const face = { ...EXPRESSIONS.hearing, tilt: 0, x: 0.1, stem: 0.95 };
const asleep = { ...EXPRESSIONS.sleeping, tilt: 0, stretch: 1, stem: 0.95 };
const hung = (pose, ground, more = "") =>
  tile(`<g transform="translate(256 -16) scale(16)">${toPaths(pose, 29.4)}</g>${more}`, ground);
const bars = [352, 410].map((x) => `<rect x="${x}" y="35" width="32" height="77" rx="13" fill="${white}"/>`).join("");
const tray = {
  normal: hung(asleep, yellow),
  rec: hung(face, red),
  pause: hung(asleep, grey, bars),
};
for (const [state, drawing] of Object.entries(tray)) {
  writeFileSync(`${APP}tray-${state}.png`, await png(drawing, 64));
}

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
