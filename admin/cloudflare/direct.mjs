import { origin } from './access.mjs';
import { configured, createCertificationAccess, digest, trustedQuotaIp } from './free.js';
import closed from './worker.mjs';

const cookie = /^(__Host-sm-(?:admin|flow))=([a-f0-9]{32})\.([a-f0-9]{64})$/;
const issued = /^(__Host-sm-(?:admin|flow))=([a-f0-9]{64});/;
const reject = status => new Response(null, { status, headers: { 'Cache-Control': 'private, no-store' } });
// Only the owner receives the private credential. The edge routes on a separate,
// random object name and never creates an SDK client or holds a session.
export function directAccess(Session, transport) {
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
      this.#access = createCertificationAccess(env, transport, this);
    }

    async serve(request, ip) {
      if (!await configured(this.#env)) return reject(503);
      const input = request.headers.get('cookie');
      if (input && !this.#started) {
        // A restarted owner has no Auth handle. Close the durable record before
        // returning, even if the request is a logout and the remote state is unknown.
        await this.revoke();
        return reject(401);
      }
      if (this.#started && (!input || await digest(input) !== this.#credential)) return reject(401);
      this.#started = true;
      const response = await this.#access(request, this.#ctx, ip);
      const values = response.headers.getSetCookie();
      for (const value of values) {
        if (issued.test(value)) this.#credential = await digest(value.split(';')[0]);
      }
      if (request.url === origin + '/access/logout' && (response.status === 204 || response.status === 303)) {
        this.#credential = undefined;
      }
      if (request.method === 'GET' && input?.startsWith('__Host-sm-admin=') && response.status === 200
          && await digest(input) !== this.#credential) return reject(409);
      return await configured(this.#env) ? response : reject(503);
    }
  }

  async function fetch(request, env) {
    try {
      const url = new URL(request.url);
      if (url.origin !== origin || !await configured(env)) return closed.fetch(request);
      if (url.username || url.password || url.search || url.hash) return reject(403);
      const get = request.method === 'GET' && url.pathname === '/';
      const post = request.method === 'POST' && ['/access/login', '/access/totp', '/access/logout'].includes(url.pathname);
      if (!get && !post) return reject(404);
      const source = request.headers.get('origin');
      if ((post || source !== null) && source !== origin) return reject(403);
      const ip = trustedQuotaIp(request);
      if (!ip) return reject(503);
      const found = (request.headers.get('cookie') ?? '').split(';').map(v => v.trim())
        .filter(v => /^__Host-sm-(?:admin|flow)=/.test(v));
      const match = cookie.exec(found[0]);
      if (found.length > 1 || (found.length && !match) || (post && !match)) return reject(403);

      const route = match?.[2] ?? crypto.randomUUID().replaceAll('-', '');
      const headers = new Headers();
      for (const key of ['origin', 'content-type', 'sec-fetch-site', 'accept']) {
        if (request.headers.has(key)) headers.set(key, request.headers.get(key));
      }
      if (match) headers.set('cookie', match[1] + '=' + match[3]);
      const inner = new Request(request, { headers, redirect: 'error' });
      const namespace = env.ADMIN_SESSIONS;
      const owner = namespace.get(namespace.idFromName(route));
      const response = await owner.serve(inner, ip);
      if (!await configured(env)) return reject(503);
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
