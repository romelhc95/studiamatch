import assert from 'node:assert/strict';
import { createHash, createHmac } from 'node:crypto';
import { test } from 'node:test';
import { createCertificationAccess } from './free.js';
import { context } from './admin-session.fixture.mjs';
import { origin } from './access.mjs';
import worker from './worker.mjs';

const project = 'aqrldlmlszjtgpqiegaa';
const free = 'https://' + project + '.supabase.co';
const subjects = { a: '11111111-1111-4111-8111-111111111111', b: '22222222-2222-4222-8222-222222222222' };
const factor = '33333333-3333-4333-8333-333333333333';
const time = Date.parse('2026-12-25T00:00:00Z');
const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url');
const sign = (key, value) => createHmac('sha256', key).update(value).digest('hex');
const digest = cookie => createHash('sha256').update(cookie.split('=')[1]).digest('hex');
const get = (server, cookie = '') => server(new Request(origin, { headers: { cookie } }));
const post = (server, path, entry, fields) => server(new Request(origin + '/access/' + path, {
  method: 'POST', headers: { origin, cookie: entry.cookie },
  body: new URLSearchParams({ csrf: entry.csrf, ...fields }),
}));

async function page(response, cookie) {
  assert.equal(response.status, 200);
  assert.match(response.headers.get('cache-control'), /no-store/);
  const html = await response.text();
  return { html, cookie: cookie ?? response.headers.get('set-cookie').split(';')[0],
    csrf: html.match(/name="csrf" value="([a-f0-9]{64})"/)[1] };
}

function denied(response, status) {
  assert.equal(response.status, status);
  assert.equal(response.body, null);
  assert.equal(response.headers.has('set-cookie'), false);
  assert.match(response.headers.get('cache-control'), /no-store/);
}

async function pending(server, name = 'a') {
  const entry = await page(await get(server));
  return page(await post(server, 'login', entry, { email: name + '@example.invalid', password: 'ficticia' }));
}

const finish = (server, entry) => post(server, 'totp', entry, { code: '000000' });

async function login(server, name) {
  const result = await finish(server, await pending(server, name));
  assert.equal(result.status, 303);
  const cookie = result.headers.getSetCookie()[0];
  assert.match(cookie, /^__Host-sm-admin=[a-f0-9]{64}; Path=\/; HttpOnly; Secure; SameSite=Strict; Max-Age=1800$/);
  return cookie.split(';')[0];
}

