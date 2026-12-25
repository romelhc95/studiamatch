import { randomUUID } from 'node:crypto';

export const origin = 'https://admin-lab.invalid';
export const cookieName = '__Host-sm-admin';
const idle = 30 * 60 * 1000;
const challengeLimit = 5 * 60 * 1000;
const headers = {
  'Cache-Control': 'no-store, private',
  'Content-Type': 'application/json; charset=utf-8',
  'Vary': 'Cookie, Origin',
  'X-Content-Type-Options': 'nosniff',
};

function reply(status, data, cookie) {
  const response = new Response(JSON.stringify(data), { status, headers });
  if (cookie !== undefined) {
    const age = cookie ? idle / 1000 : 0;
    response.headers.set('Set-Cookie',
      `${cookieName}=${cookie}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${age}`);
  }
  return response;
}

function cookieId(request) {
  const parts = (request.headers.get('cookie') ?? '').split(';').map(s => s.trim())
    .filter(s => s.startsWith(cookieName + '='));
  return parts.length === 1 ? parts[0].slice(cookieName.length + 1) : null;
}

const denied = () => reply(403, { phase: 'denied' });
const stale = () => reply(409, { phase: 'stale' });
const guest = () => reply(200, { phase: 'guest' });

export function createAdmin(provider, now = Date.now) {
  const sessions = new Map();

  function issue(phase, handle = null, subject = null, identity = null) {
    const id = randomUUID();
    const session = {
      phase, handle, subject, busy: false, csrf: randomUUID(),
      expires: now() + (phase === 'active' ? idle : challengeLimit),
    };
    sessions.set(id, session);
    return reply(200, { phase, csrf: session.csrf, ...identity }, id);
  }

  function current(id, session) {
    return sessions.get(id) === session && session.expires > now();
  }

  async function identity(handle, subject) {
    const verified = await provider.verifyIdentity(handle);
    if (!verified || verified.id !== subject || verified.aal !== 'aal2'
        || verified.active !== true || !['admin', 'user'].includes(verified.role)) return null;
    return { id: verified.id, name: verified.name, role: verified.role };
  }

  async function read(id, session) {
    if (!session || !current(id, session)) return guest();
    if (session.busy) return stale();
    if (session.phase !== 'active') return reply(200, { phase: session.phase, csrf: session.csrf });
    const verified = await identity(session.handle, session.subject).catch(() => null);
    // Reads never write cookies, renew activity or close a different session.
    if (!current(id, session) || session.busy) return stale();
    if (!verified) {
      sessions.delete(id);
      return denied();
    }
    return reply(200, { phase: 'active', csrf: session.csrf, ...verified });
  }

  async function change(action, id, session, data) {
    if (!current(id, session) || session.busy) return stale();
    session.busy = true;
    try {
      if (action === 'logout') {
        if (session.handle) await provider.close(session.handle);
        if (!current(id, session)) return stale();
        sessions.delete(id);
        return reply(200, { phase: 'guest' }, '');
      }
      if (action === 'login' && typeof data.account === 'string') {
        if (session.handle) await provider.close(session.handle);
        if (!current(id, session)) return stale();
        sessions.delete(id);
        const pending = await provider.open(data.account);
        if (!pending?.id || !pending.handle || pending.totp !== true) return denied();
        return issue('totp', pending.handle, pending.id);
      }
      if (action === 'totp' && session.phase === 'totp' && typeof data.confirm === 'boolean') {
        const accepted = await provider.confirmTotp(session.handle, data.confirm);
        if (!current(id, session)) return stale();
        if (!accepted) return denied();
        const verified = await identity(session.handle, session.subject);
        if (!current(id, session)) return stale();
        sessions.delete(id);
        if (!verified) {
          await provider.close(session.handle);
          return denied();
        }
        return issue('active', session.handle, session.subject, verified);
      }
      return denied();
    } finally {
      session.busy = false;
    }
  }

  return async function handle(request) {
    try {
      for (const [id, session] of sessions) {
        if (session.expires <= now()) sessions.delete(id);
      }
      const url = new URL(request.url);
      if (url.origin !== origin || url.search) return denied();
      const id = cookieId(request);
      const session = sessions.get(id);
      if (request.method === 'GET' && url.pathname === '/access/session') {
        return await read(id, session);
      }
      if (request.method !== 'POST' || request.headers.get('origin') !== origin
          || request.headers.get('content-type') !== 'application/json') return denied();
      const data = await request.json();
      if (!data || typeof data !== 'object' || Array.isArray(data)) return denied();
      if (url.pathname === '/access/start') {
        if (request.headers.get('x-admin-start') !== '1' || Object.keys(data).length
            || (session && current(id, session))) return denied();
        return issue('guest');
      }
      if (!session || !current(id, session) || request.headers.get('x-csrf') !== session.csrf) {
        return denied();
      }
      const action = url.pathname.slice('/access/'.length);
      const fields = { login: 'account', totp: 'confirm', logout: null };
      if (!Object.hasOwn(fields, action) || url.pathname !== '/access/' + action
          || Object.keys(data).length !== (fields[action] ? 1 : 0)
          || (fields[action] && !Object.hasOwn(data, fields[action]))) return denied();
      return await change(action, id, session, data);
    } catch {
      return denied();
    }
  };
}
