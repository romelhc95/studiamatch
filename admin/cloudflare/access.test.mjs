import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createHash } from 'node:crypto';
import { supabaseAdapter } from '../supabase-adapter.js';
import { createAccess, origin } from './access.mjs';

const login = { email: 'a@example.invalid', password: 'dato-ficticio' };
const totp = { code: '000000' };
const ok = data => ({ data, error: null });

function fixture() {
  const rows = new Map();
  const handles = new Map();
  const deadlines = new Map();
  const calls = [];
  const jobs = [];
  let time = 1000;
  const state = { signature: 'verified', quota: 'consumed', level: 'aal2', active: true };
  const transaction = work => {
    const copy = new Map(rows);
    const result = work({
      get: key => copy.get(key),
      insert(key, row) {
        assert.ok(!copy.has(key));
        copy.set(key, row);
      },
      remove: key => copy.delete(key),
      advance: key => copy.set(key, { ...copy.get(key), revision: copy.get(key).revision + 1 }),
      expire: now => {
        for (const [key, row] of copy) if (row.expires <= now) copy.delete(key);
      },
    });
    rows.clear();
    for (const pair of copy) rows.set(...pair);
    return result;
  };
  const provider = {
    expire(at) {
      for (const [key, expires] of deadlines) {
        if (expires > at) continue;
        deadlines.delete(key);
        handles.delete(key);
      }
      return true;
    },
    async put(key, handle, expires) {
      if (!Number.isSafeInteger(expires) || expires <= time || handles.has(key)) return false;
      deadlines.set(key, expires);
      handles.set(key, handle);
      return true;
    },
    async get(key) {
      provider.expire(time);
      return handles.get(key);
    },
    async take(key) {
      provider.expire(time);
      const handle = handles.get(key);
      deadlines.delete(key);
      handles.delete(key);
      return handle;
    },
  };

  const adapter = supabaseAdapter(() => {
    let user;
    return { auth: {
      async signInWithPassword(input) {
        calls.push('open');
        if (input.password !== login.password) return { error: {}, data: null };
        user = { id: input.email === login.email ? 'A' : 'B' };
        if (state.loginDelay) await state.loginDelay();
        return ok({ user, session: { user } });
      },
      getUser: () => ok({ user }),
      async signOut() {
        calls.push('close');
        if (state.exitDelay) await state.exitDelay();
        return { error: state.exitError ?? null };
      },
      mfa: {
        listFactors: () => ok({ totp: [{ id: 'factor', status: 'verified', factor_type: 'totp' }] }),
        challenge: () => ok({ id: 'challenge', type: 'totp' }),
        async verify({ code }) {
          calls.push('verify');
          if (state.mfaDelay) await state.mfaDelay();
          return code === totp.code ? ok({ user }) : { data: null, error: {} };
        },
        getAuthenticatorAssuranceLevel: () => ok({ currentLevel: state.level }),
      },
    } };
  }, async request => {
    calls.push('signed-role');
    if (state.roleDelay) await state.roleDelay();
    return {
      operation: request.operation, subject: request.subject, requestId: request.requestId,
      signature: state.signature, quota: { subject: request.subject, status: state.quota },
      role: state.active ? (request.subject === 'A' ? 'admin' : 'user') : 'authenticated',
    };
  });
  const server = overrides => createAccess({
    adapter, provider, transaction, now: () => time, waitUntil: job => jobs.push(job), ...overrides,
  });
  function advance(ms) {
    time += ms;
    // A clock tick runs the provider's expiry even when the server receives no request.
    provider.expire(time);
  }
  return { server, state, rows, handles, deadlines, calls, jobs, advance, provider };
}

function hold() {
  let release, mark;
  const started = new Promise(resolve => { mark = resolve; });
  const gate = new Promise(resolve => { release = resolve; });
  return { started, release, pause: () => { mark(); return gate; } };
}

const get = (server, cookie = '') => server(new Request(origin, { headers: { cookie } }));
const post = (server, name, entry, fields, headers = {}, url = origin + '/access/' + name) =>
  server(new Request(url, {
    method: 'POST',
    headers: { origin, cookie: entry.cookie, ...headers },
    body: new URLSearchParams({ csrf: entry.csrf, ...fields }),
  }));

