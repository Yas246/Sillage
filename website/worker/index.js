import { SITE } from "../src/site.ts";

// L'ancien installeur, celui de Flash STT. Son lien a circulé : il donne ZeDriver.
const ANCIEN = "/telecharger/Flash-STT-Setup-x64.exe";

// Worker du site ZeDriver (Cloudflare Workers + fichiers statiques).
// - /telecharger/<fichier>.exe : l'installeur, servi depuis R2 (liaison
//   DOWNLOADS), avec reprise des téléchargements interrompus (Range), ou
//   renvoyé vers le site qui l'a (variable DOWNLOADS_FROM).
// - /film.mp4 : le film, par morceaux. Les fichiers statiques sont toujours envoyés
//   en entier, et Safari ne lit une vidéo que par morceaux.
// - Tout le reste : les fichiers statiques du site (dossier out/).
export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (pathname === "/film.mp4") {
      return film(request, env);
    }
    if (pathname === ANCIEN) {
      return Response.redirect(SITE.windows.url, 302);
    }
    const match = pathname.match(/^\/telecharger\/([A-Za-z0-9._-]+)$/);
    if (match) {
      return download(request, env, match[1]);
    }
    return env.ASSETS.fetch(request);
  },
};

async function film(request, env) {
  const asked = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("range") ?? "");
  const whole = await env.ASSETS.fetch(new Request(request.url, { method: request.method }));
  const headers = new Headers(whole.headers);
  headers.set("accept-ranges", "bytes");
  headers.set("cache-control", "public, max-age=3600");
  if (request.method !== "GET" || !whole.ok || asked === null || (asked[1] === "" && asked[2] === "")) {
    return new Response(whole.body, { status: whole.status, headers });
  }
  const bytes = await whole.arrayBuffer();
  const size = bytes.byteLength;
  // « bytes=-500 » : les 500 derniers.
  const start = asked[1] === "" ? Math.max(0, size - Number(asked[2])) : Number(asked[1]);
  const end = asked[1] === "" || asked[2] === "" ? size - 1 : Math.min(Number(asked[2]), size - 1);
  if (start > end) {
    headers.set("content-range", `bytes */${size}`);
    headers.delete("content-length");
    return new Response(null, { status: 416, headers });
  }
  headers.set("content-range", `bytes ${start}-${end}/${size}`);
  headers.set("content-length", String(end - start + 1));
  return new Response(bytes.slice(start, end + 1), { status: 206, headers });
}

async function download(request, env, name) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("Méthode non autorisée", { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  if (!/^[A-Za-z0-9._-]+\.exe$/.test(name)) {
    return new Response("Fichier introuvable", { status: 404 });
  }
  // Adresse sans stockage à elle : le fichier vient du site qui l'a.
  if (env.DOWNLOADS_FROM) {
    return Response.redirect(`${env.DOWNLOADS_FROM}/telecharger/${name}`, 302);
  }
  if (!env.DOWNLOADS) {
    return new Response("Stockage non configuré", { status: 503 });
  }

  const isHead = request.method === "HEAD";
  const object = isHead
    ? await env.DOWNLOADS.head(name)
    : await env.DOWNLOADS.get(name, { range: request.headers, onlyIf: request.headers });
  if (!object) {
    return new Response("Fichier introuvable", { status: 404 });
  }

  const headers = new Headers();
  object.writeHttpMetadata(headers);
  headers.set("etag", object.httpEtag);
  headers.set("accept-ranges", "bytes");
  headers.set("content-disposition", `attachment; filename="${name}"`);
  headers.set("cache-control", "public, max-age=3600");

  if (isHead) {
    headers.set("content-length", String(object.size));
    return new Response(null, { headers });
  }
  // Précondition non remplie (If-None-Match, If-Match…) : pas de corps.
  if (!("body" in object) || !object.body) {
    return new Response(null, { status: request.headers.has("if-none-match") ? 304 : 412, headers });
  }

  if (request.headers.has("range") && object.range) {
    const r = object.range;
    const start = "suffix" in r ? object.size - r.suffix : (r.offset ?? 0);
    const end = "suffix" in r || r.length === undefined ? object.size - 1 : start + r.length - 1;
    headers.set("content-range", `bytes ${start}-${end}/${object.size}`);
    headers.set("content-length", String(end - start + 1));
    return new Response(object.body, { status: 206, headers });
  }

  headers.set("content-length", String(object.size));
  return new Response(object.body, { headers });
}
