import { certificationTarget, productionTarget } from './targets.mjs';
import { loginPath, missingFlow, panelPath, redirect } from './access.mjs';
import { accessError } from './access-forms.mjs';
import { configured, createCertificationAccess, digest, trustedQuotaIp } from './free.js';
import closed from './worker.mjs';

const cookie = /^(__Host-sm-(?:admin|flow))=([a-f0-9]{32})\.([a-f0-9]{64})$/;
const checkHeader = 'X-SM-Login-Form';
const renewal = /^__Host-sm-renew=([a-f0-9]{32})\.([a-f0-9]{64})\.([a-f0-9]{64})$/;
const getPaths = new Set(['/', loginPath, loginPath + '/', '/admin', panelPath]);
const expiredSession = '__Host-sm-admin=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0';
const issued = /^(__Host-sm-(?:admin|flow))=([a-f0-9]{64});/;
const reject = status => new Response(null, { status, headers: { 'Cache-Control': 'private, no-store' } });
function checked(proof) {
  return new Response(proof, { headers: {
    'Cache-Control': 'private, no-store', 'Content-Type': 'text/plain;charset=UTF-8',
    'X-Content-Type-Options': 'nosniff', 'Cross-Origin-Resource-Policy': 'same-origin',
  } });
}

// Only the first anonymous ticket can resume after eviction. A session row
// permanently disqualifies this owner from accepting another first ticket.
function firstForm(storage) {
  const sql = storage.sql;
  sql.exec(`CREATE TABLE IF NOT EXISTS login_form (
    slot INTEGER PRIMARY KEY CHECK (slot = 1),
    binding TEXT NOT NULL CHECK (length(binding) = 64), expires INTEGER NOT NULL
  )`);
  // Receipt only. It cannot reconstruct the challenge or the resulting session.
  sql.exec(`CREATE TABLE IF NOT EXISTS totp_return (
    slot INTEGER PRIMARY KEY CHECK (slot = 1),
    binding TEXT NOT NULL CHECK (length(binding) = 64), expires INTEGER NOT NULL
  )`);
  let pending;
  const receipt = () => sql.exec('SELECT binding, expires FROM totp_return WHERE slot = 1').toArray()[0];
  const clearReceipt = () => sql.exec('DELETE FROM totp_return WHERE slot = 1');
  const read = () => sql.exec('SELECT binding, expires FROM login_form WHERE slot = 1').toArray()[0];
  const phase = () => sql.exec('SELECT phase FROM session WHERE slot = 1').toArray()[0]?.phase;
  const clear = () => sql.exec('DELETE FROM login_form WHERE slot = 1');
  return {
    phase,
    claimed(binding, expires) {
      pending = { binding, expires };
    },
    finishClaim(success) {
      const row = pending;
      pending = undefined;
      if (success && row) {
        sql.exec('INSERT INTO totp_return (slot, binding, expires) VALUES (1, ?, ?)', row.binding, row.expires);
      }
    },
    returned(binding) {
      const row = pending ?? receipt();
      if (!row) return false;
      if (row.expires <= Date.now()) {
        clearReceipt();
        return false;
      }
      return row.binding === binding;
    },
    clearReceipt,
    current() {
      const row = read();
      if (row && phase()) throw new Error('Conflicting owner state');
      if (row && row.expires <= Date.now()) {
        clear();
        return null;
      }
      return row;
    },
    async save(binding, expires, previous) {
      storage.transactionSync(() => {
        const row = read();
        if (phase() || (row && row.binding !== previous)) throw new Error('Stale form');
        sql.exec(`INSERT INTO login_form (slot, binding, expires) VALUES (1, ?, ?)
          ON CONFLICT(slot) DO UPDATE SET binding = excluded.binding, expires = excluded.expires`, binding, expires);
      });
      try {
        await storage.setAlarm(expires);
      } catch (error) {
        storage.transactionSync(() => { if (read()?.binding === binding) clear(); });
        throw error;
      }
    },
    take(binding) {
      return storage.transactionSync(() => {
        const row = this.current();
        if (!row || row.binding !== binding) return null;
        clear();
        return row.expires;
      });
    },
    async flush() {
      await storage.deleteAlarm();
      await storage.sync();
    },
    async expire() {
      const row = read();
      if (!row) return false;
      if (row.expires <= Date.now()) clear();
      else await storage.setAlarm(row.expires);
      return true;
    },
  };
}

