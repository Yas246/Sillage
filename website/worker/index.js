// Worker du site ZeDriver (Cloudflare Workers + fichiers statiques).
// - /telecharger/<fichier>.exe : l'installeur, servi depuis R2 (liaison
//   DOWNLOADS), avec reprise des téléchargements interrompus (Range), ou
//   renvoyé vers le site qui l'a (variable DOWNLOADS_FROM).
// - Tout le reste : les fichiers statiques du site (dossier out/).
export default {
  async fetch(request, env) {
    const match = new URL(request.url).pathname.match(/^\/telecharger\/([A-Za-z0-9._-]+)$/);
    if (match) {
      return download(request, env, match[1]);
    }
    return env.ASSETS.fetch(request);
  },
};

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