function check(response, status, setCookie = false) {
  assert.equal(response.status, status);
  assert.equal(response.headers.has('set-cookie'), setCookie);
  assert.match(response.headers.get('cache-control'), /no-store/);
  if (status !== 200) assert.equal(response.body, null);
}

async function readPage(response, action, cookie) {
  check(response, 200, !cookie);
  const html = await response.text();
  const csrf = html.match(/name="csrf" value="([a-f0-9]{64})"/)[1];
  const style = html.match(/<style>([\s\S]+)<\/style>/)[1];
  const digest = createHash('sha256').update(style).digest('base64');
  const csp = response.headers.get('content-security-policy');
  assert.ok(csp.includes("style-src 'sha256-" + digest + "'"));
  assert.ok(csp.includes("form-action 'self'"));
  assert.ok(csp.includes("frame-ancestors 'none'"));
  assert.match(html, new RegExp('method="post" action="/access/' + action + '"'));
  assert.ok(!html.includes(login.password) && !html.includes(login.email));
  assert.doesNotMatch(html, /<script|<iframe|<img|<link/i);
  if (!cookie) {
    const value = response.headers.get('set-cookie');
    assert.match(value, /^__Host-sm-flow=[a-f0-9]{64}; Path=\/; Secure; HttpOnly; SameSite=Strict; Max-Age=300$/);
    cookie = value.split(';')[0];
  }
  assert.ok(!html.includes(cookie.split('=')[1]));
  return { cookie, csrf, html };
}

async function start(server, credentials = login) {
  const guest = await readPage(await get(server), 'login');
  const pending = await readPage(await post(server, 'login', guest, credentials), 'totp');
  assert.notEqual(guest.cookie, pending.cookie);
  return pending;
}

async function finish(server, pending) {
  const result = await post(server, 'totp', pending, totp);
  check(result, 303, true);
  assert.equal(result.headers.get('location'), '/');
  const [session, cleared] = result.headers.getSetCookie();
  assert.match(session, /^__Host-sm-admin=[a-f0-9]{64}; Path=\/; HttpOnly; Secure; SameSite=Strict; Max-Age=1800$/);
  assert.match(cleared, /^__Host-sm-flow=; .*Max-Age=0$/);
  return session.split(';')[0];
}

test('formularios separados, acceso tras MFA y continuidad con otra instancia', async () => {
  const f = fixture();
  const guest = await readPage(await get(f.server()), 'login');
  assert.match(guest.html, /type="password"/);
  assert.doesNotMatch(guest.html, /name="code"/);
  const pending = await readPage(await post(f.server(), 'login', guest, login), 'totp');
  assert.match(pending.html, /name="code"/);
  assert.doesNotMatch(pending.html, /name="password"|name="email"/);
  check(await post(f.server(), 'login', guest, login), 403);
  assert.deepEqual(f.calls, ['open']);
  const session = await finish(f.server(), pending);
  assert.deepEqual(f.calls, ['open', 'verify', 'signed-role', 'signed-role']);
  check(await post(f.server(), 'totp', pending, totp), 403);
  const page = await readPage(await get(f.server(), session), 'logout', session);
  assert.match(page.html, /Administrador/);
  assert.equal(f.handles.size, 1);
  assert.equal(f.rows.size, 1);
  assert.ok(!JSON.stringify([...f.rows]).includes(login.password));
  assert.ok(!JSON.stringify([...f.rows]).includes(login.email));
  assert.ok(!JSON.stringify([...f.rows]).includes(session.split('=')[1]));
  const done = await post(f.server(), 'logout', page, {});
  check(done, 204, true);
  assert.match(done.headers.get('set-cookie'), /Max-Age=0$/);
  assert.equal(await f.jobs[0], true);
  assert.equal(f.handles.size, 0);
  assert.equal(f.rows.size, 0);
  check(await get(f.server(), session), 401);
  check(await post(f.server(), 'logout', page, {}), 401);
});