function fixture(t) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = { now: time, level: 'aal2', quota: 200, role: 'admin' };
  t.mock.method(Date, 'now', () => state.now);
  const external = t.mock.method(globalThis, 'fetch', () => { throw new Error('Externo'); });
  t.after(() => assert.equal(external.mock.callCount(), 0));
  const objects = new Map();
  const counters = [];
  const requests = [];
  const sessions = new Map();
  const nonces = new Set();
  const env = {
    SUPABASE_FREE_URL: free,
    SUPABASE_FREE_PUBLISHABLE_KEY: 'sb_publishable_' + 'f'.repeat(32),
    ADMIN_RPC_SIGNING_KEY_ID: 'prueba-1',
    ADMIN_RPC_SIGNING_VALID_UNTIL: '2026-12-26T00:00:00Z',
    ADMIN_RPC_SIGNING_SECRET: 'a'.repeat(64),
    ADMIN_QUOTA_SECRET: 'b'.repeat(64),
    ADMIN_SESSION_SECRET: 'c'.repeat(64),
    ADMIN_SESSIONS: {
      idFromName: key => key,
      get(key) {
        assert.match(key, /^[a-f0-9]{64}$/);
        if (!objects.has(key)) objects.set(key, context());
        return objects.get(key).restart();
      },
    },
    ADMIN_QUOTA: {
      async fetch(request) {
        assert.equal(request.url, 'https://admin-quota.internal/check');
        assert.equal(request.method, 'POST');
        assert.equal(request.headers.has('authorization'), false);
        const { counters: incoming } = await request.json();
        assert.equal(incoming.length, 1);
        assert.deepEqual(Object.keys(incoming[0]).sort(), ['digest', 'kind']);
        assert.equal(incoming[0].kind, 'rpc-read');
        counters.push(incoming[0].digest);
        if (state.quota === 'error') throw new Error('Cuota');
        return Response.json({ allowed: state.quota === 200 }, { status: state.quota });
      },
    },
  };

  function session(id, aal) {
    // Synthetic SDK response, never sent to a provider.
    const user = { id, factors: [{ id: factor, factor_type: 'totp', status: 'verified' }] };
    const access_token = encode({ test: true }) + '.' + encode({ sub: id, aal }) + '.fixture';
    const data = { user, access_token, refresh_token: 'fixture', token_type: 'bearer', expires_in: 3600 };
    sessions.set('Bearer ' + access_token, data);
    return Response.json(data);
  }

  async function transport(request) {
    const url = new URL(request.url);
    const headers = request.headers;
    requests.push(url.pathname);
    assert.equal(url.origin, free);
    assert.equal(request.redirect, 'error');
    assert.equal(request.cache, 'no-store');
    assert.equal(headers.get('apikey'), env.SUPABASE_FREE_PUBLISHABLE_KEY);
    if (url.pathname === '/auth/v1/token') {
      assert.equal(url.search, '?grant_type=password');
      const { email } = await request.json();
      return session(subjects[email[0]], 'aal1');
    }
    const current = sessions.get(headers.get('authorization'));
    const subject = current.user.id;
    if (url.pathname === '/auth/v1/user') {
      return Response.json(state.other ? { ...current.user, id: subjects.b } : current.user);
    }
    if (url.pathname === '/auth/v1/logout') return new Response(null, { status: 204 });
    if (url.pathname === '/auth/v1/factors/' + factor + '/challenge') {
      return Response.json({ id: 'challenge', type: 'totp' });
    }
    if (url.pathname === '/auth/v1/factors/' + factor + '/verify') {
      const data = await request.json();
      assert.deepEqual(data, { code: '000000', challenge_id: 'challenge' });
      return session(subject, state.level);
    }
    assert.equal(request.url, free + '/rest/v1/rpc/admin_signed_rpc');
    assert.equal(request.method, 'POST');
    assert.deepEqual(await request.json(), {
      p_rpc_name: 'admin_current_user_role', p_args: {}, p_signed_payload: '{}',
    });
    const header = suffix => headers.get('x-studiamatch-admin-rpc-' + suffix);
    const nonce = header('nonce');
    const issued = String(Math.floor(state.now / 1000));
    assert.equal(header('actor'), subject);
    assert.equal(header('issued-at'), issued);
    assert.equal(header('key-id'), env.ADMIN_RPC_SIGNING_KEY_ID);
    assert.match(nonce, /^[a-f0-9-]{14}4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
    assert.equal(nonces.has(nonce), false);
    nonces.add(nonce);
    const suffix = [subject, issued, nonce, env.ADMIN_RPC_SIGNING_KEY_ID].join('\n');
    const base = project + '\nPOST\nadmin_signed_rpc\n';
    assert.equal(header('signature'), sign(env.ADMIN_RPC_SIGNING_SECRET,
      'studiamatch-admin-rpc-v1\n' + base + suffix));
    assert.equal(header('payload-signature'), sign(env.ADMIN_RPC_SIGNING_SECRET,
      'studiamatch-admin-rpc-payload-v1\n' + base + 'admin_current_user_role\n' + suffix + '\n{}'));
    assert.equal(counters.at(-1), sign(env.ADMIN_QUOTA_SECRET, 'rpc-read:' + subject));
    if (state.pause) await state.pause();
    if (state.reject) return Response.json({ error: 'invalid_signature' }, { status: 403 });
    return Response.json(state.role);
  }

  const server = (settings = env) => createCertificationAccess(settings, transport);
  return { env, server, state, requests, objects, counters, nonces };
}

test('el Worker público sigue cerrado con configuración completa, sin tocar los bindings', async t => {
  const f = fixture(t);
  const env = new Proxy(f.env, { get() { assert.fail('El Worker público leyó la configuración'); } });
  for (const method of ['GET', 'HEAD', 'POST', 'DELETE', 'OPTIONS']) {
    for (const path of ['/', '/access/login', '/access/totp', '/access/logout']) {
      const response = await worker.fetch(new Request(origin + path, { method }), env);
      assert.equal(response.status, 503);
      assert.equal(response.headers.has('set-cookie'), false);
      assert.match(response.headers.get('cache-control'), /no-store/);
    }
  }
  assert.equal(f.objects.size, 0);
});

test('configuración incompleta, ajena, repetida o caducada cierra antes del cliente', async t => {
  const f = fixture(t);
  for (const key of Object.keys(f.env)) denied(await get(f.server({ ...f.env, [key]: undefined })), 503);
  for (const patch of [
    { SUPABASE_FREE_URL: 'https://otro.supabase.co' },
    { SUPABASE_FREE_URL: free + '/auth/v1' },
    { SUPABASE_FREE_PUBLISHABLE_KEY: 'sb_secret_ficticia' },
    { ADMIN_RPC_SIGNING_SECRET: 'a'.repeat(63) },
    { ADMIN_SESSION_SECRET: f.env.ADMIN_QUOTA_SECRET },
    { ADMIN_RPC_SIGNING_KEY_ID: 'x'.repeat(33) },
    { ADMIN_RPC_SIGNING_VALID_UNTIL: 'infinity' },
    { ADMIN_RPC_SIGNING_VALID_UNTIL: '2027-02-30T00:00:00Z' },
    { ADMIN_RPC_SIGNING_VALID_UNTIL: new Date(time).toISOString() },
  ]) denied(await get(f.server({ ...f.env, ...patch })), 503);
  assert.equal(f.requests.length, 0);
  assert.equal(f.counters.length, 0);
});

