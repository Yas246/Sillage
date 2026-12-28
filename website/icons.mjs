// Dessine l'icône de l'app, celles de la zone de notification et le logo du
// site à partir du même tracé. À relancer après une retouche : node icons.mjs
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import sharp from "sharp";
import { loopPath } from "./src/loops.ts";

const APP = new URL("../blood/app/assets/icons/", import.meta.url).pathname;
const SITE = new URL("./public/", import.meta.url).pathname;
const PAPER = "#fdfdfe";

/** Une page de cahier : réglure, marge rouge, deux boucles à l'encre. */
function page(ink, { small = false, margin = "#e4576e", line = "#b4aedc" } = {}) {
  const u = small ? 104 : 88;
  const base = small ? 372 : 356;
  const x = small ? 172 : 176;
  const fine = small ? "" : [1, 2, 3].map((i) => `<path d="M0 ${base - u * i}H512" stroke="#d3def0" stroke-width="7"/>`).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <clipPath id="r"><rect width="512" height="512" rx="112"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="512" height="512" fill="${PAPER}"/>${fine}
    <path d="M0 ${base}H512" stroke="${line}" stroke-width="${small ? 26 : 12}"/>
    <path d="M${small ? 104 : 116} 0V512" stroke="${margin}" stroke-width="${small ? 34 : 18}"/>
    <path transform="translate(${x} ${base - u * 2.6}) scale(${u})" d="${loopPath([0.98, 0.3], 2.6)}" fill="none" stroke="${ink}" stroke-width="${small ? 0.42 : 0.36}" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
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

const BLUE = "#1f3fb0";
const big = page(BLUE);
const small = page(BLUE, { small: true });
const art = (size) => png(size <= 64 ? small : big, size);

writeFileSync(`${SITE}mark.svg`, big);
writeFileSync(`${SITE}logo.png`, await art(256));
const sizes = await Promise.all([16, 24, 32, 48, 64, 128, 256].map(async (size) => ({ size, data: await art(size) })));
writeFileSync(`${APP}icon.ico`, ico(sizes));
writeFileSync(new URL("./public/favicon.ico", import.meta.url), ico(sizes.slice(0, 4)));

const tray = { normal: small, rec: page("#c2142f", { small: true }), pause: page("#8a8fa3", { small: true, margin: "#c9ccd8", line: "#d9dbe4" }) };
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