test('origen, ruta, formato, CSRF y cookies deben coincidir antes de autenticar', async () => {
  const f = fixture();
  const server = f.server();
  const first = await readPage(await get(server), 'login');
  const second = await readPage(await get(server), 'login');
  for (const headers of [
    { origin: 'https://otro.invalid' }, { origin: 'null' }, { 'sec-fetch-site': 'cross-site' },
    { 'content-type': 'text/plain' }, { cookie: first.cookie + '; ' + first.cookie },
  ]) {
    const result = await post(server, 'login', first, login, headers);
    check(result, 403);
  }
  check(await post(server, 'login', first, login, {}, 'https://otro.invalid/access/login'), 403);
  check(await post(server, 'login', first, login, {}, origin + '/access/login?test=1'), 403);
  check(await post(server, 'login', first, login, {}, origin + '/access/other'), 404);
  check(await post(server, 'login', { ...first, csrf: second.csrf }, login), 403);
  check(await post(server, 'login', first, { ...login, extra: 'x' }), 403);
  check(await post(server, 'login', first, { ...login, password: 'x'.repeat(4100) }), 403);
  check(await server(new Request(origin + '/access/login', {
    method: 'POST', headers: { cookie: first.cookie }, body: new URLSearchParams(login),
  })), 403);
  assert.deepEqual(f.calls, []);
  check(await post(server, 'login', first, login), 200, true);
});

test('contraseña, TOTP, AAL2, firma, cuota y rol fallidos nunca emiten sesión', async () => {
  const f = fixture();
  const guest = await readPage(await get(f.server()), 'login');
  check(await post(f.server(), 'login', guest, { ...login, password: 'error' }), 401);
  for (const change of [
    { level: 'aal1' }, { signature: 'invalid' }, { quota: 'exhausted' },
    { quota: 'unavailable' }, { active: false }, {},
  ]) {
    const attempt = fixture();
    const pending = await start(attempt.server());
    Object.assign(attempt.state, change);
    const code = Object.keys(change).length ? totp : { code: '111111' };
    check(await post(attempt.server(), 'totp', pending, code), 401);
    check(await post(attempt.server(), 'totp', pending, totp), 403);
    assert.equal(attempt.handles.size, 0);
  }
});

test('sin proveedor o sin el handle de la sesión el servidor falla cerrado', async () => {
  const f = fixture();
  check(await get(f.server({ provider: undefined })), 503);
  check(await get(f.server({ adapter: null })), 503);
  check(await get(f.server({ provider: { ...f.provider, expire: undefined } })), 503);
  check(await get(f.server({ provider: { ...f.provider, expire: () => false } })), 503);
  const pending = await start(f.server());
  check(await post(f.server({ provider: undefined }), 'totp', pending, totp), 503);
  const session = await finish(f.server(), pending);
  check(await get(f.server({ provider: undefined }), session), 503);
  f.handles.clear();
  check(await get(f.server(), session), 401);
  assert.equal(f.rows.size, 0);
});

test('la identidad del reto debe ser la misma al emitir la cookie', async () => {
  const f = fixture();
  const a = await start(f.server());
  const b = await start(f.server(), { ...login, email: 'b@example.invalid' });
  const [keyA, keyB] = f.handles.keys();
  f.handles.set(keyA, f.handles.get(keyB));
  check(await post(f.server(), 'totp', a, totp), 401);
  check(await post(f.server(), 'totp', b, totp), 401);
});

test('el reto caduca y dos envíos del mismo formulario solo producen una sesión', async () => {
  const f = fixture();
  const pending = await start(f.server());
  f.advance(300000);
  assert.equal(f.handles.size, 0);
  check(await post(f.server(), 'totp', pending, totp), 403);
  const current = await start(f.server());
  const results = await Promise.all([0, 1].map(() => post(f.server(), 'totp', current, totp)));
  assert.deepEqual(results.map(r => r.status).sort(), [303, 403]);
  assert.equal(results.filter(r => r.headers.has('set-cookie')).length, 1);
  assert.equal(f.calls.filter(c => c === 'verify').length, 1);
});

test('el proveedor retira el reto vencido sin petición y conserva otro reto vigente', async () => {
  const f = fixture();
  const a = await start(f.server());
  const [keyA] = f.handles.keys();
  assert.equal(f.deadlines.get(keyA), f.rows.get(keyA).expires);
  f.advance(1);
  const b = await start(f.server(), { ...login, email: 'b@example.invalid' });
  const [, keyB] = f.handles.keys();
  f.advance(299998);
  assert.equal(f.handles.size, 2);
  f.advance(1);
  assert.equal(f.handles.has(keyA), false);
  assert.equal(f.deadlines.has(keyA), false);
  assert.equal(f.handles.has(keyB), true);
  assert.equal(f.calls.includes('close'), false);
  check(await post(f.server(), 'totp', a, totp), 403);
  const session = await finish(f.server(), b);
  const view = await readPage(await get(f.server(), session), 'logout', session);
  assert.match(view.html, /Editor/);
});