test('SDK oficial, AAL2, doble firma y cuota por sujeto en cada verificación', async t => {
  const f = fixture(t);
  const server = f.server();
  const a = await login(server);
  f.state.role = 'user';
  const b = await login(server, 'b');
  assert.match((await page(await get(server, b), b)).html, /Editor/);
  f.state.role = 'admin';
  const view = await page(await get(server, a), a);
  assert.match(view.html, /Administrador/);
  assert.ok(!view.html.includes(subjects.a));
  assert.equal(f.nonces.size, 6);
  assert.deepEqual(f.counters, ['a', 'a', 'b', 'b', 'b', 'a'].map(
    name => sign(f.env.ADMIN_QUOTA_SECRET, 'rpc-read:' + subjects[name])));
  const row = f.objects.get(digest(a)).row();
  assert.deepEqual(Object.keys(row).sort(), ['binding', 'expires', 'phase', 'revision', 'slot']);
  assert.equal(row.expires, time + 1800000);
  assert.match(row.binding, /^[a-f0-9]{64}$/);
  const jobs = [];
  const logout = await post(request => server(request, { waitUntil: job => jobs.push(job) }), 'logout', view, {});
  assert.equal(logout.status, 204);
  assert.match(logout.headers.get('set-cookie'), /Max-Age=0$/);
  assert.deepEqual(await Promise.all(jobs), [true]);
  assert.equal(f.requests.at(-1), '/auth/v1/logout');
  denied(await get(server, a), 401);
  assert.equal((await get(server, b)).status, 200);
});

test('AAL1, cambio de sujeto, cuota agotada o indisponible impiden emitir y firmar', async t => {
  const f = fixture(t);
  for (const patch of [{ level: 'aal1' }, { other: true }, { quota: 429 }, { quota: 503 }, { quota: 'error' }]) {
    Object.assign(f.state, { level: 'aal2', other: false, quota: 200 });
    const server = f.server();
    const entry = await pending(server);
    Object.assign(f.state, patch);
    denied(await finish(server, entry), 401);
  }
  assert.equal(f.nonces.size, 0);
  assert.equal(f.objects.size, 0);
  assert.equal(f.counters.length, 3);
});

test('firma rechazada o rol no vigente nunca generan una sesión', async t => {
  const f = fixture(t);
  const server = f.server();
  f.state.reject = true;
  denied(await finish(server, await pending(server)), 401);
  f.state.reject = false;
  for (const role of ['authenticated', null, { role: 'admin' }]) {
    f.state.role = role;
    denied(await finish(server, await pending(server)), 401);
  }
  assert.equal(f.objects.size, 0);
  assert.equal(f.nonces.size, 4);
});

test('el retiro de rol y el vencimiento de la firma revocan la sesión', async t => {
  const f = fixture(t);
  const server = f.server();
  const a = await login(server);
  const b = await login(server, 'b');
  f.state.role = 'authenticated';
  denied(await get(server, a), 401);
  assert.equal(f.objects.get(digest(a)).row().phase, 'closed');
  f.state.role = 'admin';
  assert.equal((await get(server, b)).status, 200);
  f.state.now = Date.parse(f.env.ADMIN_RPC_SIGNING_VALID_UNTIL);
  denied(await get(server, b), 401);
  assert.equal(f.objects.get(digest(b)).row().phase, 'closed');
});

test('reinicio sin custodia revoca en SQLite y no invalida otra cuenta', async t => {
  const f = fixture(t);
  const server = f.server();
  const a = await login(server);
  const b = await login(server, 'b');
  const restarted = f.server();
  denied(await get(restarted, a), 401);
  assert.equal(f.objects.get(digest(a)).row().phase, 'closed');
  denied(await get(server, a), 401);
  assert.equal((await get(server, b)).status, 200);
});

test('lectura tardía 409 sin datos, la vigente y la posterior conservan acceso', async t => {
  const f = fixture(t);
  const server = f.server();
  const a = await login(server);
  let release, mark;
  const started = new Promise(resolve => { mark = resolve; });
  const delayed = new Promise(resolve => { release = resolve; });
  f.state.pause = () => { mark(); return delayed; };
  const first = get(server, a);
  await started;
  f.state.pause = null;
  assert.equal((await get(server, a)).status, 200);
  release();
  denied(await first, 409);
  assert.equal((await get(server, a)).status, 200);
  assert.equal(f.objects.get(digest(a)).row().phase, 'active');
});
