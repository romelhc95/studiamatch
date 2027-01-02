import { requestInformation } from './informacion.mjs';
const hosts = new Set(['certificacion.studiamatch.com', 'studiamatch-certificacion-git.pages.dev']);
const cleanup = 'try{localStorage.removeItem("StudIAMatch_courses_cache");localStorage.removeItem("StudIAMatch_compare_list")}catch{}';
const headers = {
  'Cache-Control': 'private, no-store',
  'X-Robots-Tag': 'noindex, nofollow',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'same-origin',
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
  const contentType = /^(?:text\/|application\/javascript)/.test(type) ? type + '; charset=utf-8' : type;
  return new Response(body, { status, headers: { ...headers, 'Content-Type': contentType, ...extra } });
}

async function missing(path, empty, head, status = 404) {
  if (head || path.endsWith('.txt')) return reply(status, head ? null : 'No disponible', 'text/plain');
  const action = status === 503 ? '(' + keepReferences.toString() + ')()' : empty ? cleanup : '';
  const script = action ? '<script>' + action + '</script>' : '';
  const csp = action ? "script-src 'sha256-" + btoa(String.fromCharCode(...new Uint8Array(
    await crypto.subtle.digest('SHA-256', new TextEncoder().encode(action))))) + "'" : "script-src 'none'";
  const title = status === 503 ? 'No se pudo confirmar la vigencia del catálogo' : 'Programa no disponible';
  return reply(status, '<!doctype html><html lang="es"><meta charset="utf-8"><title>No disponible</title>' +
    '<main><h1>' + title + '</h1><a href="/">Volver al catálogo</a></main>' + script + '</html>',
    'text/html', { 'Content-Security-Policy': "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; " + csp });
}

// Keep only identifiers on uncertainty. Filter by a verified selection only on a fresh page.
export function keepReferences(approved) {
  try {
    localStorage.removeItem('StudIAMatch_courses_cache');
    const key = 'StudIAMatch_compare_list';
    const raw = localStorage.getItem(key);
    if (!raw) return;
    const list = JSON.parse(raw);
    if (!Array.isArray(list)) return;
    const refs = [];
    for (const row of list) {
      const id = typeof row === 'string' ? row : row?.id;
      if (typeof id !== 'string' || !/^[a-zA-Z0-9_-]{1,64}$/.test(id) ||
          (approved && !approved.includes(id)) || refs.some(item => item.id === id)) continue;
      refs.push({ id });
      if (refs.length === 3) break;
    }
    localStorage.setItem(key, JSON.stringify(refs));
  } catch {}
}

// Inline at the beginning of the verified HTML, before hydration.
export function expireCatalog(until, approved, keep = () => {}) {
  const page = document.documentElement;
  const start = performance.now();
  const remaining = until - Date.now();
  let suspended = false;
  let blocked = false;

  function hide() {
    page.style.setProperty('display', 'none', 'important');
    suspended = true;
  }

  function timeLeft() {
    return Math.min(until - Date.now(), remaining - (performance.now() - start));
  }

  function close(retry) {
    blocked = true;
    hide();
    keep();
    if (document.createElement) {
      if (typeof window !== 'undefined') window.stop();
      const message = document.createElement('main');
      const title = document.createElement('h1');
      title.textContent = 'No se pudo confirmar la vigencia del catálogo';
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = 'Volver a intentar';
      button.addEventListener('click', () => location.reload());
      message.append(title, button);
      page.replaceChildren(message);
      page.style.setProperty('display', 'block', 'important');
    }
    if (retry) {
      try {
        const key = 'StudIAMatch_certificacion_reintento';
        if (sessionStorage.getItem(key) !== String(until)) {
          sessionStorage.setItem(key, String(until));
          location.reload();
          return;
        }
      } catch {}
    }
  }

  function check() {
    if (blocked) return;
    const left = timeLeft();
    if (!(left > 0)) return close(true);
    setTimeout(check, Math.min(left, 2147483647));
  }

  function resume() {
    if (!blocked && suspended) {
      if (!(timeLeft() > 0)) return close(true);
      blocked = true;
      location.reload();
    }
  }

  if (!(remaining > 0)) return close(false);
  keep(approved);
  addEventListener('pagehide', hide);
  addEventListener('pageshow', event => {
    if (event.persisted) hide();
    resume();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) hide();
    else resume();
  });
  check();
}