// Only the owner receives the private credential. The edge routes on a separate,
// random object name and never creates an SDK client or holds a session.
export function directAccess(Session, transport, target = certificationTarget, editorial) {
  // Only the certification module can supply a private server binding.
  const editor = target.origin === certificationTarget.origin && target.project === certificationTarget.project
    && typeof transport === 'function' &&
    typeof editorial?.decisions === 'function' && typeof editorial?.privateDetail === 'function' ? editorial : undefined;
  const resolve = env => target === certificationTarget && typeof editorial === 'function' && typeof transport === 'function'
    ? editorial(env) : editor;
  const { origin } = target;
  class AdminSession extends Session {
    #access;
    #first;
    #env;
    #ctx;
    #credential;
    #started = false;

    constructor(ctx, env) {
      super(ctx, env);
      this.#env = env;
      this.#ctx = ctx;
      this.#first = firstForm(ctx.storage);
      this.#access = createCertificationAccess(env, transport, this, target, this.#first, resolve(env));
    }

    async revoke() {
      const result = await super.revoke();
      this.#first.clearReceipt();
      return result;
    }

    async alarm() {
      if (!await this.#first.expire()) {
        await super.alarm();
        this.#first.clearReceipt();
      }
    }

    async serve(request, ip, replacement = false) {
      if (!await configured(this.#env, target)) return reject(503);
      const input = request.headers.get('cookie');
      if (replacement && (this.#started || request.method !== 'POST'
          || request.url !== origin + '/access/login' || !input?.startsWith('__Host-sm-admin='))) return reject(403);
      const credential = input && await digest(input);
      const firstPost = request.method === 'POST' && request.url === origin + '/access/login';
      const anonymous = input?.startsWith('__Host-sm-flow=') &&
        (firstPost || (request.method === 'GET' && request.url === origin + loginPath));
      // A probe never enters beginLogin on an existing owner: that would close
      // pending MFA. Keep a margin larger than the browser's 10 s check budget.
      if (input && request.headers.has(checkHeader)) {
        if (!anonymous || firstPost || (this.#started && this.#credential !== credential)) return reject(409);
        const expected = await digest(input.slice('__Host-sm-flow='.length));
        const row = this.#first.current();
        if (this.#first.phase() || this.#first.returned(expected) || (row && row.binding !== expected)) return reject(409);
        return reject(row && row.expires > Date.now() + 15000 ? 204 : 410);
      }
      const binding = anonymous ? await digest(input.slice('__Host-sm-flow='.length)) : null;
      if (binding && !firstPost && request.headers.get('accept')?.includes('text/html')) {
        // Internal signal, never issued for probes or another flow on this owner.
        if (this.#first.returned(binding)) return reject(410);
        if (!this.#started && !this.#first.current() && !this.#first.phase()) return reject(409);
      }
      if (input && !this.#started && !replacement) {
        if (input.startsWith('__Host-sm-flow=') && this.#first.phase() === 'active') return reject(409);
        const row = this.#first.current();
        if (row) {
          if (binding !== row.binding) {
            return reject(request.method === 'GET' && request.headers.get('accept')?.includes('text/html') ? 409 : 401);
          }
          this.#credential = credential;
        } else if (anonymous && firstPost) {
          // Already consumed or cleaned up. Never revoke a newer session for a stale POST.
          return request.headers.get('accept')?.includes('text/html')
            ? missingFlow(request, 'login', target.label) : reject(403);
        } else {
          // A restarted owner cannot reconstruct an Auth handle.
          await this.revoke();
          return reject(401);
        }
      }
      if (this.#started && (!input || credential !== this.#credential)) {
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
      if ((request.method === 'GET' || request.url === origin + panelPath) && input?.startsWith('__Host-sm-admin=') && response.status === 200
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
      const flows=target.project===productionTarget.project && target.origin===productionTarget.origin &&
        typeof env.ADMIN_PRO_FLOWS?.command==='function';
      const panelForm = (resolve(env)||flows) && url.pathname === panelPath && request.headers.has('cookie');
      const post = request.method === 'POST' && (panelForm || ['/access/login', '/access/totp', '/access/logout'].includes(url.pathname));
      if (!get && !post) return reject(404);
      if (post && (url.search || source !== origin)) return reject(403);

      const ip = trustedQuotaIp(request);
      if (post && !ip) return reject(503);
      const cookies = (request.headers.get('cookie') ?? '').split(';').map(v => v.trim());
      const found = cookies.filter(v => /^__Host-sm-(?:admin|flow)=/.test(v));
      let match = cookie.exec(found[0]);
      if (found.length > 1 || (found.length && !match)) return reject(403);
      const session = match?.[1] === '__Host-sm-admin';
      const site = request.headers.get('sec-fetch-site');
      const proof = request.headers.get(checkHeader);
      if (proof !== null) {
        if (!get || request.url !== origin + loginPath || site !== 'same-origin'
            || request.headers.has('authorization') || !/^[a-f0-9]{64}$/.test(proof)) return reject(403);
        if (session) return reject(409);
      }
      const navigation = request.headers.get('sec-fetch-mode') === 'navigate'
        && request.headers.get('sec-fetch-dest') === 'document';
      const publicArrival = get && !match && source === null && navigation && !request.headers.has('authorization');
      if (site && site !== 'same-origin' && site !== 'none' && !publicArrival) return reject(403);
      if (post && panelForm && !session) return navigation ? redirect(loginPath) : reject(403);
      if (get && url.pathname === loginPath + '/') return redirect(loginPath);
      if (get && url.pathname !== loginPath && !session) return redirect(loginPath);
      if (get && session && (url.pathname === '/' || url.pathname === '/admin')) return redirect(panelPath);

      if (!ip) return reject(503);
      const browser = navigation || request.headers.get('accept')?.split(',').some(v => v.trim() === 'text/html');
      // A late renewal must never overwrite an MFA or session cookie. Route it
      // only on login and only while the original anonymous flow still matches
      // or has expired. The owner checks the new CSRF and consumes it once.
      let renewed;
      if (proof !== null || (post && url.pathname === '/access/login' && !session)) {
        const candidates = cookies.filter(v => v.startsWith('__Host-sm-renew='));
        const next = renewal.exec(candidates[0]);
        if (candidates.length > 1 || (candidates.length && !next)) return reject(403);
        const prior = match && await digest('login:' + match[3]);
        if (next && (!match || prior === next[3]) && (proof === null || proof === await digest('login:' + next[2]))) {
          match = [next[0], '__Host-sm-flow', next[1], next[2]];
          renewed = next[3];
        } else if (proof !== null && match && prior !== proof) return reject(409);
      }
      if (post && !match) {
        return browser ? missingFlow(request, url.pathname.slice('/access/'.length), target.label) : reject(403);
      }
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
      // A late response can set only the auxiliary cookie bound to the prior
      // flow. It is ignored as soon as a different challenge or session exists.
      const freshLogin = async (anchor, asPage) => {
        headers.delete(checkHeader);
        headers.delete('cookie');
        route = crypto.randomUUID().replaceAll('-', '');
        const fresh = await serve();
        const values = fresh.headers.getSetCookie();
        const next = issued.exec(values[0]);
        if (fresh.status !== 200 || values.length !== 1 || next?.[1] !== '__Host-sm-flow'
            || !await configured(env, target)) return reject(503);
        const result = asPage ? fresh : checked(await digest('login:' + next[2]));
        result.headers.set('Set-Cookie', values[0].replace(issued, '__Host-sm-renew=' + route + '.$2.' + anchor + ';'));
        return result;
      };
      if (proof !== null) {
        if (match) {
          headers.set(checkHeader, proof);
          const check = await serve();
          if (!await configured(env, target)) return reject(503);
          if (check.status === 204) return checked(proof);
          if (check.status !== 410) return reject(check.status === 409 ? 409 : 503);
        }
        return freshLogin(renewed ?? proof, false);
      }
      let response = await serve();
      if (!await configured(env, target)) return reject(503);
      if (response.status === 410) {
        if (!browser || !get || request.url !== origin + loginPath || request.headers.has('authorization')
            || match?.[1] !== '__Host-sm-flow') return reject(409);
        return freshLogin(await digest('login:' + match[3]), true);
      }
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
        if (session && url.pathname === panelPath) {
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
        // A failed auxiliary POST has no authority to expire a primary cookie.
        if (renewed && response.status >= 400) continue;
        response.headers.append('Set-Cookie', value.replace(issued, '$1=' + route + '.$2;'));
      }
      if (renewed && response.status === 200 && values.length) {
        response.headers.append('Set-Cookie', '__Host-sm-renew=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0');
      }
      return response;
    } catch {
      return reject(503);
    }
  }
  return { AdminSession, fetch };
}
