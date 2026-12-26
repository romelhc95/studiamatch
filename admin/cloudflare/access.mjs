import { accessError, formPage } from './access-forms.mjs';
import { certificationTarget } from './targets.mjs';
import { durableSessions, privateSessions } from './session.mjs';

/** @type {string} */
export const origin = certificationTarget.origin;
/** @type {string} */
const defaultLabel = certificationTarget.label;
const flowName = '__Host-sm-flow';
const sessionName = '__Host-sm-admin';
const fiveMinutes = 300000;
export const loginPath = '/admin/login';
export const panelPath = '/admin/';

export function redirect(path) {
  const response = empty(303);
  response.headers.set('Location', path);
  return response;
}
const fields = {
  login: ['csrf', 'email', 'password'],
  totp: ['csrf', 'code'],
  logout: ['csrf'],
};

function empty(status) {
  return new Response(null, { status, headers: { 'Cache-Control': 'no-store, private' } });
}

const hex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
async function hash(value) {
  return hex(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value))));
}

function cookie(header, name) {
  const matches = header.split(';').map(part => part.trim()).filter(part => part.startsWith(name + '='));
  if (!matches.length) return null;
  const token = matches[0].slice(name.length + 1);
  if (matches.length !== 1 || !/^[a-f0-9]{64}$/.test(token)) return false;
  return token;
}

async function ticket(action) {
  const token = hex(crypto.getRandomValues(new Uint8Array(32)));
  return { token, key: 'flow:' + await hash(token), csrf: await hash(action + ':' + token) };
}

function setFlow(response, token) {
  response.headers.append('Set-Cookie', flowName + '=' + token +
    '; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=' + (token ? 300 : 0));
  return response;
}

async function parseForm(request, expected) {
  const type = request.headers.get('content-type')?.split(';')[0].trim().toLowerCase();
  if (type !== 'application/x-www-form-urlencoded' || !request.body) return null;
  const reader = request.body.getReader();
  let size = 0;
  let text = '';
  const decoder = new TextDecoder('utf-8', { fatal: true });
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > 4096) {
      await reader.cancel();
      return null;
    }
    text += decoder.decode(value, { stream: true });
  }
  const form = new URLSearchParams(text + decoder.decode());
  if (form.size !== expected.length || !expected.every(key => form.has(key))) return null;
  return form;
}

