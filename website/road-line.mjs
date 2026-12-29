import { execFile } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { promisify } from "node:util";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const here = (path) => new URL(path, import.meta.url);

const measure = `<script>addEventListener("load", async () => {
  await document.fonts.ready;
  const y = (q, bottom) => { const r = document.querySelector(q).getBoundingClientRect(); return (bottom ? r.bottom : r.top) + scrollY; };
  document.title = "measures" + JSON.stringify({
    start: y(".start"), b1: y(".requests"), b2: y(".approval"), b3: y(".approach", true) + 16,
    b3b: y(".resume") - 16, b4: y(".privacy"), b5: y(".questions"), b6: y(".questions", true) - 70,
  }) + "end";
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
const y = JSON.parse(/measures(\{.*?\})end/u.exec(stdout)[1]);

const ROAD_WIDTH = { top: 92, bottom: 190 };
const top = y.start + 140;
let slope = 0.3;
let x0 = 0;
for (let i = 0; i < 20; i += 1) {
  x0 = 1400 - slope * 45 - ROAD_WIDTH.top;
  slope = (x0 - (46 + slope * 70)) / (y.b6 - top);
}
const line = (key, n) => `    --${key}: calc(${Math.round(n * 10) / 10} / 1440 * 100cqw);\n`;
const lines = [["b0", top], ...Object.entries(y).slice(1)].flatMap(([name, at]) => {
  const width = ROAD_WIDTH.top + ((ROAD_WIDTH.bottom - ROAD_WIDTH.top) * (at - top)) / (y.b6 - top);
  return [line(name, x0 - slope * (at - top)), line(name.replace("b", "w"), width)];
});

const change = (file, from, to) => {
  writeFileSync(here(file), readFileSync(here(file), "utf8").replace(from, to));
};
change("./src/pages/index.astro", / {4}--b0:[\s\S]*?--w6:.*\n/u, lines.join(""));
change("./src/road.ts", /SLOPE = [\d.]+/u, `SLOPE = ${slope.toFixed(3)}`);
process.stdout.write(`slope ${slope.toFixed(3)}\n${lines.join("")}`);