test('vencimiento de sesión sin actividad y aislamiento de la sesión posterior', async () => {
  const f = fixture();
  const a = await finish(f.server(), await start(f.server()));
  const [keyA] = f.handles.keys();
  assert.equal(f.deadlines.get(keyA), f.rows.get(keyA).expires);
  f.advance(1);
  const b = await finish(f.server(), await start(f.server(), { ...login, email: 'b@example.invalid' }));
  const [, keyB] = f.handles.keys();
  f.advance(1799998);
  check(await get(f.server(), a), 200);
  assert.equal(f.deadlines.get(keyA), f.rows.get(keyA).expires);
  f.advance(1);
  assert.equal(f.handles.has(keyA), false);
  assert.equal(f.deadlines.has(keyA), false);
  assert.equal(f.handles.has(keyB), true);
  assert.equal(f.calls.includes('close'), false);
  check(await get(f.server(), a), 401);
  check(await get(f.server(), b), 200);
  f.advance(1);
  assert.equal(f.handles.size, 0);
  check(await get(f.server(), b), 401);
});

test('si el proveedor no acepta el vencimiento, se revierte el alta sin cookie', async () => {
  const f = fixture();
  const pending = await start(f.server());
  const server = f.server({ provider: { ...f.provider, put: () => false } });
  check(await post(server, 'totp', pending, totp), 503);
  assert.equal(f.handles.size, 0);
  assert.equal(f.rows.size, 0);
});

test('un nuevo inicio cancela una confirmación tardía y preserva la sesión posterior', async () => {
  const f = fixture();
  const pending = await start(f.server());
  const gate = hold();
  f.state.mfaDelay = gate.pause;
  const late = post(f.server(), 'totp', pending, totp);
  await gate.started;
  delete f.state.mfaDelay;
  const guest = await readPage(await get(f.server(), pending.cookie), 'login');
  const next = await readPage(await post(f.server(), 'login', guest, { ...login, email: 'b@example.invalid' }), 'totp');
  const fresh = await finish(f.server(), next);
  gate.release();
  check(await late, 503);
  const view = await readPage(await get(f.server(), fresh), 'logout', fresh);
  assert.match(view.html, /Editor/);
  assert.equal(f.handles.size, 1);
  assert.equal(f.rows.size, 1);
});

test('revocación entre instancias antes de la salida y lectura anterior descartada', async () => {
  const f = fixture();
  const session = await finish(f.server(), await start(f.server()));
  const view = await readPage(await get(f.server(), session), 'logout', session);
  const readGate = hold();
  const exitGate = hold();
  f.state.roleDelay = readGate.pause;
  const stale = get(f.server(), session);
  await readGate.started;
  delete f.state.roleDelay;
  f.state.exitDelay = exitGate.pause;
  f.state.exitError = { message: 'simulado' };
  check(await post(f.server(), 'logout', view, { csrf: 'incorrecto' }), 403);
  check(await post(f.server(), 'logout', view, {}), 204, true);
  await exitGate.started;
  check(await get(f.server(), session), 401);
  const b = await finish(f.server(), await start(f.server(), { ...login, email: 'b@example.invalid' }));
  readGate.release();
  check(await stale, 409);
  exitGate.release();
  assert.equal(await f.jobs[0], false);
  check(await post(f.server(), 'logout', view, {}), 401);
  const next = await readPage(await get(f.server(), b), 'logout', b);
  assert.match(next.html, /Editor/);
  assert.equal(f.handles.size, 1);
});

test('revocar el rol tras el acceso elimina la sesión sin mostrar datos', async () => {
  const f = fixture();
  const session = await finish(f.server(), await start(f.server()));
  f.state.active = false;
  check(await get(f.server(), session), 401);
  f.state.active = true;
  check(await get(f.server(), session), 401);
  assert.equal(f.rows.size, 0);
  assert.equal(f.handles.size, 0);
});