// The provider owns the private handles. put(key, handle, expiresAt) must enforce
// the absolute deadline in epoch milliseconds, even without another request.
// expire(time) must remove every expired reference and return true on success.
// get/take must never return expired handles. Expiration is local to the provider.
export function createAccess({ transaction, adapter, provider, sessionPort, quota, now = Date.now, waitUntil,
  expectedOrigin = origin, label = defaultLabel } = {}) {
  const ready = typeof transaction === 'function'
    && (quota === undefined || (typeof quota?.login === 'function' && typeof quota?.mfa === 'function'))
    && (sessionPort === undefined || (typeof sessionPort === 'function'
      && typeof adapter?.verifyIdentityResult === 'function'))
    && ['open', 'confirmTotp', 'verifyIdentity', 'close'].every(key => typeof adapter?.[key] === 'function')
    && ['put', 'get', 'take', 'expire'].every(key => typeof provider?.[key] === 'function');

  async function close(key) {
    const handle = await provider.take(key);
    return handle ? adapter.close(handle) : false;
  }

  async function discard(key, handle) {
    if (key) {
      try {
        await provider.take(key);
      } catch {
        // The provider can be offline even when the adapter can invalidate the handle.
      }
    }
    await adapter.close(handle);
  }

  const sessions = sessionPort ? durableSessions({ sessionPort, provider, adapter, now }) : privateSessions({
    transaction, now, signOut: close,
    async verifyIdentity(key) {
      const handle = await provider.get(key);
      return handle ? adapter.verifyIdentity(handle) : null;
    },
  });

  function claim(key, action) {
    return transaction(tx => {
      const row = tx.get(key);
      if (!row) return null;
      if (row.expires <= now()) {
        tx.remove(key);
        return null;
      }
      if (row.revision !== 0) return null;
      if (action === 'login' ? row.binding !== 'login' : !row.binding.startsWith('totp:')) return null;
      tx.advance(key);
      return { binding: row.binding, expires: row.expires, revision: row.revision + 1 };
    });
  }

  function current(tx, key, claimed) {
    const row = tx.get(key);
    return row?.revision === claimed.revision && row.expires === claimed.expires
      && row.binding === claimed.binding && now() < row.expires;
  }

  function finish(tx, key, claimed) {
    if (!current(tx, key, claimed)) return false;
    tx.remove(key);
    return true;
  }

  function retire(key, claimed) {
    transaction(tx => {
      const row = tx.get(key);
      if (row?.revision === claimed.revision && row.expires === claimed.expires
          && row.binding === claimed.binding) tx.remove(key);
    });
  }

  async function closePending(handle) {
    // Only a positive acknowledgement confirms remote revocation. An uncertain
    // result never restores local access or schedules a retry.
    const settled = Promise.resolve(adapter.close(handle)).then(ok => ok === true, () => false);
    if (waitUntil) waitUntil(settled);
    else await settled;
  }

  async function beginLogin(flow) {
    const next = await ticket('login');
    const old = flow && 'flow:' + await hash(flow);
    transaction(tx => {
      const time = now();
      if (old) tx.remove(old);
      tx.expire(time);
      tx.insert(next.key, { binding: 'login', expires: time + fiveMinutes, revision: 0 });
    });
    if (old) await close(old).catch(() => false);
    return next;
  }

  async function login(key, form, request) {
    const email = form.get('email').trim();
    const password = form.get('password');
    form.delete('password');
    const claimed = email && email.length <= 254 && password && claim(key, 'login');
    if (!claimed) return empty(403);
    if (quota) {
      let admission;
      try {
        admission = await quota.login(request, email);
      } catch {
        admission = null;
      }
      if (admission !== true || !transaction(tx => current(tx, key, claimed))) {
        retire(key, claimed);
        return admission instanceof Response ? admission : empty(503);
      }
    }
    const pending = await adapter.open({ email, password });
    if (!pending?.handle || !pending.id || pending.totp !== true) {
      retire(key, claimed);
      return empty(401);
    }
    let next;
    let committed = false;
    try {
      next = await ticket('totp');
      const binding = 'totp:' + await hash(next.token + ':' + pending.id);
      const expires = now() + fiveMinutes;
      if (await provider.put(next.key, pending.handle, expires) !== true) return empty(503);
      committed = transaction(tx => {
        if (now() >= expires || !finish(tx, key, claimed)) return false;
        tx.insert(next.key, { binding, expires, revision: 0 });
        return true;
      });
      if (!committed) return empty(409);
      return setFlow(formPage('totp', next.csrf, undefined, label), next.token);
    } finally {
      if (!committed) {
        retire(key, claimed);
        await discard(next?.key, pending.handle);
      }
    }
  }

  function authenticated(response) {
    if (response.status !== 204) return response;
    const next = redirect(panelPath);
    next.headers.set('Set-Cookie', response.headers.get('Set-Cookie'));
    return setFlow(next, '');
  }

  async function confirm(key, token, form) {
    const code = form.get('code');
    form.delete('code');
    const claimed = /^[0-9]{6}$/.test(code) && claim(key, 'totp');
    if (!claimed) return empty(403);
    const handle = await provider.take(key);
    if (!handle) {
      retire(key, claimed);
      return empty(401);
    }
    if (quota) {
      let admission;
      let matched = false;
      try {
        admission = await quota.mfa(handle, async subject => {
          const binding = 'totp:' + await hash(token + ':' + subject);
          matched = claimed.binding === binding && transaction(tx => current(tx, key, claimed));
          return matched;
        });
      } catch {
        admission = null;
      }
      if (admission !== true || !matched || !transaction(tx => current(tx, key, claimed))) {
        try {
          retire(key, claimed);
        } finally {
          await closePending(handle);
        }
        return admission instanceof Response ? admission : empty(503);
      }
    }
    let bound;
    let created = false;
    let issued = false;
    let transferred = false;
    try {
      if (await adapter.confirmTotp(handle, code) !== true) return empty(401);
      async function verify() {
        const identity = await adapter.verifyIdentity(handle);
        if (!identity || claimed.binding !== 'totp:' + await hash(token + ':' + identity.id)) return null;
        return identity;
      }
      if (sessionPort) {
        transferred = true;
        const response = await sessions.issue(handle, verify, () => transaction(tx => finish(tx, key, claimed)));
        return authenticated(response);
      }
      const pending = privateSessions({
        now,
        async verifyIdentity(sessionKey) {
          const identity = await verify();
          if (!identity) return null;
          bound = sessionKey;
          return identity;
        },
        transaction(work) {
          return transaction(tx => {
            if (!finish(tx, key, claimed)) throw new Error('expired');
            return work(tx);
          });
        },
      });
      const response = await pending.issue();
      if (response.status !== 204) return response;
      created = true;
      // Keep the cookie private until the provider accepts the exact stored deadline.
      const expires = transaction(tx => tx.get(bound)?.expires);
      if (!Number.isSafeInteger(expires) || expires <= now()
          || await provider.put(bound, handle, expires) !== true || expires <= now()) return empty(503);
      issued = true;
      return authenticated(response);
    } finally {
      if (!issued) retire(key, claimed);
      if (!issued && !transferred) {
        try {
          if (created) transaction(tx => tx.remove(bound));
        } finally {
          await discard(created ? bound : null, handle);
        }
      }
    }
  }

  return async function access(request, replacement = false) {
    if (!ready) return empty(503);
    try {
      const url = new URL(request.url);
      const source = request.headers.get('origin');
      const site = request.headers.get('sec-fetch-site');
      if (url.origin !== expectedOrigin || url.search || url.hash || (source !== null && source !== expectedOrigin)
          || (site && site !== 'same-origin' && site !== 'none')) return empty(403);
      const header = request.headers.get('cookie') ?? '';
      const flow = cookie(header, flowName);
      const session = cookie(header, sessionName);
      if (flow === false || session === false || (flow && session)) return empty(403);
      if (await provider.expire(now()) !== true) return empty(503);
      if (request.method === 'GET' && url.pathname === loginPath) {
        if (session) {
          // Visiting the login page alone must not discard an active session.
          if (!await provider.get(await hash(session))) {
            await sessions.revoke(header);
            return empty(401);
          }
          return formPage('login', await hash('login:' + session), undefined, label);
        }
        const next = await beginLogin(flow);
        return setFlow(formPage('login', next.csrf, undefined, label), next.token);
      }
      if (request.method === 'GET' && url.pathname === panelPath) {
        if (!session) return redirect(loginPath);
        const result = await sessions.read(header);
        if (!sessionPort && result.status === 401) await close(await hash(session)).catch(() => false);
        if (result.status !== 200) return result;
        const { role } = await result.json();
        if (role !== 'admin' && quota) return empty(401);
        return formPage('logout', await hash('logout:' + session), role, label);
      }
      if (request.method !== 'POST' || source !== expectedOrigin) return empty(403);
      const action = url.pathname.slice('/access/'.length);
      if (!Object.hasOwn(fields, action) || url.pathname !== '/access/' + action) return empty(404);
      const token = action === 'logout' ? session : action === 'login' ? flow ?? session : flow;
      if (!token) return empty(403);
      const form = await parseForm(request, fields[action]);
      if (!form || form.get('csrf') !== await hash(action + ':' + token)) return empty(403);
      const html = request.headers.get('accept')?.split(',').some(value => value.trim() === 'text/html');
      if (action === 'logout') {
        const { response, settled } = await sessions.revoke(header);
        if (settled && waitUntil) waitUntil(settled);
        if (response.status === 204 && response.headers.has('set-cookie') && html) {
          // Only the local session is closed. Never claim remote acknowledgement.
          const next = redirect(loginPath);
          next.headers.set('Set-Cookie', response.headers.get('Set-Cookie'));
          return next;
        }
        return response;
      }
      let key = 'flow:' + await hash(token);
      if (action === 'login' && session) {
        if (!html || !form.get('email').trim() || form.get('email').length > 254 || !form.get('password')) return empty(403);
        // The old owner must close before a new owner can process the credentials.
        if (!replacement) {
          const { response, settled } = await sessions.revoke(header);
          if (settled && waitUntil) waitUntil(settled);
          return response.status === 204 && response.headers.has('Set-Cookie') ? response : empty(401);
        }
        key = (await beginLogin(null)).key;
      }
      const result = action === 'login' ? await login(key, form, request) : await confirm(key, token, form);
      // Only a validated form submission may clear the failed flow. Keep stale and
      // malformed requests from changing a newer session or its cookies.
      if (html && [401, 429, 503].includes(result.status)) return setFlow(accessError(result, label), '');
      return result;
    } catch {
      return empty(503);
    }
  };
}
