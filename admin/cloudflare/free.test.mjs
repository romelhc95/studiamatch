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
const ip = '192.0.2.1';
function post(server, path, entry, fields, headers = { 'CF-Connecting-IP': ip }, ingress = true) {
  const request = new Request(origin + '/access/' + path, {
    method: 'POST', headers: { origin, cookie: entry.cookie, ...headers },
    body: new URLSearchParams({ csrf: entry.csrf, ...fields }),
  });
  if (ingress) Object.defineProperty(request, 'cf', { value: ingress === true ? { colo: 'LAB' } : ingress });
  return server(request);
}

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
  const admissions = [];
  const requests = [];
  const sessions = new Map();
  const nonces = new Set();
  const env = {
    SUPABASE_FREE_URL: free,
    SUPABASE_FREE_PUBLISHABLE_KEY: 'sb_publishable_' + 'f'.repeat(32),
    SUPABASE_FREE_PUBLISHABLE_KEY_SHA256: createHash('sha256').update('sb_publishable_' + 'f'.repeat(32)).digest('hex'),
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
        if (incoming[0].kind !== 'rpc-read') {
          admissions.push(incoming);
          if (state.admission) return state.admission();
          return Response.json({ allowed: true });
        }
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
    if (url.pathname === '/auth/v1/logout') {
      if (state.exitDelay) await state.exitDelay();
      if (state.exitError) throw new Error('Acuse incierto');
      return new Response(null, { status: 204 });
    }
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
  return { env, server, state, requests, objects, counters, admissions, nonces, transport };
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

test('el ingreso vincula IP y cuenta normalizada, y MFA usa el sujeto verificado', async t => {
  const f = fixture(t);
  const server = f.server();
  const entry = await page(await get(server));
  const pendingA = await page(await post(server, 'login', entry, {
    email: ' a@EXAMPLE.INVALID ', password: 'ficticia',
  }, { 'CF-Connecting-IP': ip, 'X-Forwarded-For': '192.0.2.9', 'X-Real-IP': '192.0.2.8' }));
  const shard = sign(f.env.ADMIN_QUOTA_SECRET, 'login-ip:' + ip);
  assert.deepEqual(f.admissions, [[
    { kind: 'login-ip', digest: shard },
    { kind: 'login-account-ip', digest: sign(f.env.ADMIN_QUOTA_SECRET, 'login-account-ip:a@example.invalid:' + ip), shard },
  ]]);
  assert.equal((await finish(server, pendingA)).status, 303);
  await login(server, 'b');
  assert.deepEqual(f.admissions[1], [{ kind: 'mfa', digest: sign(f.env.ADMIN_QUOTA_SECRET, 'mfa:' + subjects.a) }]);
  assert.deepEqual(f.admissions[2], [
    { kind: 'login-ip', digest: shard },
    { kind: 'login-account-ip', digest: sign(f.env.ADMIN_QUOTA_SECRET, 'login-account-ip:b@example.invalid:' + ip), shard },
  ]);
  assert.deepEqual(f.admissions[3], [{ kind: 'mfa', digest: sign(f.env.ADMIN_QUOTA_SECRET, 'mfa:' + subjects.b) }]);
});

test('solo se admite IP válida de ingreso directo y la representación IPv6 es canónica', async t => {
  const f = fixture(t);
  const server = f.server();
  const fields = { email: 'a@example.invalid', password: 'ficticia' };
  for (const [headers, ingress] of [
    [{ 'CF-Connecting-IP': ip }, false],
    [{ 'CF-Connecting-IP': ip }, {}],
    [{ 'CF-Connecting-IP': ip }, []],
    [{ 'CF-Connecting-IP': ip }, { colo: '' }],
    [{ 'CF-Connecting-IP': ip }, { colo: '  ' }],
    [{ 'CF-Connecting-IP': ip }, { colo: 123 }],
    [{ 'X-Forwarded-For': ip, 'X-Real-IP': ip }, true],
    [{ 'CF-Connecting-IP': ip, 'CF-Worker': 'otro.invalid' }, true],
    [{ 'CF-Connecting-IP': ip, 'CF-EW-Via': 'otro' }, true],
    ...['', '256.0.2.1', '192.0.2.01', '192.0.2.1, 192.0.2.2', ':::', 'fe80::1%eth0'].map(
      value => [{ 'CF-Connecting-IP': value }, true]),
  ]) {
    const entry = await page(await get(server));
    denied(await post(server, 'login', entry, fields, headers, ingress), 503);
  }
  assert.equal(f.requests.length, 0);
  assert.equal(f.admissions.length, 0);
  for (const value of ['2001:DB8:0:0:0:0:0:1', '2001:db8::1']) {
    const entry = await page(await get(server));
    await page(await post(server, 'login', entry, fields, { 'CF-Connecting-IP': value }));
  }
  assert.deepEqual(f.admissions[0], f.admissions[1]);
  assert.equal(f.admissions[0][0].digest, sign(f.env.ADMIN_QUOTA_SECRET, 'login-ip:2001:db8::1'));
});

test('login denegado sin Auth y MFA denegada con un solo cierre, sin reutilización del reto', async t => {
  const f = fixture(t);
  const server = f.server();
  for (const [answer, code] of [
    [() => Response.json({ allowed: false }, { status: 429, headers: { 'Retry-After': '60' } }), 429],
    [() => Response.json({ allowed: false }, { status: 503 }), 503],
    [() => { throw new Error('mensaje privado'); }, 503],
    [() => undefined, 503],
    [() => Response.json({ allowed: false }), 503],
    [() => Response.json({ allowed: 'true' }), 503],
    [() => new Response('formato inválido'), 503],
  ]) {
    const entry = await page(await get(server));
    const pendingA = await pending(server);
    const before = f.requests.length;
    const calls = f.admissions.length;
    f.state.admission = answer;
    const loginDenied = await post(server, 'login', entry, { email: 'a@example.invalid', password: 'ficticia' });
    assert.equal(f.requests.length, before);
    const mfaDenied = await finish(server, pendingA);
    denied(loginDenied, code);
    denied(mfaDenied, code);
    if (code === 429) {
      assert.equal(loginDenied.headers.get('retry-after'), '60');
      assert.equal(mfaDenied.headers.get('retry-after'), '60');
    }
    assert.deepEqual(f.requests.slice(before), ['/auth/v1/logout']);
    assert.equal(f.admissions.length, calls + 2);
    assert.equal(f.admissions[calls][0].kind, 'login-ip');
    assert.equal(f.admissions[calls + 1][0].kind, 'mfa');
    f.state.admission = null;
    denied(await finish(server, pendingA), 403);
    assert.deepEqual(f.requests.slice(before), ['/auth/v1/logout']);
  }
  assert.equal(f.objects.size, 0);
  assert.equal(f.nonces.size, 0);
});

test('el SDK espera la cuota antes del login y antes de iniciar MFA', async t => {
  const f = fixture(t);
  const server = f.server();
  const entry = await page(await get(server));
  async function pauseAdmission(submit) {
    let release, mark;
    const started = new Promise(resolve => { mark = resolve; });
    const pending = new Promise(resolve => { release = resolve; });
    f.state.admission = () => { mark(); return pending; };
    const before = f.requests.length;
    const result = submit();
    await Promise.race([started, result.then(() => assert.fail('respuesta antes de la cuota'))]);
    assert.equal(f.requests.length, before);
    f.state.admission = null;
    release(Response.json({ allowed: true }));
    return result;
  }
  const pendingA = await page(await pauseAdmission(() => post(server, 'login', entry, {
    email: 'a@example.invalid', password: 'ficticia',
  })));
  const result = await pauseAdmission(() => finish(server, pendingA));
  assert.equal(result.status, 303);
  assert.equal(f.admissions.length, 2);
});

test('SDK oficial, AAL2, doble firma y cuota por sujeto en cada verificación', async t => {
  const f = fixture(t);
  const server = f.server();
  const a = await login(server);
  const b = await login(server, 'b');
  assert.match((await page(await get(server, b), b)).html, /Administrador/);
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
  for (const role of ['user', 'authenticated', null, { role: 'admin' }]) {
    f.state.role = role;
    denied(await finish(server, await pending(server)), 401);
  }
  assert.equal(f.objects.size, 0);
  assert.equal(f.nonces.size, 5);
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

test('la cuota tardía al límite consume el reto y solo permite cerrar AAL1', async t => {
  const f = fixture(t);
  const server = f.server();
  const entry = await pending(server);
  const before = f.requests.length;
  let release, entered;
  const started = new Promise(resolve => { entered = resolve; });
  const gate = new Promise(resolve => { release = resolve; });
  f.state.admission = () => { entered(); return gate; };
  const late = finish(server, entry);
  await Promise.race([started, late.then(() => assert.fail('faltó la consulta de cuota'))]);
  const duplicates = await Promise.all(Array.from({ length: 4 }, () => finish(server, entry)));
  duplicates.forEach(response => denied(response, 403));
  assert.equal(f.admissions.filter(items => items[0].kind === 'mfa').length, 1);
  assert.equal(f.requests.length, before);
  f.state.now += 300000;
  release(Response.json({ allowed: true }));
  denied(await late, 503);
  denied(await finish(server, entry), 403);
  assert.deepEqual(f.requests.slice(before), ['/auth/v1/logout']);
  assert.equal(f.objects.size, 0);
  assert.equal(f.counters.length, 0);
  assert.equal(f.nonces.size, 0);
});

test('la cuota dentro del plazo sigue permitiendo MFA y la cuota de login tardía no inicia Auth', async t => {
  const f = fixture(t);
  const server = f.server();
  const entry = await pending(server);
  f.state.admission = () => {
    f.state.now += 299999;
    return Response.json({ allowed: true });
  };
  assert.equal((await finish(server, entry)).status, 303);
  const guest = await page(await get(server));
  const before = f.requests.length;
  f.state.admission = () => {
    f.state.now += 300000;
    return Response.json({ allowed: true });
  };
  const submit = () => post(server, 'login', guest, { email: 'a@example.invalid', password: 'ficticia' });
  denied(await submit(), 503);
  denied(await submit(), 403);
  assert.equal(f.requests.length, before);
  assert.equal(f.objects.size, 1);
});

test('el rechazo y Retry-After sobreviven al acuse incierto de cierre sin reenvío', async t => {
  const f = fixture(t);
  const server = f.server();
  const jobs = [];
  const entry = await pending(server);
  const before = f.requests.length;
  f.state.admission = () => new Response(null, { status: 429, headers: { 'Retry-After': '17' } });
  f.state.exitError = true;
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  f.state.exitDelay = () => gate;
  const response = await finish(request => server(request, { waitUntil: job => jobs.push(job) }), entry);
  denied(response, 429);
  assert.equal(response.headers.get('retry-after'), '17');
  assert.equal(jobs.length, 1);
  denied(await finish(server, entry), 403);
  release();
  assert.equal(await jobs[0], false);
  denied(await finish(server, entry), 403);
  assert.deepEqual(f.requests.slice(before), ['/auth/v1/logout']);
  assert.equal(f.objects.size, 0);
  assert.equal(f.counters.length, 0);
});

test('un contexto cf vacío corta login y MFA antes de cuota y Auth', async t => {
  const f = fixture(t);
  const server = f.server();
  const guest = await page(await get(server));
  const entry = await pending(server);
  const before = f.requests.length;
  const admissions = f.admissions.length;
  const headers = { 'CF-Connecting-IP': ip };
  for (const cf of [{}, { colo: '' }, [], { colo: null }, Object.create({ colo: 'LAB' })]) {
    denied(await post(server, 'login', guest, { email: 'a@example.invalid', password: 'ficticia' }, headers, cf), 503);
    denied(await post(server, 'totp', entry, { code: '000000' }, headers, cf), 503);
  }
  assert.equal(f.requests.length, before);
  assert.equal(f.admissions.length, admissions);
  assert.equal(f.counters.length, 0);
  assert.equal(f.objects.size, 0);
  assert.equal((await finish(server, entry)).status, 303);
});

import { directAccess } from './direct.mjs';
import { sessionClass } from './admin-session.mjs';

function direct(t) {
  const f = fixture(t);
  const edge = directAccess(sessionClass(class {}), f.transport);
  const env = { ...f.env, ADMIN_CERTIFICATION_ENABLED: 'true', ADMIN_CERTIFICATION_ORIGIN: origin };
  const owners = new Map();
  const jobs = [];
  env.ADMIN_SESSIONS = {
    idFromName: route => route,
    get(route) {
      assert.match(route, /^[a-f0-9]{32}$/);
      if (!f.objects.has(route)) f.objects.set(route, context());
      if (!owners.has(route)) owners.set(route, new edge.AdminSession({
        storage: f.objects.get(route).storage,
        waitUntil(job) { jobs.push(job); },
      }, env));
      return owners.get(route);
    },
  };
  const send = (request, settings = env) => {
    if (request.method === 'GET') {
      request.headers.set('CF-Connecting-IP', ip);
      Object.defineProperty(request, 'cf', { value: { colo: 'LAB' } });
    }
    return edge.fetch(request, settings);
  };
  return { ...f, env, owners, jobs, send };
}

async function enter(send, name = 'a') {
  const flow = await pending(send, name);
  const result = await finish(send, flow);
  assert.equal(result.status, 303);
  const [active, cleared] = result.headers.getSetCookie();
  assert.match(active, /^__Host-sm-admin=[a-f0-9]{32}\.[a-f0-9]{64}; Path=\/; HttpOnly; Secure; SameSite=Strict; Max-Age=1800$/);
  assert.match(cleared, /^__Host-sm-flow=; .*Max-Age=0$/);
  const route = active.split('=')[1].split('.')[0];
  assert.equal(flow.cookie.split('=')[1].split('.')[0], route);
  assert.notEqual(active.split('.')[1].split(';')[0], flow.cookie.split('.')[1]);
  return { route, cookie: active.split(';')[0], flow };
}

test('entrada directa cerrada fuera de certificación, configuración parcial o ingreso dudoso', async t => {
  const f = direct(t);
  for (const settings of [undefined, {}, { ...f.env, ADMIN_CERTIFICATION_ENABLED: 'false' },
    { ...f.env, ADMIN_CERTIFICATION_ORIGIN: 'https://otro.invalid' },
    { ...f.env, ADMIN_QUOTA: undefined }, { ...f.env, ADMIN_SESSIONS: undefined },
    { ...f.env, SUPABASE_FREE_URL: 'https://otro.invalid' }]) {
    const result = await f.send(new Request(origin), settings ?? {});
    assert.equal(result.status, 503);
    assert.equal(result.headers.has('set-cookie'), false);
  }
  for (const patch of [{ SUPABASE_FREE_PUBLISHABLE_KEY_SHA256: undefined },
    { SUPABASE_FREE_PUBLISHABLE_KEY_SHA256: '0'.repeat(64) },
    { SUPABASE_FREE_PUBLISHABLE_KEY: 'sb_publishable_' + 'z'.repeat(32) }]) {
    const response = await f.send(new Request(origin), { ...f.env, ...patch });
    assert.equal(response.status, 503);
    assert.equal(response.headers.has('set-cookie'), false);
  }
  for (const host of ['https://admin.studiamatch.com', 'https://studiamatch-admin-certificacion.romelhc95.workers.dev', 'http://admin-certificacion.studiamatch.com']) {
    assert.equal((await f.send(new Request(host))).status, 503);
  }
  denied(await f.send(new Request(origin + '/lab/retirar', { method: 'POST' })), 404);
  denied(await f.send(new Request(origin + '/access/login', { method: 'POST', headers: { origin: 'null' } })), 403);
  denied(await f.send(new Request(origin + '/access/login', { method: 'POST', headers: { origin } })), 503);
  assert.equal(f.owners.size + f.admissions.length + f.requests.length, 0);
});

test('dos propietarios, CSRF, estado AAL2, cierre durable y acuse remoto incierto', async t => {
  const f = direct(t);
  const a = await enter(f.send);
  const b = await enter(f.send, 'b');
  assert.notEqual(a.route, b.route);
  const view = await page(await get(f.send, a.cookie), a.cookie);
  assert.match(view.html, /Administrador/);
  assert.ok(!view.html.includes(subjects.a));
  assert.equal(f.objects.get(a.route).row().phase, 'active');
  denied(await finish(f.send, a.flow), 401);
  denied(await post(f.send, 'logout', { ...view, csrf: 'otro' }, {}), 403);
  denied(await post(f.send, 'logout', view, {}, { origin: 'https://otro.invalid' }), 403);
  denied(await get(f.send, a.cookie + '; ' + b.cookie), 403);
  denied(await get(f.send, a.cookie.split('.')[0] + '.' + b.cookie.split('.')[1]), 401);
  f.state.exitError = true;
  const reply = await post(f.send, 'logout', view, {});
  assert.equal(reply.status, 204);
  assert.match(reply.headers.get('set-cookie'), /Max-Age=0$/);
  assert.equal(f.objects.get(a.route).row().phase, 'closed');
  denied(await get(f.send, a.cookie), 401);
  assert.deepEqual(await Promise.all(f.jobs), [false]);
  assert.equal((await get(f.send, b.cookie)).status, 200);
  f.owners.delete(b.route);
  denied(await get(f.send, b.cookie), 401);
  assert.equal(f.objects.get(b.route).row().phase, 'closed');
  denied(await get(f.send, b.cookie), 401);
});

test('cuota antes de contraseña y TOTP, rol editor denegado y retirada del rol en lectura', async t => {
  const f = direct(t);
  f.state.admission = () => Response.json({ allowed: false }, { status: 429, headers: { 'Retry-After': '60' } });
  const entry = await page(await get(f.send));
  const result = await post(f.send, 'login', entry, { email: 'a@example.invalid', password: 'ficticia' });
  denied(result, 429);
  assert.equal(f.requests.length, 0);
  f.state.admission = null;
  const flow = await pending(f.send);
  f.state.admission = () => Response.json({ allowed: false }, { status: 503 });
  denied(await finish(f.send, flow), 503);
  assert.ok(!f.requests.some(path => path.includes('challenge')));
  f.state.admission = null;
  f.state.role = 'user';
  denied(await finish(f.send, await pending(f.send)), 401);
  f.state.role = 'admin';
  const a = await enter(f.send);
  f.state.role = 'user';
  denied(await get(f.send, a.cookie), 401);
  assert.equal(f.objects.get(a.route).row().phase, 'closed');
  f.state.role = 'admin';
  denied(await get(f.send, a.cookie), 401);
});

test('cierre durante consulta de rol y pérdida de custodia pendiente', async t => {
  const f = direct(t);
  const a = await enter(f.send);
  const view = await page(await get(f.send, a.cookie), a.cookie);
  let release, notify;
  const entered = new Promise(resolve => { notify = resolve; });
  const delay = new Promise(resolve => { release = resolve; });
  f.state.pause = () => { notify(); return delay; };
  const read = get(f.send, a.cookie);
  await entered;
  const response = await post(f.send, 'logout', view, {});
  assert.equal(response.status, 204);
  assert.equal(f.objects.get(a.route).row().phase, 'closed');
  release();
  const late = await read;
  assert.ok([401,409].includes(late.status));
  denied(late, late.status);
  const pendingFlow = await pending(f.send);
  const route = pendingFlow.cookie.split('=')[1].split('.')[0];
  f.owners.delete(route);
  const before = f.requests.length;
  denied(await finish(f.send, pendingFlow), 401);
  assert.equal(f.requests.length, before);
  assert.equal(f.objects.get(route).row().phase, 'closed');
});

test('salida HTML vuelve al acceso sin atribuir acuse remoto y sin repetir salida', async t => {
  const f = direct(t);
  const a = await enter(f.send);
  const view = await page(await get(f.send, a.cookie), a.cookie);
  f.state.exitError = true;
  const headers = { 'CF-Connecting-IP': ip, accept: 'text/html,application/xhtml+xml,*/*;q=0.8' };
  const reply = await post(f.send, 'logout', view, {}, headers);
  assert.equal(reply.status, 303);
  assert.equal(reply.headers.get('location'), '/');
  assert.match(reply.headers.get('set-cookie'), /^__Host-sm-admin=; .*Max-Age=0$/);
  assert.match(reply.headers.get('cache-control'), /no-store/);
  assert.equal(reply.body, null);
  assert.equal(f.objects.get(a.route).row().phase, 'closed');
  assert.deepEqual(await Promise.all(f.jobs), [false]);
  denied(await post(f.send, 'logout', view, {}, headers), 401);
  assert.equal(f.requests.filter(path => path === '/auth/v1/logout').length, 1);
});

test('AAL2 y cuota de rol se comprueban también después de emitir la sesión', async t => {
  const f = direct(t);
  const active = await enter(f.send);
  const signed = f.nonces.size;
  f.state.quota = 429;
  denied(await get(f.send, active.cookie), 401);
  assert.equal(f.nonces.size, signed);
  assert.equal(f.objects.get(active.route).row().phase, 'closed');
  f.state.quota = 200;
  denied(await get(f.send, active.cookie), 401);
  assert.equal(f.nonces.size, signed);
});
