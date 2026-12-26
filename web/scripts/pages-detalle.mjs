const hosts = new Set(['certificacion.studiamatch.com', 'studiamatch-certificacion-git.pages.dev']);
const cleanup = 'try{localStorage.removeItem("StudIAMatch_courses_cache");localStorage.removeItem("StudIAMatch_compare_list")}catch{}';
const headers = {
  'Cache-Control': 'private, no-store',
  'X-Robots-Tag': 'noindex, nofollow',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'Content-Security-Policy': "connect-src 'self'; form-action 'self'; frame-ancestors 'none'",
};

export function validStart(start, zone, now) {
  if (typeof start !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(start) ||
      !Number.isFinite(Date.parse(start)) || new Date(start).toISOString().slice(0, 10) !== start) return false;
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' })
    .formatToParts(now);
  const today = ['year', 'month', 'day'].map(k => parts.find(p => p.type === k).value).join('-');
  return start >= today;
}

async function hash(bytes) {
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, '0')).join('');
}

function reply(status, body, type, extra = {}) {
  return new Response(body, { status, headers: { ...headers, 'Content-Type': type + '; charset=utf-8', ...extra } });
}

async function missing(path, empty, head) {
  if (head || path.endsWith('.txt')) return reply(404, head ? null : 'No disponible', 'text/plain');
  const script = empty ? '<script>' + cleanup + '</script>' : '';
  const csp = empty ? "script-src 'sha256-" + btoa(String.fromCharCode(...new Uint8Array(
    await crypto.subtle.digest('SHA-256', new TextEncoder().encode(cleanup))))) + "'" : "script-src 'none'";
  return reply(404, '<!doctype html><html lang="es"><meta charset="utf-8"><title>No disponible</title>' +
    '<main><h1>Programa no disponible</h1><a href="/">Volver al catálogo</a></main>' + script + '</html>',
    'text/html', { 'Content-Security-Policy': "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; " + csp });
}

export function createDetailWorker(manifest, pin, clock = Date.now) {
  return {
    async fetch(request, env) {
      const head = request.method === 'HEAD';
      const unavailable = () => reply(503, head ? null : 'No disponible', 'text/plain');
      try {
        const url = new URL(request.url);
        if (url.protocol !== 'https:' || !hosts.has(url.host) || url.username || url.password ||
            (!head && request.method !== 'GET')) return reply(403, null, 'text/plain');
        if (await hash(new TextEncoder().encode(JSON.stringify(manifest))) !== pin ||
            env?.CERT_PERIMETRO !== 'verificado' || env.CERTIFICACION_MODO !== manifest.mode) return unavailable();
        const { assets, lease } = manifest;
        const trial = manifest.mode === 'ensayo';
        if (trial ? lease !== null || env.CERT_FREE_PERMISO_SHA256 || env.CERT_FREE_VERSION :
            manifest.mode !== 'free' || !lease || env.CERT_FREE_PERMISO_SHA256 !== lease.pin ||
            env.CERT_FREE_VERSION !== lease.version) return unavailable();
        const path = url.pathname.replace(/\/index\.html$/, '/').replace(/^\/courses\/([a-z0-9-]+)\/([a-z0-9-]+)$/, '/courses/$1/$2/');
        const asset = Object.hasOwn(assets, path) ? assets[path] : null;
        const current = () => {
          const now = clock();
          if (!Number.isSafeInteger(now) || (!trial && !(lease.from <= now && now < lease.until))) return 503;
          if (!asset) return 404;
          if (trial) return 200;
          if (!asset.window || now >= asset.window.until) return 503;
          return validStart(asset.window.start, asset.window.zone, now) ? 200 : 404;
        };
        const status = current();
        if (status === 404) return missing(path, !trial && Object.keys(assets).length === 0, head);
        if (status !== 200 || !env.ASSETS?.fetch) return unavailable();
        const source = new Request(url.origin + path, { redirect: 'manual', cache: 'no-store',
          headers: { 'Cache-Control': 'no-cache, no-store', 'Accept-Encoding': 'identity' } });
        const response = await env.ASSETS.fetch(source);
        if (response.status !== 200 || response.redirected || response.headers.has('Content-Range') ||
            response.headers.has('Set-Cookie')) return unavailable();
        const bytes = await response.arrayBuffer();
        if (bytes.byteLength !== asset.length || await hash(bytes) !== asset.sha256 || current() !== 200) return unavailable();
        return reply(200, head ? null : bytes, path.endsWith('/') ? 'text/html' : 'text/plain');
      } catch {
        return unavailable();
      }
    },
  };
}