export function createDetailWorker(manifest, pin, clock = Date.now) {
  return {
    async fetch(request, env, ctx) {
      const head = request.method === 'HEAD';
      const unavailable = () => reply(503, head ? null : 'No disponible', 'text/plain');
      try {
        const url = new URL(request.url);
        const contact = request.method === 'POST' && url.pathname === '/api/informacion' && !url.search;
        if (url.protocol !== 'https:' || (!hosts.has(url.host) && url.host !== manifest.host) ||
            url.username || url.password ||
            (!head && !contact && request.method !== 'GET')) return reply(403, null, 'text/plain');
        if (await hash(new TextEncoder().encode(JSON.stringify(manifest))) !== pin ||
            env?.CERT_PERIMETRO !== 'verificado' || env.CERTIFICACION_MODO !== manifest.mode) return unavailable();
        const { assets, lease } = manifest;
        if (manifest.mode !== 'free' || !lease || env.CERT_NUEVA_PERMISO_SHA256 !== lease.pin ||
            env.CERT_NUEVA_VERSION !== lease.version) return unavailable();
        const scope=manifest.scope;
        if(manifest.pilot!==env.CERT_NUEVA_PILOTO)return unavailable();
        if(url.pathname==='/piloto/instituciones.json'){
          const now=clock();
          if(url.host!=='certificacion.studiamatch.com'||url.search||request.headers.has('authorization')||
             request.headers.has('cookie'))return reply(403,null,'text/plain');
          if(!(lease.from<=now&&now<Math.min(lease.deadline,lease.until))||
             scope!==env.CERT_NUEVA_EDICIONES_SHA256)return unavailable();
          const directory={'@context':'https://schema.org','@type':'ItemList',itemListElement:[
            {'@type':'EducationalOrganization',name:'DMC',url:'https://dmc.pe/'},
            {'@type':'EducationalOrganization',name:'DataPath',url:'https://www.datapath.ai/'},
            {'@type':'EducationalOrganization',name:'UTEC',url:'https://posgrado.utec.edu.pe/'}
          ]};
          return reply(200,head?null:JSON.stringify(directory),'application/ld+json');
        }
        // Solo la carcasa vacía con lectura en vivo por origen puede sobrevivir al ensayo temporal.
        const dynamic=!!scope&&manifest.pilot==='021'&&manifest.empty===true&&!manifest.live&&
          !Object.keys(manifest.offers??{}).length&&!!env.SERVICE_SITE&&!env.INFORMATION&&!env.PILOT_SITE;
        if(manifest.pilot==='021'&&!dynamic)return unavailable();
        if(scope){
          if(url.host!=='certificacion.studiamatch.com' || scope!==env.CERT_NUEVA_EDICIONES_SHA256 ||
            !(lease.from<=clock() && (dynamic||clock()<Math.min(lease.until,lease.deadline))))return unavailable();
          if(url.pathname==='/catalog/editions'){
            if(request.method!=='GET' || request.headers.has('authorization') || request.headers.has('cookie') ||
               !/^\?offset=(0|[1-9]\d{0,3})$/.test(url.search))return reply(403,null,'text/plain');
            const reading=['015','016','021'].includes(manifest.pilot);
            const service=(dynamic||manifest.pilot==='016')?env.SERVICE_SITE:reading?env.PILOT_SITE:env.INFORMATION;
            if(reading && (env.INFORMATION || ((dynamic||manifest.pilot==='016')?env.PILOT_SITE:env.SERVICE_SITE)))return unavailable();
            const data=await service.page(Number(url.search.slice(8)),scope);
            if(!data.rows.every(line=>(JSON.parse(line).proof===null)===reading))return unavailable();
            if(!Number.isSafeInteger(data.until)||clock()>=data.until||(!dynamic&&(data.until>lease.deadline||clock()>=lease.until)))return unavailable();
            return reply(200,JSON.stringify(data),'application/json');
          }
          if(contact && manifest.pilot)return reply(403,null,'text/plain');
          if(contact)return requestInformation(request,env,reference=>clock()<lease.deadline?
            {scope,reference,deadline:lease.deadline}:null,fetch,clock,ctx);
        }
        const live = async () => !manifest.live || (await env.INFORMATION?.available(
          Object.keys(manifest.offers),lease.pin))===true;
        if (!await live()) return unavailable();
        if (contact) {
          return requestInformation(request, env, reference => {
            const now = clock();
            const offer = manifest.offers?.[reference];
            if (manifest.empty || !offer || !Number.isSafeInteger(now) ||
                !(lease.from <= now && now < Math.min(lease.deadline,lease.until,offer.until)) ||
                !validStart(offer.start,offer.zone,now)) return null;
            return { ...offer, reference, deadline: Math.min(lease.deadline,lease.until,offer.until) };
          }, fetch, clock, ctx);
        }
        const path = scope && /^\/courses\/[a-z0-9-]+\/[a-z0-9-]+\/?$/.test(url.pathname)?'/':url.pathname.replace(/%5B/gi, '[').replace(/%5D/gi, ']')
          .replace(/\/index\.html$/, '/')
          .replace(/^\/(compare|courses|terminos|privacidad|404|_not-found)$/, '/$1/')
          .replace(/^\/courses\/([a-z0-9-]+)\/([a-z0-9-]+)$/, '/courses/$1/$2/');
        const asset = Object.hasOwn(assets, path) ? assets[path] : null;
        const current = () => {
          const now = clock();
          if (!Number.isSafeInteger(now) || !(lease.from <= now && (dynamic || now < lease.until))) return 503;
          if (!asset) return 404;
          if (asset.window && now >= asset.window.until) return 503;
          if (asset.window && !validStart(asset.window.start, asset.window.zone, now)) return 404;
          return dynamic || now < lease.deadline ? 200 : 503;
        };
        const status = current();
        if (status === 404) return missing(path, manifest.empty, head);
        if (status === 503 && asset?.type === 'text/html') return missing(path, false, head, 503);
        if (status !== 200 || !env.ASSETS?.fetch) return unavailable();
        const source = new Request(url.origin + path, { redirect: 'manual', cache: 'no-store',
          headers: { 'Cache-Control': 'no-cache, no-store', 'Accept-Encoding': 'identity' } });
        const response = await env.ASSETS.fetch(source);
        if (response.status !== 200 || response.redirected || response.headers.has('Content-Range') ||
            response.headers.has('Set-Cookie')) return unavailable();
        const bytes = await response.arrayBuffer();
        if (bytes.byteLength !== asset.length || await hash(bytes) !== asset.sha256 || !await live() || current() !== 200) return unavailable();
        return reply(200, head ? null : bytes, asset.type);
      } catch {
        return unavailable();
      }
    },
  };
}
