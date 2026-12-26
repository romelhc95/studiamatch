import { certificationTarget } from './targets.mjs';
import { loginPath, panelPath, redirect } from './access.mjs';
import { accessError } from './access-forms.mjs';
import { configured, createCertificationAccess, digest, trustedQuotaIp } from './free.js';
import closed from './worker.mjs';

const cookie = /^(__Host-sm-(?:admin|flow))=([a-f0-9]{32})\.([a-f0-9]{64})$/;
const getPaths = new Set(['/', loginPath, loginPath + '/', '/admin', panelPath]);
const expiredSession = '__Host-sm-admin=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0';
const issued = /^(__Host-sm-(?:admin|flow))=([a-f0-9]{64});/;
const reject = status => new Response(null, { status, headers: { 'Cache-Control': 'private, no-store' } });
// Only the owner receives the private credential. The edge routes on a separate,
// random object name and never creates an SDK client or holds a session.
export function directAccess(Session, transport, target = certificationTarget) {
  const { origin } = target;
  class AdminSession extends Session {
    #access;
    #env;
    #ctx;
    #credential;
    #started = false;

    constructor(ctx, env) {
      super(ctx, env);
      this.#env = env;
      this.#ctx = ctx;
      this.#access = createCertificationAccess(env, transport, this, target);
    }

    async serve(request, ip, replacement = false) {
      if (!await configured(this.#env, target)) return reject(503);
      const input = request.headers.get('cookie');
      if (replacement && (this.#started || request.method !== 'POST'
          || request.url !== origin + '/access/login' || !input?.startsWith('__Host-sm-admin='))) return reject(403);
      if (input && !this.#started && !replacement) {
        // A restarted owner has no Auth handle. Close the durable record before
        // returning, even if the request is a logout and the remote state is unknown.
        await this.revoke();
        return reject(401);
      }
      if (this.#started && (!input || await digest(input) !== this.#credential)) {
        // A token from an earlier flow must not cause the edge to replace a newer cookie.
        if (this.#credential && request.method === 'GET' && request.headers.get('accept')?.includes('text/html')) {
          return reject(409);
        }
        return reject(401);
      }
      this.#started = true;
      const previous = this.#credential;
      const response = await this.#access(request, this.#ctx, ip, replacement);
      const values = response.headers.getSetCookie();
      for (const value of values) {
        if (issued.test(value)) this.#credential = await digest(value.split(';')[0]);
      }
      if (response.status >= 400 && values.some(value => value.startsWith('__Host-sm-flow=;'))) {
        // A late rejection must not erase a replacement flow established by GET /admin/login.
        if (previous !== this.#credential) return reject(409);
        this.#credential = undefined;
      }
      if (response.status === 401 && previous !== this.#credential && !values.length) return reject(409);
      if (response.status === 204 && request.url === origin + '/access/login') this.#credential = undefined;
      if (request.url === origin + '/access/logout' && (response.status === 204 || response.status === 303)) {
        this.#credential = undefined;
      }
      if (request.method === 'GET' && input?.startsWith('__Host-sm-admin=') && response.status === 200
          && await digest(input) !== this.#credential) return reject(409);
      return await configured(this.#env, target) ? response : reject(503);
    }
  }

  async function fetch(request, env) {
    try {
      const url = new URL(request.url);
      if (url.origin !== origin || !await configured(env, target)) return closed.fetch(request);
      if (url.username || url.password || url.hash) return reject(403);
      const source = request.headers.get('origin');
      if (source !== null && source !== origin) return reject(403);
      const get = request.method === 'GET' && getPaths.has(url.pathname);
      const post = request.method === 'POST' && ['/access/login', '/access/totp', '/access/logout'].includes(url.pathname);
      if (!get && !post) return reject(404);
      if (post && (url.search || source !== origin)) return reject(403);

      const ip = trustedQuotaIp(request);
      if (post && !ip) return reject(503);
      const found = (request.headers.get('cookie') ?? '').split(';').map(v => v.trim())
        .filter(v => /^__Host-sm-(?:admin|flow)=/.test(v));
      const match = cookie.exec(found[0]);
      if (found.length > 1 || (found.length && !match) || (post && !match)) return reject(403);
      const session = match?.[1] === '__Host-sm-admin';
      const site = request.headers.get('sec-fetch-site');
      const navigation = request.headers.get('sec-fetch-mode') === 'navigate'
        && request.headers.get('sec-fetch-dest') === 'document';
      const publicArrival = get && !match && source === null && navigation && !request.headers.has('authorization');
      if (site && site !== 'same-origin' && site !== 'none' && !publicArrival) return reject(403);
      if (get && url.pathname === loginPath + '/') return redirect(loginPath);
      if (get && url.pathname !== loginPath && !session) return redirect(loginPath);
      if (get && session && (url.pathname === '/' || url.pathname === '/admin')) return redirect(panelPath);

      if (!ip) return reject(503);
      const browser = navigation || request.headers.get('accept')?.split(',').some(v => v.trim() === 'text/html');
      const headers = new Headers();
      for (const key of ['origin', 'content-type', 'sec-fetch-site', 'accept']) {
        if (request.headers.has(key)) headers.set(key, request.headers.get(key));
      }
      if (publicArrival) headers.delete('sec-fetch-site');
      if (navigation && !headers.has('accept')) headers.set('accept', 'text/html');
      if (match) headers.set('cookie', match[1] + '=' + match[3]);
      const namespace = env[target.admin + 'SESSIONS'];
      let route = match?.[2] ?? crypto.randomUUID().replaceAll('-', '');
      const changeAccount = session && post && url.pathname === '/access/login';
      const serve = (replacement = false) => {
        const owner = namespace.get(namespace.idFromName(target.sessionPrefix + route));
        const inner = get ? new Request(origin + url.pathname, { headers, redirect: 'error' })
          : new Request(changeAccount && !replacement ? request.clone() : request, { headers, redirect: 'error' });
        return owner.serve(inner, ip, replacement);
      };
      let response = await serve();
      if (!await configured(env, target)) return reject(503);
      if (changeAccount && response.status === 204) {
        // A terminal Durable Object cannot be reissued. Only a validated, closed
        // prior session authorizes this handoff, with a new private route.
        const cleared = response.headers.get('set-cookie');
        if (cleared !== expiredSession) return reject(503);
        route = crypto.randomUUID().replaceAll('-', '');
        response = await serve(true);
        if (!await configured(env, target)) return reject(503);
        response.headers.append('Set-Cookie', cleared);
      }
      if (browser && response.status === 401 && match && !response.headers.has('content-type')
          && !response.headers.has('set-cookie')) {
        // Expired sessions return to the public entry. A stale flow on the login
        // page can be replaced once, without replaying a credential submission.
        if (get && session && url.pathname === panelPath) {
          const next = redirect(loginPath);
          next.headers.append('Set-Cookie', expiredSession);
          return next;
        }
        if (get && url.pathname === loginPath) {
          headers.delete('cookie');
          route = crypto.randomUUID().replaceAll('-', '');
          response = await serve();
          if (!await configured(env, target)) return reject(503);
          if (response.status !== 200) return reject(503);
          if (session) response.headers.append('Set-Cookie', expiredSession);
        }
        if (post) return accessError(response, target.label);
      }
      const values = response.headers.getSetCookie();
      response.headers.delete('set-cookie');
      for (const value of values) {
        if (!issued.test(value) && !value.endsWith('Max-Age=0')) return reject(503);
        response.headers.append('Set-Cookie', value.replace(issued, '$1=' + route + '.$2;'));
      }
      return response;
    } catch {
      return reject(503);
    }
  }
  return { AdminSession, fetch };
}
