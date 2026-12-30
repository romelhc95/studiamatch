import { answer, dataset, audit, facets, count, detail, update, sample } from './queue.fixture.mjs';
import { runInNewContext } from 'node:vm';
import assert from 'node:assert/strict';
import { createHash, createHmac } from 'node:crypto';
import { test } from 'node:test';
import { configured, createCertificationAccess } from './free.js';
import { certificationTarget, productionTarget } from './targets.mjs';
import { context } from './admin-session.fixture.mjs';
import { origin } from './access.mjs';
import worker from './worker.mjs';

const free = 'https://' + certificationTarget.project + '.supabase.co';
const subjects = { a: '11111111-1111-4111-8111-111111111111', b: '22222222-2222-4222-8222-222222222222' };
const factor = '33333333-3333-4333-8333-333333333333';
const time = Date.parse('2026-12-25T00:00:00Z');
const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url');
const sign = (key, value) => createHmac('sha256', key).update(value).digest('hex');
const digest = cookie => createHash('sha256').update(cookie.split('=')[1]).digest('hex');
const get = (server, cookie = '') => {
  const path = cookie.startsWith('__Host-sm-admin=') ? '/admin/' : '/admin/login';
  return server(new Request((server.origin ?? origin) + path, { headers: { cookie } }));
};
const ip = '192.0.2.1';
function post(server, path, entry, fields, headers = { 'CF-Connecting-IP': ip }, ingress = true) {
  const origin = server.origin ?? certificationTarget.origin;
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
  assert.equal(result.headers.get('location'), '/admin/');
  const cookie = result.headers.getSetCookie()[0];
  assert.match(cookie, /^__Host-sm-admin=[a-f0-9]{64}; Path=\/; HttpOnly; Secure; SameSite=Strict; Max-Age=1800$/);
  return cookie.split(';')[0];
}

function fixture(t, profile = certificationTarget) {
  const state = { now: time, level: 'aal2', quota: 200, role: 'admin', calls: [] };
  if (t) {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    t.mock.method(Date, 'now', () => state.now);
    const external = t.mock.method(globalThis, 'fetch', () => { throw new Error('Externo'); });
    t.after(() => assert.equal(external.mock.callCount(), 0));
  }
  const prod = profile === productionTarget;
  const project = profile.project;
  const endpoint = 'https://' + project + '.supabase.co';
  const key = 'sb_publishable_' + (prod ? 'p' : 'f').repeat(32);
  const keyPin = createHash('sha256').update(key).digest('hex');
  // The test transport accepts only its synthetic key. The exported profiles remain pinned.
  const target = Object.freeze({ ...profile, keyPin });
  const signing = (prod ? 'd' : 'a').repeat(64);
  const quota = (prod ? 'e' : 'b').repeat(64);
  const custody = (prod ? '9' : 'c').repeat(64);
  const keyId = prod ? 'prueba-2' : 'prueba-1';
  const factorId = prod ? '66666666-6666-4666-8666-666666666666' : factor;
  const quotaKey = value => sign(quota, profile.sessionPrefix + value);
  const objects = new Map();
  const counters = [];
  const admissions = [];
  const requests = [];
  const sessions = new Map();
  const nonces = new Set();
  const env = {
    [target.enabled]: 'true',
    [target.originKey]: target.origin,
    [target.supabase + 'URL']: endpoint,
    [target.supabase + 'PUBLISHABLE_KEY']: key,
    [target.supabase + 'PUBLISHABLE_KEY_SHA256']: keyPin,
    [target.admin + 'RPC_SIGNING_KEY_ID']: keyId,
    [target.admin + 'RPC_SIGNING_VALID_UNTIL']: '2026-12-26T00:00:00Z',
    [target.admin + 'RPC_SIGNING_SECRET']: signing,
    [target.admin + 'QUOTA_SECRET']: quota,
    [target.admin + 'SESSION_SECRET']: custody,
    [target.admin + 'MATERIAL_SHA256']: createHash('sha256')
      .update(JSON.stringify([project, keyId, signing, custody, quota])).digest('hex'),
    [target.admin + 'SESSIONS']: {
      idFromName: key => key,
      get(key) {
        assert.match(key, /^[a-f0-9]{64}$/);
        if (!objects.has(key)) objects.set(key, context());
        return objects.get(key).restart();
      },
    },
    [target.admin + 'QUOTA']: {
      async fetch(request) {
        assert.equal(request.url, 'https://admin-quota.internal/check');
        assert.equal(request.method, 'POST');
        assert.equal(request.headers.has('authorization'), false);
        const { counters: incoming } = await request.json();
        if (!['rpc-read','rpc-write'].includes(incoming[0].kind)) {
          admissions.push(incoming);
          if (state.admission) return state.admission();
          return Response.json({ allowed: true });
        }
        assert.equal(incoming.length, 1);
        assert.deepEqual(Object.keys(incoming[0]).sort(), ['digest', 'kind']);
        if (incoming[0].kind === 'rpc-write' && state.onWrite) await state.onWrite();
        counters.push(incoming[0].digest);
        if (state.denyAt === counters.length) return Response.json({ allowed: false }, { status: 429 });
        if (state.quota === 'error') throw new Error('Cuota');
        return Response.json({ allowed: state.quota === 200 }, { status: state.quota });
      },
    },
  };

  function session(id, aal) {
    // Synthetic SDK response, never sent to a provider.
    const user = { id, email: 'a@example.invalid', factors: [{ id: factorId, factor_type: 'totp', status: 'verified' }] };
    const access_token = encode({ test: true }) + '.' + encode({ sub: id, aal, session_id: subjects.b }) + '.fixture';
    const data = { user, access_token, refresh_token: 'fixture', token_type: 'bearer', expires_in: 3600 };
    sessions.set('Bearer ' + access_token, data);
    return Response.json(data);
  }

  async function transport(request) {
    const url = new URL(request.url);
    const headers = request.headers;
    requests.push(url.pathname);
    assert.equal(url.origin, endpoint);
    assert.equal(request.redirect, 'error');
    assert.equal(request.cache, 'no-store');
    assert.equal(headers.get('apikey'), key);
    if (url.pathname === '/auth/v1/token') {
      if (state.beforePasswordReply) await state.beforePasswordReply();
      assert.equal(url.search, '?grant_type=password');
      const { email, password } = await request.json();
      if (password === 'contraseña-errónea') return Response.json({ msg: 'Datos inválidos' }, { status: 400 });
      return session(prod ? '55555555-5555-4555-8555-555555555555' : subjects[email[0]], 'aal1');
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
    if (url.pathname === '/auth/v1/factors/' + factorId + '/challenge') {
      return Response.json({ id: 'challenge', type: 'totp' });
    }
    if (url.pathname === '/auth/v1/factors/' + factorId + '/verify') {
      const data = await request.json();
      if (data.code === '111111') return Response.json({ msg: 'Código inválido' }, { status: 400 });
      assert.deepEqual(data, { code: '000000', challenge_id: 'challenge' });
      return session(subject, state.level);
    }
    assert.equal(request.url, endpoint + '/rest/v1/rpc/admin_signed_rpc');
    assert.equal(request.method, 'POST');
    const body = await request.json();
    const operation = body.p_rpc_name;
    assert.ok([roleRpc, pendingRpc, facets, count, audit, detail, update].includes(operation));
    const args = operation === roleRpc || operation === facets ? {} : body.p_args;
    const payload = JSON.stringify(args);
    assert.deepEqual(body, { p_rpc_name: operation, p_args: args, p_signed_payload: payload });
    const header = suffix => headers.get('x-studiamatch-admin-rpc-' + suffix);
    const nonce = header('nonce');
    const issued = String(Math.floor(state.now / 1000));
    assert.equal(header('actor'), subject);
    assert.equal(header('issued-at'), issued);
    assert.equal(header('key-id'), keyId);
    assert.match(nonce, /^[a-f0-9-]{14}4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
    assert.equal(nonces.has(nonce), false);
    nonces.add(nonce);
    const suffix = [subject, issued, nonce, keyId].join('\n');
    const base = project + '\nPOST\nadmin_signed_rpc\n';
    assert.equal(header('signature'), sign(signing,
      'studiamatch-admin-rpc-v1\n' + base + suffix));
    assert.equal(header('payload-signature'), sign(signing,
      'studiamatch-admin-rpc-payload-v1\n' + base + operation + '\n' + suffix + '\n' + payload));
    assert.equal(counters.at(operation === update ? -2 : -1), quotaKey((operation === update ? 'rpc-write:' : 'rpc-read:') + subject));
    state.calls.push(operation);
    if (operation !== roleRpc && state.db) {
      if (operation === update) {
        assert.ok(counters.slice(-2).includes(quotaKey('rpc-write:' + subject)));
        if (state.beforeSave) state.beforeSave();
      }
      const result = answer(state.db, operation, args);
      return Response.json(await state.change?.(operation, args, result) ?? result);
    }
    if (state.pause) await state.pause();
    if (state.reject) return Response.json({ error: 'invalid_signature' }, { status: 403 });
    return Response.json(state.role);
  }

  const server = (settings = env) => createCertificationAccess(settings, transport, undefined, target);
  return { target, env, server, state, requests, objects, counters, admissions, nonces, transport };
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
    { SUPABASE_FREE_URL: 'https://aqrldlmlszjtgpqiegaa.supabase.co' },
    { SUPABASE_FREE_URL: 'http://127.0.0.1:54321' },
    { SUPABASE_FREE_PUBLISHABLE_KEY_SHA256: 'bc89c56f7be832ba31cc7082eeebc0c52d2750a0c075fe3c685862c5274d65a8' },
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
  const shard = sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'login-ip:' + ip);
  assert.deepEqual(f.admissions, [[
    { kind: 'login-ip', digest: shard },
    { kind: 'login-account-ip', digest: sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'login-account-ip:a@example.invalid:' + ip), shard },
  ]]);
  assert.equal((await finish(server, pendingA)).status, 303);
  await login(server, 'b');
  assert.deepEqual(f.admissions[1], [{ kind: 'mfa', digest: sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'mfa:' + subjects.a) }]);
  assert.deepEqual(f.admissions[2], [
    { kind: 'login-ip', digest: shard },
    { kind: 'login-account-ip', digest: sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'login-account-ip:b@example.invalid:' + ip), shard },
  ]);
  assert.deepEqual(f.admissions[3], [{ kind: 'mfa', digest: sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'mfa:' + subjects.b) }]);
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
  assert.equal(f.admissions[0][0].digest, sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'login-ip:2001:db8::1'));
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
    name => sign(f.env.ADMIN_QUOTA_SECRET, certificationTarget.sessionPrefix + 'rpc-read:' + subjects[name])));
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

test('rol nulo con Auth favorable cierra solo la sesión de la membresía suspendida', async t => {
  const f = fixture(t);
  const server = f.server();
  const a = await login(server);
  const b = await login(server, 'b');
  assert.equal((await get(server, a)).status, 200);
  f.state.role = null;
  denied(await get(server, a), 401);
  assert.equal(f.objects.get(digest(a)).row().phase, 'closed');
  f.state.role = 'admin';
  denied(await get(server, a), 401);
  assert.equal((await get(server, b)).status, 200);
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

function direct(t, profile, drafts = false, decisions = async () => ({ available:false })) {
  const f = fixture(t, profile);
  const edge = directAccess(sessionClass(class {}), f.transport, f.target, typeof drafts === 'object' ? drafts : drafts ? {
    decisions, privateDetail: (_display, controls) => new Response(controls, { headers: { 'Cache-Control': 'no-store, private' } }),
  } : undefined);
  const env = { ...f.env };
  const owners = new Map();
  const jobs = [];
  env[f.target.admin + 'SESSIONS'] = {
    idFromName(name) {
      assert.ok(name.startsWith(f.target.sessionPrefix));
      return name.slice(f.target.sessionPrefix.length);
    },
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
  send.origin = f.target.origin;
  return { ...f, env, owners, jobs, send };
}

async function enter(send, name = 'a') {
  const flow = await pending(send, name);
  const result = await finish(send, flow);
  assert.equal(result.status, 303);
  assert.equal(result.headers.get('location'), '/admin/');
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

test('cuota antes de contraseña y TOTP, rol de usuario denegado y retirada del rol en lectura', async t => {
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
  assert.equal(reply.headers.get('location'), '/admin/login');
  assert.match(reply.headers.get('set-cookie'), /^__Host-sm-admin=; .*Max-Age=0$/);
  assert.match(reply.headers.get('cache-control'), /no-store/);
  assert.equal(reply.body, null);
  assert.equal(f.objects.get(a.route).row().phase, 'closed');
  assert.deepEqual(await Promise.all(f.jobs), [false]);
  const repeated = await post(f.send, 'logout', view, {}, headers);
  assert.equal(repeated.status, 401);
  assert.equal(repeated.headers.has('set-cookie'), false);
  assert.match(await repeated.text(), /Volver al inicio/);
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

test('las entradas quedan cerradas por defecto y rechazan cruces de perfil y materiales', async t => {
  const freeAdmin = direct(t, certificationTarget);
  const proAdmin = direct(null, productionTarget);
  assert.equal(productionTarget.origin, 'https://admin.studiamatch.com');
  assert.equal(productionTarget.keyPin, '996ae5c19e4e2071e6041e80bce773b1a5c572320d1cb0ce88f96ba0c0607a93');
  assert.equal(certificationTarget.keyPin, 'b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06');
  assert.equal(createHash('sha256').update(free).digest('hex'), '68d17ce5c633860eddc2808ab10a5f6892252ea196b4093012211906a7087700');
  assert.equal(certificationTarget.sessionPrefix, 'cert:' + certificationTarget.project + ':');
  const prior = 'aqrldlmlszjtgpqiegaa';
  const { env: material, target: current } = freeAdmin;
  const stale = createHash('sha256').update(JSON.stringify([prior, material.ADMIN_RPC_SIGNING_KEY_ID,
    material.ADMIN_RPC_SIGNING_SECRET, material.ADMIN_SESSION_SECRET, material.ADMIN_QUOTA_SECRET])).digest('hex');
  assert.equal(await configured({ ...material, ADMIN_MATERIAL_SHA256: stale }, current), false);
  assert.equal(await configured({ ...material, SUPABASE_FREE_URL: 'https://' + prior + '.supabase.co' }, current), false);
  assert.equal(certificationTarget.origin, 'https://admin-certificacion.studiamatch.com');
  assert.equal(createHash('sha256').update('https://' + productionTarget.project + '.supabase.co').digest('hex'),
    'de15fabd5061bc999401c2e91bd7c5a52573c0220732fbe6c45647a817dfda55');
  for (const [f, other, profile] of [[freeAdmin, proAdmin, certificationTarget],
    [proAdmin, freeAdmin, productionTarget]]) {
    const { target, env } = f;
    assert.ok(Object.isFrozen(profile));
    assert.equal(await configured(env, profile), false);
    assert.equal(await configured(env, target), true);
    const closed = async (settings, host = target.origin) => {
      const response = await f.send(new Request(host), settings);
      assert.equal(response.status, 503);
      assert.equal(response.headers.has('set-cookie'), false);
      assert.equal(response.headers.has('location'), false);
      assert.doesNotMatch(await response.text(), /<form|<input/);
    };
    await closed({});
    await closed(other.env);
    await closed({ ...env, ...other.env });
    await closed({ ...env, [target.enabled]: 'false' });
    await closed({ ...env, [target.originKey]: other.target.origin });
    await closed({ ...env, [target.admin + 'RPC_SIGNING_VALID_UNTIL']: new Date(time).toISOString() });
    await closed(env, other.target.origin);
    await closed(env, 'http://' + new URL(target.origin).host);
    for (const key of Object.keys(env)) await closed({ ...env, [key]: undefined });
    for (const field of ['URL', 'PUBLISHABLE_KEY', 'PUBLISHABLE_KEY_SHA256']) {
      await closed({ ...env, [target.supabase + field]: other.env[other.target.supabase + field] });
    }
    await closed({ ...env,
      [target.supabase + 'PUBLISHABLE_KEY']: other.env[other.target.supabase + 'PUBLISHABLE_KEY'],
      [target.supabase + 'PUBLISHABLE_KEY_SHA256']: other.target.keyPin,
    });
    for (const field of ['RPC_SIGNING_KEY_ID', 'RPC_SIGNING_SECRET', 'SESSION_SECRET', 'QUOTA_SECRET', 'MATERIAL_SHA256']) {
      await closed({ ...env, [target.admin + field]: other.env[other.target.admin + field] });
    }
    const bookmark = await f.send(new Request(target.origin + '/?project=' + other.target.project));
    assert.equal(bookmark.status, 303);
    assert.equal(bookmark.headers.get('location'), '/admin/login');
    assert.equal(f.objects.size + f.requests.length + f.admissions.length + f.counters.length, 0);
  }
});

test('ambos dominios comparten el formulario y mantienen separadas sesión, firma y cuota', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  const views = [];
  const form = view => view.html.match(/<form[\s\S]*?<\/form>/)[0].replace(view.csrf, 'CSRF');
  for (const f of entries) {
    const first = await page(await get(f.send));
    assert.match(first.html, /<span>[^<]+<\/span>/);
    assert.ok(first.html.includes(f.target.label));
    assert.deepEqual([...first.html.matchAll(/<input name="([^"]+)"/g)].map(match => match[1]), ['email', 'password']);
    assert.doesNotMatch(first.html, /cloudflareaccess|cdn-cgi|<script [^>]*|<iframe/);
    const flow = await page(await post(f.send, 'login', first, { email: 'a@example.invalid', password: 'ficticia' }));
    assert.deepEqual([...flow.html.matchAll(/<input name="([^"]+)"/g)].map(match => match[1]), ['code']);
    assert.match(flow.html, /pattern="\[0-9\]\{6\}"/);
    assert.equal(f.nonces.size, 0);
    const result = await finish(f.send, flow);
    assert.equal(result.status, 303);
    assert.equal(result.headers.get('location'), '/admin/');
    assert.equal(f.nonces.size, 2);
    const cookie = result.headers.getSetCookie()[0].split(';')[0];
    const destination = new URL(result.headers.get('location'), f.target.origin);
    assert.equal(destination.href, f.target.origin + '/admin/');
    const view = await page(await f.send(new Request(destination, { headers: { cookie } })), cookie);
    assert.equal(f.nonces.size, 3);
    assert.match(view.html, /Panel de administración/);
    assert.doesNotMatch(view.html, /AAL2|cola|Editor/);
    assert.match(view.html, /Rol activo · Administrador/);
    assert.doesNotMatch(view.html, /Editor|example\.invalid|ficticia/);
    assert.equal(f.requests.filter(path => path.endsWith('/verify')).length, 1);
    assert.equal(f.counters.length, 3);
    const quotaSecret = f.env[f.target.admin + 'QUOTA_SECRET'];
    assert.equal(f.admissions[0][0].digest, sign(quotaSecret, f.target.sessionPrefix + 'login-ip:' + ip));
    assert.deepEqual(f.admissions.map(group => group[0].kind), ['login-ip', 'mfa']);
    const row = [...f.objects.values()][0].row();
    assert.equal(row.phase, 'active');
    views.push({ forms: [form(first), form(flow), form(view)], view, row });
  }
  assert.deepEqual(views[0].forms, views[1].forms);
  assert.notEqual(views[0].row.binding, views[1].row.binding);
  assert.notEqual(entries[0].admissions[0][0].digest, entries[1].admissions[0][0].digest);
  for (const [index, f] of entries.entries()) {
    const other = entries[1 - index];
    const { view } = views[index];
    const foreign = views[1 - index].view;
    const requests = f.requests.length;
    denied(await get(f.send, foreign.cookie), 401);
    denied(await post(f.send, 'logout', view, {}, { origin: other.target.origin }), 403);
    denied(await post(f.send, 'logout', { ...view, csrf: foreign.csrf }, {}), 403);
    assert.equal(f.requests.length, requests);
    const response = await post(f.send, 'logout', view, {}, { accept: 'text/html', 'CF-Connecting-IP': ip });
    assert.equal(response.status, 303);
    assert.equal(response.headers.get('location'), '/admin/login');
    assert.match(response.headers.get('set-cookie'), /^__Host-sm-admin=; .*Max-Age=0$/);
    assert.deepEqual(await Promise.all(f.jobs), [true]);
    assert.equal(f.requests.filter(path => path === '/auth/v1/logout').length, 1);
    denied(await get(f.send, view.cookie), 401);
    const target = new URL(response.headers.get('location'), f.target.origin);
    assert.equal(target.href, f.target.origin + '/admin/login');
    assert.equal(form(await page(await f.send(new Request(target)))), views[index].forms[0]);
    const back = await f.send(new Request(f.target.origin + '/admin/'));
    assert.equal(back.status, 303);
    assert.equal(back.headers.get('location'), '/admin/login');
    if (index === 0) assert.equal((await get(other.send, foreign.cookie)).status, 200);
  }
});

test('cada entrada rechaza retos ajenos, AAL1, rol inactivo, firma inválida y cuota denegada', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  const flows = await Promise.all(entries.map(f => pending(f.send)));
  for (const [index, f] of entries.entries()) {
    denied(await finish(f.send, flows[1 - index]), 401);
    denied(await finish(f.send, { ...flows[index], csrf: flows[1 - index].csrf }), 403);
    assert.ok(!f.requests.some(path => path.endsWith('/verify')));
    f.state.level = 'aal1';
    denied(await finish(f.send, flows[index]), 401);
    f.state.level = 'aal2';
    f.state.quota = 429;
    denied(await finish(f.send, await pending(f.send)), 401);
    assert.equal(f.nonces.size, 0);
    f.state.quota = 200;
    f.state.reject = true;
    denied(await finish(f.send, await pending(f.send)), 401);
    f.state.reject = false;
    f.state.role = 'authenticated';
    denied(await finish(f.send, await pending(f.send)), 401);
    assert.equal(f.nonces.size, 2);
    assert.ok([...f.objects.values()].every(o => o.row()?.phase !== 'active'));
  }
});

test('los enlaces de Admin llevan al acceso propio sin iniciar sesión ni conservar parámetros', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  for (const [i, f] of entries.entries()) {
    const origin = f.target.origin;
    const other = entries[1 - i].target.origin;
    for (const path of ['/', '/admin/login/', '/admin', '/admin/']) {
      for (const query of ['', '?next=https%3A%2F%2Fotro.invalid&project=otro']) {
        const request = new Request(origin + path + query, { headers: { cookie: 'irrelevante=1' } });
        const result = await f.send(request);
        assert.equal(result.status, 303);
        assert.equal(result.headers.get('location'), '/admin/login');
        assert.match(result.headers.get('cache-control'), /no-store/);
        assert.equal(result.headers.has('set-cookie'), false);
        assert.equal(result.body, null);
      }
      assert.equal((await f.send(new Request(origin + path), {})).status, 503);
      assert.equal((await f.send(new Request(other + path))).status, 503);
      denied(await f.send(new Request(origin + path, { headers: { origin: other } })), 403);
      denied(await f.send(new Request(origin + path, { method: 'POST' })), 404);
      denied(await f.send(new Request(origin + path, { method: 'HEAD' })), 404);
    }
    denied(await f.send(new Request(origin + '/admin/login/otro')), 404);
    denied(await f.send(new Request(origin + '/access/login?next=externo', { method: 'POST' })), 403);
    assert.equal(f.owners.size + f.objects.size + f.requests.length + f.admissions.length, 0);
    const login = await page(await get(f.send));
    assert.match(login.html, /Paso 1 de 2/);
    assert.equal(f.requests.length, 0);
  }
});

test('las pantallas de acceso y Authenticator solo difieren por entorno y CSRF', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  const pages = [];
  const normalize = (view, label) => view.html.replace(view.csrf, 'CSRF').replace(label, 'ENTORNO');
  for (const f of entries) {
    const first = await page(await get(f.send));
    assert.match(first.html, /<span class="mark" aria-hidden="true">SM<\/span>StudiaMatch/);
    assert.match(first.html, /Paso 1 de 2/);
    assert.match(first.html, /Usa tu correo y contraseña de StudiaMatch\. Después, confirma tu acceso con Authenticator\./);
    assert.doesNotMatch(first.html, /Paso 2 de 2|name="code"|progress complete/);
    const second = await page(await post(f.send, 'login', first, { email: 'a@example.invalid', password: 'ficticia' }));
    assert.match(second.html, /Paso 2 de 2/);
    assert.match(second.html, /Authenticator/);
    assert.match(second.html, /<a href="\/admin\/login">Volver al inicio<\/a>/);
    assert.equal(second.html.match(/<input name="code"/g).length, 1);
    assert.doesNotMatch(second.html, /name="email"|name="password"|Paso 1 de 2/);
    for (const view of [first, second]) {
      assert.doesNotMatch(view.html, /Panel de administración|Rol activo|Administrador|identidad activa|AAL2|Editor|cola|<nav|<script [^>]*|<iframe|cloudflareaccess|cdn-cgi|example\.invalid|ficticia/i);
    }
    assert.equal(f.nonces.size, 0);
    assert.ok([...f.objects.values()].every(o => o.row()?.phase !== 'active'));
    pages.push([normalize(first, f.target.label), normalize(second, f.target.label)]);
    const back = await page(await get(f.send, second.cookie));
    assert.match(back.html, /Paso 1 de 2/);
    assert.notEqual(back.cookie, second.cookie);
    denied(await finish(f.send, second), 401);
    assert.equal(f.requests.filter(path => path.endsWith('/logout')).length, 1);
    assert.ok(!f.requests.some(path => path.endsWith('/verify')));
  }
  assert.deepEqual(pages[0], pages[1]);
});

test('un formulario HTML rechazado ofrece volver al inicio sin filtrar datos ni reintentar', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  const html = { 'CF-Connecting-IP': ip, accept: 'text/html,application/xhtml+xml,*/*;q=0.8' };
  const fields = { email: 'a@example.invalid', password: 'contraseña-errónea' };
  for (const f of entries) {
    for (const [action, status] of [['login', 401], ['totp', 401], ['login', 429], ['totp', 503]]) {
      const view = action === 'login' ? await page(await get(f.send)) : await pending(f.send);
      const data = action === 'login' ? fields : { code: '111111' };
      if (status === 429) f.state.admission = () => new Response(null, { status, headers: { 'Retry-After': '60' } });
      if (status === 503) f.state.admission = () => new Response(null, { status });
      const before = f.requests.length;
      const result = await post(f.send, action, view, data, html);
      f.state.admission = null;
      assert.equal(result.status, status);
      assert.equal(result.headers.get('retry-after'), status === 429 ? '60' : null);
      assert.match(result.headers.get('cache-control'), /no-store/);
      assert.match(result.headers.get('content-type'), /text\/html/);
      assert.equal(result.headers.has('location'), false);
      assert.deepEqual(result.headers.getSetCookie(), ['__Host-sm-flow=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0']);
      const error = await result.text();
      assert.match(error, /No pudimos verificar tu acceso/);
      assert.match(error, /<a href="\/admin\/login">Volver al inicio<\/a>/);
      assert.doesNotMatch(error, /example\.invalid|contraseña-errónea|111111|<form|<input|<script|Panel de administración|AAL2|Rol activo|<nav/);
      assert.ok(!error.includes(view.csrf) && !error.includes(view.cookie));
      const style = error.match(/<style>([\s\S]+)<\/style>/)[1];
      assert.ok(result.headers.get('content-security-policy').includes('sha256-' + createHash('sha256').update(style).digest('base64')));
      const requests = f.requests.slice(before);
      assert.equal(requests.filter(path => path === '/auth/v1/token').length, action === 'login' && status === 401 ? 1 : 0);
      assert.equal(requests.filter(path => path.endsWith('/verify')).length, action === 'totp' && status === 401 ? 1 : 0);
      const count = f.requests.length;
      const repeated = await post(f.send, action, view, data, html);
      assert.equal(repeated.status, 401);
      assert.equal(repeated.headers.has('set-cookie'), false);
      assert.match(await repeated.text(), /Volver al inicio/);
      assert.equal(f.requests.length, count);
      const restart = await page(await get(f.send));
      assert.match(restart.html, /Paso 1 de 2/);
      assert.equal(f.requests.length, count);
      assert.ok([...f.objects.values()].every(o => o.row()?.phase !== 'active'));
    }
    const first = await page(await get(f.send));
    denied(await post(f.send, 'login', { ...first, csrf: 'ajeno' }, fields, html), 403);
    denied(await post(f.send, 'login', first, fields, { ...html, accept: 'application/json' }), 401);
    assert.equal(f.nonces.size, 0);
  }
});

test('el rechazo HTML tardío de un reto anterior no borra el acceso nuevo', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  for (const f of entries) {
    const old = await pending(f.send);
    let release, mark;
    const started = new Promise(resolve => { mark = resolve; });
    const pause = new Promise(resolve => { release = resolve; });
    f.state.role = 'user';
    f.state.pause = () => { mark(); return pause; };
    const late = post(f.send, 'totp', old, { code: '000000' }, { 'CF-Connecting-IP': ip, accept: 'text/html' });
    await started;
    const fresh = await page(await get(f.send, old.cookie));
    assert.match(fresh.html, /Paso 1 de 2/);
    release();
    denied(await late, 409);
    f.state.pause = null;
    f.state.role = 'admin';
    const flow = await page(await post(f.send, 'login', fresh, { email: 'a@example.invalid', password: 'ficticia' }));
    assert.match(flow.html, /Paso 2 de 2/);
    assert.equal((await finish(f.send, flow)).status, 303);
  }
});

test('cada host admite la llegada pública al login, sin relajar el origen del panel ni de POST', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  for (const f of entries) {
    const base = f.target.origin;
    const navigation = { accept: 'text/html', 'sec-fetch-mode': 'navigate', 'sec-fetch-dest': 'document' };
    const publicHeaders = { ...navigation, 'sec-fetch-site': 'cross-site' };
    const start = await f.send(new Request(base + '/?next=https%3A%2F%2Fotro.invalid', { headers: publicHeaders }));
    assert.equal(start.status, 303);
    assert.equal(start.headers.get('location'), '/admin/login');
    assert.equal(start.headers.has('set-cookie'), false);
    assert.equal(f.objects.size, 0);
    const path = new URL(start.headers.get('location'), base);
    assert.equal(path.href, base + '/admin/login');
    const login = await page(await f.send(new Request(path, { headers: publicHeaders })));
    assert.match(login.html, /Paso 1 de 2/);
    assert.doesNotMatch(login.html, /Panel de administración|otro\.invalid/);
    const marked = await page(await f.send(new Request(base + '/admin/login?next=externo', { headers: publicHeaders })));
    assert.doesNotMatch(marked.html, /externo/);
    denied(await f.send(new Request(path, { headers: { ...publicHeaders, 'sec-fetch-mode': 'cors' } })), 403);
    denied(await f.send(new Request(path, { headers: { ...publicHeaders, cookie: login.cookie } })), 403);
    denied(await f.send(new Request(path, { headers: { ...navigation, origin: 'null' } })), 403);
    const credentials = { email: 'a@example.invalid', password: 'ficticia' };
    denied(await post(f.send, 'login', login, credentials, { ...publicHeaders, 'CF-Connecting-IP': ip }), 403);
    assert.equal(f.requests.length, 0);
    const flow = await page(await post(f.send, 'login', login, credentials));
    const result = await finish(f.send, flow);
    assert.equal(result.headers.get('location'), '/admin/');
    const cookie = result.headers.getSetCookie()[0].split(';')[0];
    const before = f.requests.length;
    denied(await f.send(new Request(base + '/admin/', { headers: { ...publicHeaders, cookie } })), 403);
    assert.equal(f.requests.length, before);
    const view = await page(await f.send(new Request(base + '/admin/', { headers: { ...navigation, cookie } })), cookie);
    assert.match(view.html, /Panel de administración/);
    assert.equal(f.nonces.size, 3);
  }
});

test('reinicio y caducidad vuelven al formulario sin bucle ni nueva autenticación', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  for (const f of entries) {
    const visit = (path, cookie) => f.send(new Request(f.target.origin + path, {
      headers: { accept: 'text/html', 'sec-fetch-site': 'same-origin', cookie },
    }));
    for (const cause of ['restart', 'expired']) {
      entries[0].state.now = time;
      const active = await enter(f.send);
      if (cause === 'restart') f.owners.delete(active.route);
      else entries[0].state.now = time + 1800000;
      const before = f.requests.length;
      const rejected = await visit('/admin/', active.cookie);
      assert.equal(rejected.status, 303);
      assert.equal(rejected.headers.get('location'), '/admin/login');
      assert.match(rejected.headers.get('cache-control'), /no-store/);
      assert.match(rejected.headers.get('set-cookie'), /^__Host-sm-admin=; .*Max-Age=0$/);
      const restored = await page(await visit(rejected.headers.get('location'), ''));
      assert.match(restored.html, /Paso 1 de 2/);
      assert.doesNotMatch(restored.html, /Panel de administración|Rol activo/);
      assert.equal(f.requests.length, before);
      assert.equal(f.objects.get(active.route).row().phase, 'closed');
      denied(await get(f.send, active.cookie), 401);
    }
    entries[0].state.now = time;
    const expired = await enter(f.send);
    entries[0].state.now = time + 1800000;
    const expiredPage = await visit('/admin/login', expired.cookie);
    assert.equal(expiredPage.status, 200);
    assert.equal(expiredPage.headers.has('location'), false);
    assert.match(expiredPage.headers.getSetCookie()[1], /^__Host-sm-admin=; .*Max-Age=0$/);
    assert.match((await page(expiredPage)).html, /Paso 1 de 2/);
    entries[0].state.now = time;
    const stale = await pending(f.send);
    f.owners.delete(stale.cookie.split('=')[1].split('.')[0]);
    const before = f.requests.length;
    const protectedPost = await post(f.send, 'totp', stale, { code: '000000' },
      { 'CF-Connecting-IP': ip, accept: 'text/html' });
    assert.equal(protectedPost.status, 401);
    assert.match(await protectedPost.text(), /Volver al inicio/);
    const restored = await page(await visit('/admin/login', stale.cookie));
    assert.match(restored.html, /Paso 1 de 2/);
    assert.notEqual(restored.cookie, stale.cookie);
    assert.equal(f.requests.length, before);
  }
});

test('visitar el login con sesión activa no la cierra y el reemplazo exige POST y CSRF nuevos', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  for (const f of entries) {
    const active = await enter(f.send);
    const view = await page(await f.send(new Request(f.target.origin + '/admin/login', {
      headers: { cookie: active.cookie, accept: 'text/html' },
    })), active.cookie);
    assert.match(view.html, /Paso 1 de 2/);
    assert.equal(f.objects.get(active.route).row().phase, 'active');
    const credentials = { email: 'a@example.invalid', password: 'ficticia' };
    const html = { 'CF-Connecting-IP': ip, accept: 'text/html' };
    denied(await post(f.send, 'login', { ...view, csrf: 'ajeno' }, credentials, html), 403);
    assert.equal(f.objects.get(active.route).row().phase, 'active');
    const deadline = view.html.match(/name="deadline" value="([0-9]+)"/)[1];
    denied(await post(f.send, 'login', view, { ...credentials, deadline: String(+deadline + 1) }, html), 403);
    const result = await post(f.send, 'login', view, { ...credentials, deadline }, html);
    assert.equal(result.status, 200);
    const [flow, cleared] = result.headers.getSetCookie();
    assert.match(cleared, /^__Host-sm-admin=; .*Max-Age=0$/);
    const second = await page(result, flow.split(';')[0]);
    assert.match(second.html, /Paso 2 de 2/);
    assert.equal(f.objects.get(active.route).row().phase, 'closed');
    denied(await get(f.send, active.cookie), 401);
    assert.equal(f.requests.filter(path => path === '/auth/v1/logout').length, 1);
    assert.equal((await finish(f.send, second)).headers.get('location'), '/admin/');
    assert.notEqual(active.route, second.cookie.split('=')[1].split('.')[0]);
  }
});

test('Sin JavaScript, Enter en acceso a los 5 minutos, con o sin cookie, ofrece reinicio sin enviar datos', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  const html = { 'CF-Connecting-IP': ip, accept: 'text/html', 'sec-fetch-site': 'same-origin' };
  const fields = { email: 'a@example.invalid', password: 'ficticia' };
  for (const f of entries) {
    const clock = entries[0].state;
    const first = await page(await get(f.send));
    const absent = { ...first, cookie: '' };
    for (const [ms, form] of [[300000, first], [360000, absent]]) {
      clock.now = time + ms;
      const result = await post(f.send, 'login', form, fields, html);
      assert.equal(result.status, 403);
      assert.match(result.headers.get('content-type') ?? '', /text\/html/);
      assert.match(result.headers.get('cache-control'), /no-store/);
      assert.match(result.headers.get('content-security-policy'), /default-src 'none'/);
      assert.equal(result.headers.has('location') || result.headers.has('set-cookie'), false);
      const body = await result.text();
      assert.match(body, /<a href="\/admin\/login">Volver al inicio<\/a>/);
      assert.doesNotMatch(body, /<form|<script|<input|ficticia|example\.invalid|refresh/i);
      assert.ok(!body.includes(first.csrf));
      denied(await post(f.send, 'login', form, fields), 403);
    }
    assert.equal(f.requests.length + f.admissions.length, 0);
    assert.equal(f.owners.size, 1);
    assert.match(first.html, /<noscript>[^<]*5 minutos[^<]*<\/noscript>/);
    assert.doesNotMatch(first.html.replace(/<noscript>.*?<\/noscript>/, ''), /5 minutos/);
    assert.match(first.html, /<form method="post" action="\/access\/login">/);
    assert.equal(first.html.match(/<button type="submit">/g).length, 1);
    assert.doesNotMatch(first.html, /formaction/);
    const fresh = await page(await get(f.send));
    clock.now += 299999;
    denied(await post(f.send, 'login', { ...fresh, csrf: first.csrf }, fields, html), 403);
    denied(await post(f.send, 'login', absent, fields, { ...html, origin: 'null' }), 403);
    denied(await post(f.send, 'login', absent, fields, { ...html, 'sec-fetch-site': 'cross-site' }), 403);
    denied(await post(f.send, 'login', fresh, fields, { ...html, cookie: fresh.cookie + '; ' + first.cookie }), 403);
    denied(await post(f.send, 'logout', absent, {}, html), 403);
    const duplicate = new Request(f.target.origin + '/access/login', {
      method: 'POST', headers: { ...html, origin: f.target.origin },
      body: new URLSearchParams([['csrf', first.csrf], ['csrf', first.csrf], ...Object.entries(fields)]),
    });
    Object.defineProperty(duplicate, 'cf', { value: { colo: 'LAB' } });
    denied(await f.send(duplicate), 403);
    assert.equal(f.requests.length + f.admissions.length, 0);
    assert.match((await page(await post(f.send, 'login', fresh, fields, html))).html, /Paso 2 de 2/);
    clock.now = time;
  }
});

const formRow = obj => obj.storage.sql.exec('SELECT binding, expires FROM login_form WHERE slot = 1').toArray()[0];
const guestRoute = page => page.cookie.split('=')[1].split('.')[0];
const credentials = { email: 'a@example.invalid', password: 'ficticia' };

test('reinicio del primer formulario a 15 s y al límite conserva el plazo, CSRF y consumo único', async t => {
  const f = direct(t);
  for (const ms of [15000, 299999, 300000]) {
    f.state.now = time;
    const first = await page(await get(f.send));
    const route = guestRoute(first);
    const obj = f.objects.get(route);
    assert.deepEqual({ ...formRow(obj) }, { binding: createHash('sha256').update(first.cookie.split('.')[1]).digest('hex'),
      expires: time + 300000 });
    assert.equal(obj.deadline(), time + 300000);
    assert.equal(obj.row(), undefined);
    const before = [f.requests.length, f.admissions.length];
    f.owners.delete(route);
    f.state.now += ms;
    denied(await post(f.send, 'login', { ...first, csrf: '0'.repeat(64) }, credentials), 403);
    assert.deepEqual([f.requests.length, f.admissions.length], before);
    assert.equal(Boolean(formRow(obj)), ms < 300000);
    f.owners.delete(route);
    const attempts = await Promise.all([0, 1].map(() => post(f.send, 'login', first, credentials)));
    assert.equal(formRow(obj), undefined);
    if (ms === 300000) {
      for (const result of attempts) denied(result, 403);
      assert.deepEqual([f.requests.length, f.admissions.length], before);
      continue;
    }
    const success = attempts.filter(result => result.status === 200);
    assert.equal(success.length, 1);
    assert.ok([401, 403, 409].includes(attempts.find(result => result.status !== 200).status));
    assert.equal(f.admissions.length - before[1], 1);
    assert.equal(f.requests.slice(before[0]).filter(path => path === '/auth/v1/token').length, 1);
    assert.equal(obj.deadline(), undefined);
    const next = await page(success[0]);
    assert.match(next.html, /Paso 2 de 2/);
    const after = f.requests.length;
    f.owners.delete(route);
    denied(await post(f.send, 'login', first, credentials), 403);
    denied(await finish(f.send, next), 401);
    assert.equal(f.requests.length, after);
  }
});

test('el formulario caducado no cierra una sesión activa ni usa un reto vencido', async t => {
  const f = direct(t, certificationTarget);
  const html = { 'CF-Connecting-IP': ip, accept: 'text/html' };
  const active = await enter(f.send);
  const view = await page(await f.send(new Request(f.target.origin + '/admin/login', {
    headers: { cookie: active.cookie, accept: 'text/html' },
  })), active.cookie);
  const deadline = view.html.match(/name="deadline" value="([0-9]+)"/)[1];
  const pendingView = await pending(f.send);
  const before = [f.requests.length, f.admissions.length];
  f.state.now += 300000;
  const credentials = { email: 'a@example.invalid', password: 'ficticia', deadline };
  for (const [action, entry, fields] of [
    ['login', view, credentials], ['login', { ...view, cookie: '' }, credentials],
    ['totp', pendingView, { code: '000000' }],
  ]) {
    const result = await post(f.send, action, entry, fields, html);
    assert.equal(result.status, 403);
    assert.equal(result.headers.has('set-cookie'), false);
    assert.match(await result.text(), /Volver al inicio/);
  }
  assert.deepEqual([f.requests.length, f.admissions.length], before);
  assert.equal(f.objects.get(active.route).row().phase, 'active');
  assert.equal((await get(f.send, active.cookie)).status, 200);
});

test('la referencia sustituida no consume la actual y la alarma elimina solo el primer paso', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  const route = guestRoute(first);
  const obj = f.objects.get(route);
  f.owners.clear();
  f.state.now += 5000;
  const fresh = await page(await get(f.send, first.cookie));
  assert.equal(guestRoute(fresh), route);
  assert.notEqual(first.cookie, fresh.cookie);
  f.owners.clear();
  denied(await post(f.send, 'login', first, credentials), 401);
  const owner = f.env.ADMIN_SESSIONS.get(route);
  f.state.now += 295000;
  await owner.alarm();
  assert.equal(formRow(obj).expires, time + 305000);
  assert.equal(obj.deadline(), time + 305000);
  f.state.now += 5000;
  await owner.alarm();
  assert.equal(formRow(obj), undefined);
  f.owners.clear();
  const expired = await post(f.send, 'login', fresh, credentials, { 'CF-Connecting-IP': ip, accept: 'text/html' });
  assert.equal(expired.status, 403);
  assert.match(await expired.text(), /Volver al inicio/);
  assert.equal(f.requests.length + f.admissions.length, 0);
});

test('pérdida después de iniciar Auth no permite repetir la contraseña ni recuperar MFA', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  const obj = f.objects.get(guestRoute(first));
  let release, entered;
  const waiting = new Promise(resolve => { entered = resolve; });
  const pause = new Promise(resolve => { release = resolve; });
  f.state.beforePasswordReply = () => { entered(); return pause; };
  const attempt = post(f.send, 'login', first, credentials);
  await Promise.race([waiting, attempt.then(() => assert.fail('se esperaba Auth'))]);
  assert.equal(formRow(obj), undefined);
  f.owners.clear();
  try {
    denied(await post(f.send, 'login', first, credentials), 403);
  } finally {
    release();
  }
  const orphan = await page(await attempt);
  denied(await finish(f.send, orphan), 401);
  assert.equal(f.requests.filter(path => path === '/auth/v1/token').length, 1);
  assert.equal(f.admissions.length, 1);
  assert.equal(f.nonces.size, 0);
});

test('el primer paso cierra ante incertidumbre de SQLite y no consume cuota', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  const obj = f.objects.get(guestRoute(first));
  obj.storage.sync = async () => { throw new Error('sin confirmación'); };
  denied(await post(f.send, 'login', first, credentials), 503);
  f.owners.clear();
  denied(await post(f.send, 'login', first, credentials), 403);
  const other = await page(await get(f.send));
  const stale = f.objects.get(guestRoute(other));
  await stale.restart().revoke();
  f.owners.clear();
  denied(await post(f.send, 'login', other, credentials), 503);
  assert.equal(stale.row().phase, 'closed');
  assert.equal(f.requests.length + f.admissions.length, 0);
});

test('tras recuperar login, la salida sigue cerrada y ningún formulario se puede reutilizar', async t => {
  const f = direct(t, productionTarget);
  const first = await page(await get(f.send));
  const obj = f.objects.get(guestRoute(first));
  f.state.now += 15000;
  f.owners.clear();
  const next = await page(await post(f.send, 'login', first, credentials));
  const response = await finish(f.send, next);
  assert.equal(response.status, 303);
  const active = response.headers.getSetCookie()[0].split(';')[0];
  const panel = await page(await get(f.send, active), active);
  assert.equal(obj.deadline(), f.state.now + 1800000);
  const switching = await page(await f.send(new Request(f.target.origin + '/admin/login', {
    headers: { cookie: active, accept: 'text/html' },
  })), active);
  assert.equal(formRow(obj), undefined);
  assert.equal((await post(f.send, 'logout', panel, {})).status, 204);
  f.owners.clear();
  denied(await post(f.send, 'login', first, credentials), 403);
  const deadline = switching.html.match(/name="deadline" value="([0-9]+)"/)[1];
  const change = await post(f.send, 'login', switching, { ...credentials, deadline },
    { 'CF-Connecting-IP': ip, accept: 'text/html' });
  assert.equal(change.status, 401);
  assert.equal(obj.row().phase, 'closed');
  assert.equal(f.requests.filter(path => path === '/auth/v1/token').length, 1);
});

test('si se vence al confirmar el consumo o falla la alarma no comienza la autenticación', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  const obj = f.objects.get(guestRoute(first));
  obj.storage.sync = async () => { f.state.now = time + 300000; };
  denied(await post(f.send, 'login', first, credentials), 403);
  assert.equal(formRow(obj), undefined);
  const second = await page(await get(f.send));
  const other = f.objects.get(guestRoute(second));
  other.storage.setAlarm = async () => { throw new Error('alarma'); };
  denied(await get(f.send, second.cookie), 503);
  assert.equal(formRow(other), undefined);
  f.owners.clear();
  denied(await post(f.send, 'login', second, credentials), 403);
  assert.equal(f.requests.length + f.admissions.length, 0);
});

function checkForm(f, entry, headers = {}, path = '/admin/login') {
  return f.send(new Request(f.target.origin + path, { headers: {
    'sec-fetch-site': 'same-origin', 'x-sm-login-form': entry.csrf, cookie: entry.cookie, ...headers,
  } }));
}

function loginDocument(first, location, fetch, onSend = () => {}) {
  const scripts = [...first.html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
  assert.equal(scripts.length, 1);
  const source = scripts[0][1];
  assert.doesNotMatch(source, /email|password|FormData|\.elements|cookie|Storage|reload|setInterval|\.innerHTML/);
  const csrf = { value: first.csrf };
  const button = { disabled: false };
  const notice = { hidden: true };
  const events = {};
  const on = (name, listener) => { events[name] = listener; };
  const sent = [];
  const form = {
    method: 'post', action: location.origin + '/access/login', reportValidity: () => true,
    addEventListener: on,
    querySelector(selector) {
      assert.ok(['button', 'input[name="csrf"]'].includes(selector));
      return selector === 'button' ? button : csrf;
    },
  };
  const document = {
    querySelector(selector) { assert.equal(selector, 'form'); return form; },
    getElementById(id) { assert.equal(id, 'login-notice'); return notice; },
    hidden: false, addEventListener: on,
  };
  const clock = { wall: 0, monotonic: 0 };
  runInNewContext(source, {
    document, window: { addEventListener: on }, location, fetch, setTimeout, clearTimeout, AbortController,
    performance: { now: () => clock.monotonic }, Date: { now: () => clock.wall },
    HTMLFormElement: { prototype: { submit() { assert.equal(this, form); sent.push(csrf.value); onSend(); } } },
  });
  const submit = (isTrusted = true) => {
    let blocked = false;
    const done = events.submit({ isTrusted, preventDefault() { blocked = true; } });
    assert.ok(blocked);
    return done;
  };
  return { submit, document, events, sent, clock, notice, button, source };
}

function verifyTotpDocument(html, csp) {
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
  assert.equal(scripts.length, 1);
  const source = scripts[0][1];
  const hash = createHash('sha256').update(source).digest('base64');
  assert.ok(csp.endsWith("script-src 'sha256-" + hash + "'"));
  assert.doesNotMatch(csp, /unsafe-|connect-src/);
  assert.match(html, /id="totp-status" role="status" aria-live="polite"/);
  const button = { disabled: false };
  const status = { textContent: '' };
  let submit;
  const form = {
    querySelector(selector) { assert.equal(selector, 'button'); return button; },
    addEventListener(name, listener) { assert.equal(name, 'submit'); submit = listener; },
  };
  runInNewContext(source, { document: {
    querySelector(selector) { assert.equal(selector, 'form'); return form; },
    getElementById(id) { assert.equal(id, 'totp-status'); return status; },
  } });
  const attempt = isTrusted => {
    let allowed = true;
    submit({ isTrusted, preventDefault() { allowed = false; } });
    return allowed;
  };
  assert.equal(attempt(false), false);
  assert.equal(button.disabled, false);
  assert.equal(attempt(true), true);
  assert.equal(button.disabled, true);
  assert.equal(status.textContent, 'Verificando tu acceso…');
  assert.equal(attempt(true), false);
  assert.equal(attempt(true), false);
}

const returnToLogin = (f, cookie, path = '/admin/login') => f.send(new Request(f.target.origin + path, {
  headers: { accept: 'text/html', 'sec-fetch-site': 'same-origin', cookie },
}));

async function recoveredForm(f, old) {
  const response = await returnToLogin(f, old.cookie);
  assert.equal(response.status, 200);
  assert.equal(response.headers.getSetCookie().length, 1);
  const entry = await page(response);
  const anchor = createHash('sha256').update('login:' + old.cookie.split('.')[1]).digest('hex');
  assert.match(response.headers.get('set-cookie'), /^__Host-sm-renew=[a-f0-9]{32}\.[a-f0-9]{64}\.[a-f0-9]{64}; Path=\/; Secure; HttpOnly; SameSite=Strict; Max-Age=300$/);
  assert.equal(entry.cookie.split('.')[2], anchor);
  assert.notEqual(guestRoute(old), guestRoute(entry));
  assert.notEqual(entry.csrf, old.csrf);
  assert.match(entry.html, /Paso 1 de 2/);
  assert.doesNotMatch(entry.html, /Panel de administración|Rol activo|example\.invalid|name="code"/);
  assert.ok(!entry.html.includes(old.csrf) && !entry.html.includes(old.cookie.split('.')[1]));
  return { ...entry, aux: entry.cookie, cookie: old.cookie + '; ' + entry.cookie };
}

test('Retorno TOTP tras perder el 303, credenciales voluntarias, con y sin JS, sin reenvío', async t => {
  const f = direct(t);
  for (const script of [true, false]) {
    const original = await enter(f.send);
    const { flow, route } = original;
    const seen = () => [f.requests.length, f.admissions.length, f.nonces.size];
    const before = seen();
    if (!script) f.owners.delete(route);
    const entry = await recoveredForm(f, flow);
    const auxRoute = guestRoute({ cookie: entry.aux });
    f.owners.delete(auxRoute);
    if (script) {
      const tab = loginDocument(entry, f.target, async path => {
        const response = await checkForm(f, entry);
        assert.equal(response.status, 200);
        assert.equal(response.headers.has('set-cookie'), false);
        Object.defineProperty(response, 'url', { value: f.target.origin + path });
        return response;
      });
      await Promise.all([tab.submit(), tab.submit()]);
      assert.deepEqual(tab.sent, [entry.csrf]);
    }
    denied(await post(f.send, 'login', { ...entry, csrf: flow.csrf }, credentials), 403);
    assert.deepEqual(seen(), before);
    assert.equal(f.objects.get(route).row().phase, 'active');
    const results = await Promise.all([1, 2].map(() => post(f.send, 'login', entry, credentials)));
    assert.equal(results.filter(r => r.status === 200).length, 1);
    const refused = results.find(r => r.status !== 200);
    assert.ok([401, 403, 409].includes(refused.status));
    assert.equal(refused.headers.has('set-cookie'), false);
    const next = await page(results.find(r => r.status === 200));
    assert.equal(guestRoute(next), auxRoute);
    assert.match(next.html, /Paso 2 de 2/);
    assert.equal(f.requests.slice(before[0]).filter(p => p.endsWith('/token')).length, 1);
    assert.equal(f.requests.slice(before[0]).filter(p => p.endsWith('/verify')).length, 0);
    assert.equal(f.admissions.length, before[1] + 1);
    assert.equal(f.nonces.size, before[2]);
    assert.equal((await finish(f.send, next)).status, 303);
    if (script) assert.equal((await get(f.send, original.cookie)).status, 200);
  }
});

test('Retorno TOTP tardío no sustituye una sesión ni otro reto y no acepta consultas ajenas', async t => {
  const f = direct(t);
  const flow = await pending(f.send);
  let mark, release;
  const started = new Promise(resolve => { mark = resolve; });
  const wait = new Promise(resolve => { release = resolve; });
  f.state.pause = () => { mark(); return wait; };
  const first = finish(f.send, flow);
  await Promise.race([started, first.then(() => assert.fail('Faltó la pausa del rol'))]);
  const delayed = await recoveredForm(f, flow);
  f.state.pause = null;
  release();
  const result = await first;
  assert.equal(result.status, 303);
  const session = result.headers.getSetCookie()[0].split(';')[0];
  const altered = flow.cookie.slice(0, -1) + (flow.cookie.endsWith('a') ? 'b' : 'a');
  const before = [f.requests.length, f.admissions.length];
  denied(await returnToLogin(f, altered), 409);
  denied(await returnToLogin(f, flow.cookie, '/admin/login?old'), 409);
  denied(await checkForm(f, flow), 409);
  denied(await checkForm(f, { ...delayed, cookie: flow.cookie }), 409);
  const raced = { ...delayed, cookie: session + '; ' + delayed.aux };
  denied(await checkForm(f, raced), 409);
  denied(await post(f.send, 'login', raced, credentials), 403);
  assert.deepEqual([f.requests.length, f.admissions.length], before);
  assert.equal((await get(f.send, raced.cookie)).status, 200);
  const newer = await pending(f.send);
  const stale = { ...delayed, cookie: newer.cookie + '; ' + delayed.aux };
  denied(await checkForm(f, stale), 409);
  denied(await post(f.send, 'login', stale, credentials), 403);
  assert.equal((await finish(f.send, { ...newer, cookie: stale.cookie })).status, 303);
  assert.equal((await get(f.send, session)).status, 200);
  assert.equal(f.requests.filter(p => p.endsWith('/logout')).length, 0);
});

test('Retorno TOTP conserva el vínculo al renovar cerca del vencimiento', async t => {
  const f = direct(t);
  const { flow } = await enter(f.send);
  const entry = await recoveredForm(f, flow);
  f.state.now += 290000;
  const probe = await checkForm(f, entry);
  assert.equal(probe.status, 200);
  const next = probe.headers.get('set-cookie').split(';')[0];
  assert.notEqual(next, entry.aux);
  assert.equal(next.split('.')[2], entry.aux.split('.')[2]);
  const renewed = { csrf: await probe.text(), cookie: flow.cookie + '; ' + next };
  assert.notEqual(renewed.csrf, entry.csrf);
  const step = await page(await post(f.send, 'login', renewed, credentials));
  assert.match(step.html, /Paso 2 de 2/);
  assert.equal(f.requests.filter(path => path.endsWith('/verify')).length, 1);
});

test('Retorno TOTP con credenciales rechazadas no borra cookies ni repite el intento', async t => {
  const f = direct(t);
  const { flow, cookie } = await enter(f.send);
  const entry = await recoveredForm(f, flow);
  const invalid = await post(f.send, 'login', entry, { ...credentials, password: 'contraseña-errónea' },
    { 'CF-Connecting-IP': ip, accept: 'text/html' });
  assert.equal(invalid.status, 401);
  assert.equal(invalid.headers.has('set-cookie'), false);
  assert.match(await invalid.text(), /Volver al inicio/);
  const count = f.requests.length;
  denied(await post(f.send, 'login', entry, credentials), 401);
  assert.equal(f.requests.length, count);
  const panel = await page(await get(f.send, cookie), cookie);
  assert.equal((await post(f.send, 'logout', panel, {})).status, 204);
  assert.equal(f.objects.get(guestRoute(flow)).storage.sql.exec(
    'SELECT binding, expires FROM totp_return WHERE slot = 1').toArray().length, 0);
});

test('Retorno TOTP exige referencia exacta y vigente aun después de reconstruir el propietario', async t => {
  const f = direct(t);
  const { route, flow } = await enter(f.send);
  const previous = f.objects.get(route).row();
  f.owners.delete(route);
  const foreign = flow.cookie.split('.')[0] + '.' + '0'.repeat(64);
  denied(await returnToLogin(f, foreign), 409);
  denied(await finish(f.send, flow), 409);
  denied(await returnToLogin(f, '__Host-sm-flow=' + 'f'.repeat(32) + '.' + 'a'.repeat(64)), 409);
  denied(await checkForm(f, { cookie: foreign, csrf: createHash('sha256').update('login:' + '0'.repeat(64)).digest('hex') }), 409);
  f.state.now += 299999;
  await recoveredForm(f, flow);
  f.state.now++;
  denied(await returnToLogin(f, flow.cookie), 409);
  assert.deepEqual(f.objects.get(route).row(), previous);
  assert.equal(f.requests.filter(p => p.endsWith('/verify')).length, 1);
});

test('TOTP concurrente sin JS conserva el primer acceso, un solo reto y salida', async t => {
  const f = direct(t);
  const html = { 'CF-Connecting-IP': ip, accept: 'text/html' };
  for (const stage of ['cuota', 'rol']) {
    const flow = await pending(f.send);
    const before = f.requests.length;
    const quota = f.admissions.length;
    const signed = f.nonces.size;
    let mark, release;
    const entered = new Promise(resolve => { mark = resolve; });
    const wait = new Promise(resolve => { release = resolve; });
    if (stage === 'cuota') f.state.admission = async () => { mark(); await wait; return Response.json({ allowed: true }); };
    else f.state.pause = async () => { if (f.nonces.size === signed + 2) { mark(); await wait; } };
    const submit = () => post(f.send, 'totp', flow, { code: '000000' }, html);
    const first = submit();
    await Promise.race([entered, first.then(() => assert.fail('Faltó la pausa de ' + stage))]);
    const duplicate = await submit();
    assert.equal(duplicate.status, 403);
    assert.equal(duplicate.headers.has('set-cookie'), false);
    assert.equal(duplicate.headers.has('location'), false);
    assert.match(duplicate.headers.get('cache-control'), /no-store/);
    assert.equal(f.admissions.length, quota + 1);
    assert.equal(f.nonces.size, signed + (stage === 'cuota' ? 0 : 2));
    assert.match(duplicate.headers.get('content-type'), /^text\/html/);
    assert.doesNotMatch(duplicate.headers.get('content-security-policy'), /script-src|connect-src|unsafe-/);
    const message = await duplicate.text();
    assert.match(message, /role="alert">Ya recibimos el primer envío/);
    assert.match(message, /href="\/admin\/"/);
    assert.doesNotMatch(message, /<script|<form|<input|refresh|000000|example\.invalid/i);
    assert.ok(!message.includes(flow.csrf) && !message.includes(flow.cookie.split('=')[1]));
    denied(await finish(f.send, flow), 403);
    denied(await post(f.send, 'totp', { ...flow, csrf: 'x' }, { code: '000000' }, html), 403);
    assert.equal(f.admissions.length, quota + 1);
    f.state.admission = f.state.pause = null;
    release();
    const active = await first;
    assert.equal(active.status, 303);
    assert.equal(active.headers.get('location'), '/admin/');
    assert.equal(f.nonces.size, signed + 2);
    assert.equal(f.admissions.filter(x => x[0].kind === 'mfa').length, stage === 'cuota' ? 1 : 2);
    assert.equal(f.requests.slice(before).filter(path => path.endsWith('/verify')).length, 1);
    assert.equal(f.requests.slice(before).filter(path => path.endsWith('/logout')).length, 0);
    const cookie = active.headers.getSetCookie()[0].split(';')[0];
    const panel = await page(await get(f.send, cookie), cookie);
    assert.match(panel.html, /Sesión verificada en el servidor/);
    assert.match(panel.html, /Rol activo · Administrador/);
    const exit = await post(f.send, 'logout', panel, {}, html);
    assert.equal(exit.status, 303);
    assert.equal(exit.headers.get('location'), '/admin/login');
    assert.equal(f.objects.get(cookie.split('=')[1].split('.')[0]).row().phase, 'closed');
  }
});

test('Enter y clic comparten un solo submit nativo incluso al volver de suspensión, ambos destinos', async t => {
  const entries = [direct(t, certificationTarget), direct(null, productionTarget)];
  for (const f of entries) {
    const clock = entries[0].state;
    for (const ms of [15000, 299999, 300000, 720000]) {
      clock.now = time;
      const initial = await get(f.send);
      const csp = initial.headers.get('content-security-policy');
      const first = await page(initial);
      const before = [f.requests.length, f.admissions.length];
      let count = 0;
      let cookie = ms > 300000 ? '' : first.cookie;
      const tab = loginDocument(first, f.target, async (path, options) => {
        count++;
        assert.equal(path, '/admin/login');
        assert.equal(options.method ?? 'GET', 'GET');
        assert.equal(options.body, undefined);
        assert.equal(options.redirect, 'error');
        assert.equal(options.mode, 'same-origin');
        assert.equal(options.credentials, 'same-origin');
        assert.equal(options.cache, 'no-store');
        assert.deepEqual(Object.entries(options.headers), [['X-SM-Login-Form', first.csrf]]);
        const response = await checkForm(f, { ...first, cookie });
        assert.equal(response.status, 200);
        assert.match(response.headers.get('cache-control'), /no-store/);
        if (ms === 15000) assert.equal(response.headers.has('set-cookie'), false);
        else {
          const value = response.headers.get('set-cookie');
          assert.match(value, /^__Host-sm-renew=[a-f0-9]{32}\.[a-f0-9]{64}\.[a-f0-9]{64}; Path=\/; Secure; HttpOnly; SameSite=Strict; Max-Age=300$/);
          cookie = [cookie, value.split(';')[0]].filter(Boolean).join('; ');
        }
        Object.defineProperty(response, 'url', { value: f.target.origin + path });
        return response;
      });
      const hash = createHash('sha256').update(tab.source).digest('base64');
      assert.ok(csp.endsWith("script-src 'sha256-" + hash + "'; connect-src 'self'"));
      assert.doesNotMatch(csp, /unsafe-|https?:/);
      tab.document.hidden = true;
      tab.events.visibilitychange();
      tab.document.hidden = false;
      tab.events.visibilitychange();
      clock.now += ms;
      f.state.now = clock.now;
      f.owners.clear();
      await tab.submit(false);
      assert.equal(count, 0);
      await Promise.all([tab.submit(), tab.submit()]);
      assert.equal(count, 1);
      assert.equal(tab.sent.length, 1);
      assert.equal(tab.sent[0] === first.csrf, ms === 15000);
      assert.deepEqual([f.requests.length, f.admissions.length], before);
      const entry = { cookie, csrf: tab.sent[0] };
      const result = await post(f.send, 'login', entry, credentials);
      if (ms !== 15000) assert.match(result.headers.getSetCookie()[1], /^__Host-sm-renew=; .*Max-Age=0$/);
      const second = await page(result);
      assert.match(second.html, /Paso 2 de 2/);
      verifyTotpDocument(second.html, result.headers.get('content-security-policy'));
      assert.ok([401,403,409].includes((await post(f.send, 'login', entry, credentials)).status));
      assert.equal(f.admissions.length, before[1] + 1);
      assert.equal(f.requests.slice(before[0]).filter(path => path === '/auth/v1/token').length, 1);
      assert.equal((await finish(f.send, second)).status, 303);
    }
  }
});

test('una comprobación tardía no sustituye otro acceso, reto TOTP ni sesión', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  for (const headers of [{ origin: 'null' }, { 'sec-fetch-site': 'cross-site' }, { 'x-sm-login-form': 'x' },
    { cookie: first.cookie + '; ' + first.cookie }, { authorization: 'invalid' }]) {
    denied(await checkForm(f, first, headers), 403);
  }
  denied(await checkForm(f, first, {}, '/admin/login?extra'), 403);
  denied(await post(f.send, 'login', first, credentials, { 'CF-Connecting-IP': ip, 'x-sm-login-form': first.csrf }), 403);
  assert.equal(f.requests.length + f.admissions.length, 0);
  const late = await checkForm(f, { ...first, cookie: '' });
  const extra = late.headers.get('set-cookie').split(';')[0];
  const other = await page(await get(f.send));
  denied(await checkForm(f, { ...first, cookie: other.cookie }), 409);
  const totp = await page(await post(f.send, 'login', other, credentials));
  denied(await checkForm(f, { ...first, cookie: totp.cookie }), 409);
  denied(await post(f.send, 'login', { cookie: totp.cookie + '; ' + extra, csrf: await late.text() }, credentials), 403);
  const active = await finish(f.send, { ...totp, cookie: totp.cookie + '; ' + extra });
  assert.equal(active.status, 303);
  const cookie = active.headers.getSetCookie()[0].split(';')[0];
  denied(await checkForm(f, { ...first, cookie }), 409);
  const change = await page(await f.send(new Request(f.target.origin + '/admin/login', { headers: { cookie } })), cookie);
  assert.doesNotMatch(change.html, /<script/);
  assert.equal((await get(f.send, cookie)).status, 200);
  assert.equal(f.requests.filter(path => path.endsWith('/logout')).length, 0);
});

test('respuesta contradictoria o reloj en retroceso bloquean sin POST ni reintento', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  for (const error of ['status', 'url', 'body', 'back', 'redirected', 'mime']) {
    let calls = 0;
    const tab = loginDocument(first, f.target, async () => {
      calls++;
      if (error === 'back') tab.clock.wall--;
      const response = new Response(error === 'body' ? 'invalid' : first.csrf, { status: error === 'status' ? 503 : 200 });
      if (error === 'redirected') Object.defineProperty(response, 'redirected', { value: true });
      if (error === 'mime') response.headers.set('content-type', 'text/html');
      Object.defineProperty(response, 'url', { value: error === 'url' ? 'https://example.invalid/admin/login' : f.target.origin + '/admin/login' });
      return response;
    });
    await tab.submit();
    await tab.submit();
    assert.equal(calls, 1);
    assert.equal(tab.notice.hidden, false);
    assert.equal(tab.sent.length, 0);
  }
  assert.equal(f.admissions.length + f.requests.length, 0);
});

test('GET interrumpido permite otro Enter en el mismo documento y un solo POST', async t => {
  const f = direct(t);
  for (const problem of ['network', 'hidden', 'exit', 'timeout']) {
    const first = await page(await get(f.send));
    const before = f.requests.length;
    let calls = 0, release, cookie;
    const pending = new Promise(resolve => { release = resolve; });
    const tab = loginDocument(first, f.target, async (path, options) => {
      calls++;
      assert.equal(options.headers['X-SM-Login-Form'], first.csrf);
      if (calls === 1) {
        await pending;
        if (problem === 'network') throw new TypeError();
        if (problem === 'timeout') tab.clock.monotonic += 10000;
      }
      const result = await checkForm(f, { ...first, cookie: '' });
      cookie = result.headers.get('set-cookie').split(';')[0];
      Object.defineProperty(result, 'url', { value: f.target.origin + path });
      return result;
    });
    const interrupted = tab.submit();
    if (problem === 'hidden') {
      tab.document.hidden = true;
      tab.events.visibilitychange();
      tab.document.hidden = false;
    }
    if (problem === 'exit') tab.events.pagehide();
    await tab.submit();
    assert.ok(tab.button.disabled);
    assert.equal(calls, 1);
    release();
    await interrupted;
    assert.equal(tab.button.disabled, false);
    assert.equal(tab.notice.hidden, false);
    assert.match(tab.notice.textContent, /Continuar/);
    assert.equal(calls, 1);
    assert.equal(tab.sent.length, 0);
    assert.equal(f.requests.length, before);
    f.state.now += 301000;
    const retry = tab.submit();
    assert.equal(tab.notice.hidden, true);
    assert.ok(tab.button.disabled);
    await Promise.all([retry, tab.submit()]);
    await tab.submit();
    assert.equal(calls, 2);
    assert.equal(tab.sent.length, 1);
    const result = await post(f.send, 'login', { cookie, csrf: tab.sent[0] }, credentials);
    assert.match((await page(result)).html, /Paso 2 de 2/);
    assert.equal(f.requests.slice(before).filter(path => path === '/auth/v1/token').length, 1);
  }
});

test('la incertidumbre al iniciar el envío nativo nunca habilita un segundo POST', async t => {
  const f = direct(t);
  const first = await page(await get(f.send));
  let calls = 0;
  const tab = loginDocument(first, f.target, async path => {
    calls++;
    const response = await checkForm(f, first);
    Object.defineProperty(response, 'url', { value: f.target.origin + path });
    return response;
  }, () => { throw new Error('resultado desconocido'); });
  await tab.submit();
  await tab.submit();
  assert.equal(calls, 1);
  assert.ok(tab.button.disabled);
  assert.equal(tab.sent.length, 1);
  assert.equal(tab.notice.hidden, false);
  assert.doesNotMatch(tab.notice.textContent, /Continuar/);
});

import { withInvitation } from './invite.mjs';
import { qrRows } from './invite-qr.mjs';

const invitePath = '/admin/login?alta=1';
const invitation = { step: 'invite', token_hash: 't'.repeat(64) };
const newPassword = 'ficticia de prueba';
function onboarding(t) {
  const f = fixture(t);
  const { env, state, target } = f;
  const issuer = free + '/auth/v1';
  const owners = new Map(), calls = [];
  const user = { id: subjects.a, email: 'prueba@example.invalid', aud: 'authenticated',
    role: 'authenticated', invited_at: new Date(time - 1000).toISOString(), email_confirmed_at: new Date(time).toISOString() };
  const jwt = aal => 'test.' + encode({ aal, exp: time / 1000 + 900, amr: [{ method: 'totp' }],
    iss: issuer, role: user.role, aud: user.aud, sub: user.id, session_id: subjects.b }) + '.test';
  async function transport(request) {
    const body = request.method === 'GET' ? null : await request.json();
    const route = request.url.slice(issuer.length);
    calls.push(request.method + ' ' + route);
    assert.equal(request.url, issuer + route);
    assert.ok(!route.includes('?') && !route.includes(invitation.token_hash));
    assert.equal(request.headers.get('apikey'), env.SUPABASE_FREE_PUBLISHABLE_KEY);
    assert.equal(request.headers.get('X-Supabase-Api-Version'), '2024-01-01');
    assert.equal(request.credentials, 'omit');
    assert.equal(request.redirect, 'error');
    const deny = (code, status = 403) => Response.json({ code }, { status });
    if (route === '/verify') {
      assert.equal(request.headers.has('authorization'), false);
      if (state.used || state.expired || body.token_hash !== invitation.token_hash) return deny('otp_expired');
      assert.deepEqual(body, { type:state.recovery?'recovery':'invite', token_hash:invitation.token_hash });
      state.used = true;
      return Response.json({ user, access_token: jwt('aal1'), refresh_token: 'never-return' });
    }
    assert.equal(request.headers.get('authorization'), 'Bearer ' + jwt(state.finished && !state.low ? 'aal2' : 'aal1'));
    if (route === '/user' && request.method === 'GET') {
      if (state.changed) return Response.json({ ...user, id: subjects.b });
      if (state.unconfirmed) return Response.json({ ...user, email_confirmed_at: null });
      const factors = state.existing || state.finished
        ? [{ id: state.other ? subjects.b : factor, factor_type:'totp', status:'verified' }] : [];
      return Response.json({ ...user, factors });
    }
    assert.equal(request.method, route === '/user' ? 'PUT' : 'POST');
    if (route === '/user') {
      if (body.password !== newPassword) return deny('weak_password',422);
      return Response.json(user);
    }
    if (route === '/factors') {
      assert.deepEqual(body, { factor_type: 'totp', issuer: 'StudiaMatch' });
      return Response.json({ id:factor, type:'totp', totp: { secret:'ABC2'.repeat(8), qr_code:'never-render' } });
    }
    if (route === '/factors/' + factor + '/challenge') return Response.json({ id: subjects.a });
    assert.equal(route, '/factors/' + factor + '/verify');
    if (body.code !== '012345') return deny('mfa_verification_failed');
    assert.equal(body.challenge_id, subjects.a);
    state.finished = true;
    return Response.json({ access_token: jwt(state.low ? 'aal1' : 'aal2') });
  }
  const ready=async()=>'20261229032727';
  Object.assign(env,{CERT_PANEL_VERSION:'20261229032727',
    CERT_PANEL:{ready,render:assert.fail,command:assert.fail},
    CERT_ENROL:{ready,deadline:assert.fail,send:assert.fail,async complete(token,id,verified,session){
      state.completions=(state.completions??0)+1;
      return state.finished && token===jwt('aal2') && id===subjects.a && verified===factor &&
        session===subjects.b && !state.noMember;
    }}});
  const normal = directAccess(sessionClass(class {}), f.transport, target);
  const edge = withInvitation(normal, transport, target);
  env.ADMIN_SESSIONS = {
    idFromName: name => name,
    get(name) {
      if (!name.includes('invite:')) {
        const ctx = context();
        return new edge.AdminSession({ storage: ctx.storage, waitUntil() {} }, env);
      }
      assert.ok(name.startsWith(target.sessionPrefix + 'invite:'));
      if (!owners.has(name)) owners.set(name, new edge.AdminSession({ storage: context().storage }, env));
      return owners.get(name);
    },
  };
  async function send(data, { url = origin + invitePath, settings = env, source = origin } = {}) {
    const req = new Request(url, { method: data ? 'POST' : 'GET', body: data && JSON.stringify(data),
      headers: { 'CF-Connecting-IP': ip, 'sec-fetch-site':'same-origin', origin: source, 'content-type':'application/json' } });
    Object.defineProperty(req, 'cf', { value:{ colo:'LAB' } });
    return edge.fetch(req, settings);
  }
  async function step(body, expected) {
    const response = await send(body);
    assert.equal(response.status,200);
    assert.match(response.headers.get('cache-control'),/no-store/);
    assert.equal(response.headers.has('set-cookie'),false);
    const result = await response.text();
    assert.doesNotMatch(result,/example.invalid|never-|access_token|refresh_token|ABC2|\.test|ficticia/);
    const next = JSON.parse(result);
    assert.equal(next.step,expected);
    return next;
  }
  const password = async () => ({ ...await step(invitation,'password'), password: newPassword });
  const totp = async () => {
    const {ticket,step: name,qr} = await step(await password(),'totp');
    assert.deepEqual(qr, qrRows('ABC2'.repeat(8)));
    return { step:name, ticket, code:'012345' };
  };
  return { ...f, send, step, password, totp, calls, owners };
}

test('007 sin panel y alta disponibles no se consume el enlace ni se confirma sin membresía',async t=>{
  const f=onboarding(t);
  for (const field of ['CERT_PANEL_VERSION','CERT_PANEL','CERT_ENROL']) {
    const settings={...f.env,[field]:undefined};
    denied(await f.send(invitation,{settings}),503);
    assert.equal((await f.send(null,{settings})).status,503);
  }
  for(const service of [f.env.CERT_PANEL,f.env.CERT_ENROL]){
    const ready=service.ready;
    service.ready=async()=>false;
    denied(await f.send(invitation),503);
    service.ready=async()=>{throw Error('Conexión rechazada');};
    denied(await f.send(invitation),503);
    service.ready=ready;
  }
  assert.equal(f.calls.length,0);
  f.state.noMember=true;
  const totp=await f.totp();
  denied(await f.send(totp),409);
  denied(await f.send(totp),409);
  assert.equal(f.state.completions,1);
});

test('alta de certificación, invitación única, contraseña, primer TOTP y AAL2 sin panel', async t => {
  const f = onboarding(t);
  const password = await f.password();
  denied(await f.send(invitation),403);
  const retry = await f.step({ ...password, password:'otra contraseña' }, 'password');
  assert.ok(retry.retry && retry.ticket !== password.ticket);
  denied(await f.send(password),409);
  const {ticket,qr} = await f.step({ ...password, ticket:retry.ticket },'totp');
  assert.equal(createHash('sha256').update(qr.join('')).digest('hex'),
    '171db0ca9ba1eb086fd258e7ff04994e5552c93746bb9530f270868dd70f1e81');
  const code = { ticket, step:'totp', code:'012345' };
  const wrong = await f.step({ ...code, code:'999999' },'totp');
  assert.ok(wrong.retry && wrong.ticket !== ticket);
  denied(await f.send(code),409);
  const once = { ...code, ticket:wrong.ticket };
  const replies = await Promise.all([f.send(once), f.send(once)]);
  assert.deepEqual(replies.map(r=>r.status).sort(),[200,409]);
  const ok = replies.find(r => r.ok);
  assert.equal(ok.headers.has('set-cookie'),false);
  assert.deepEqual(await ok.json(),{step:'done'});
  denied(await f.send(once),409);
  assert.equal(f.calls.filter(c=>c==='PUT /user').length,2);
  assert.equal(f.calls.filter(c=>c==='POST /factors').length,1);
  assert.equal(f.calls.filter(c=>c.endsWith('/challenge')).length,2);
  assert.equal(f.calls.some(c=>/logout|rpc|refresh/.test(c)),false);
  assert.equal(f.counters.length,0);
  assert.deepEqual(f.admissions.map(batch=>batch[0].kind),['login-ip','login-ip','mfa','mfa','mfa','mfa']);
});

for (const flag of ['expired','used','existing','unconfirmed','changed','low','other']) {
  test('alta denegada ante ' + flag, async t => {
    const f = onboarding(t);
    f.state[flag] = true;
    if (['low','other'].includes(flag)) denied(await f.send(await f.totp()),409);
    else {
      denied(await f.send(invitation),403);
      assert.ok(f.calls.length <= 2);
    }
    assert.equal(f.counters.length,0);
  });
}
test('alta caduca a los cinco minutos y no recupera Auth tras reinicio', async t => {
  const f = onboarding(t);
  const input = await f.password();
  f.state.now += 300000;
  denied(await f.send(input),409);
  f.owners.clear();
  denied(await f.send(input),409);
  assert.equal(f.calls.length,2);
});
test('alta aislada exige host, configuración, origen, token, cuota y entrada exacta', async t => {
  const f = onboarding(t);
  const closed = await f.send(null,{settings:{}});
  assert.equal(closed.status,503);
  assert.doesNotMatch(await closed.text(),/Aceptar invitación/);
  denied(await f.send(invitation,{settings:{}}),503);
  denied(await f.send(invitation,{url: productionTarget.origin + invitePath}),403);
  denied(await f.send(invitation,{source:productionTarget.origin}),403);
  denied(await f.send(invitation,{url: origin + invitePath + '&extra=1'}),403);
  denied(await f.send({...invitation, type:'recovery'}),400);
  denied(await f.send({...invitation,token_hash:'corto'}),400);
  assert.equal(f.calls.length,0);
  denied(await f.send({...invitation,token_hash:'x'.repeat(64)}),403);
  f.state.admission = () => new Response(null,{status:429,headers:{'Retry-After':'32'}});
  denied(await f.send(invitation),429);
  assert.equal(f.calls.length,1);
  assert.match((await page(await f.send(null,{url:origin+'/admin/login'}))).html,/Inicia sesión/);
});

for (const noMember of [false, true]) test(noMember
  ? 'alta sin acuse de membresía no anuncia la habilitación'
  : 'alta borra el fragmento antes de cualquier acción y solo usa el mismo origen', async t => {
  const f = onboarding(t);
  f.state.noMember = noMember;
  const response = await f.send();
  assert.equal(response.status,200);
  assert.equal(response.headers.has('set-cookie'),false);
  assert.equal(response.headers.get('referrer-policy'),'no-referrer');
  const html = await response.text();
  const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const css = html.match(/<style>([\s\S]*?)<\/style>/)[1];
  const csp = response.headers.get('content-security-policy');
  for (const text of [js,css]) assert.ok(csp.includes("'sha256-" + createHash('sha256').update(text).digest('base64') + "'"));
  assert.match(csp,/default-src 'none'.*form-action 'none'.*connect-src 'self'/);
  assert.doesNotMatch(html,/https?:|localStorage|sessionStorage|document.cookie|<a |<img |<iframe|unsafe-inline/);
  const valid = '#type=invite&token_hash=' + invitation.token_hash;
  for (const hash of ['', valid + '&type=invite', valid + '&token_hash=x', valid + '&next=panel',
      valid.replace('invite','recovery'), '#type=invite&token_hash=x', valid]) {
    const listeners = {}, ids = {}, seen = [];
    let posts = 0;
    const location = { hash, origin };
    const byId = id => ids[id] ??= { hidden:true, reset(){}, remove(){this.hidden=true;}, value:'', focus(){},
      addEventListener(name, fn){listeners[name]=fn;}, getContext(){return {fillRect(){}};} };
    runInNewContext(js, { location, URLSearchParams, AbortController, setTimeout:()=>{},
      history:{ replaceState(state,title,path) {
        assert.equal(path,invitePath);
        location.hash = '';
        seen.push('clean');
      } },
      window:{ addEventListener(name,fn){listeners[name]=fn;} },
      document:{ getElementById:byId },
      async fetch(path,init) {
        assert.equal(path,invitePath);
        assert.equal(location.hash,'');
        assert.equal(init.credentials,'omit');
        assert.equal(init.referrerPolicy,'strict-origin');
        assert.equal(init.redirect,'error');
        const data=JSON.parse(init.body);
        if (posts++ === 0) assert.deepEqual(data,invitation);
        const result = await f.send(data);
        Object.defineProperty(result,'url',{value:origin + invitePath});
        return result;
      },
    });
    assert.deepEqual(seen,['clean']);
    listeners.DOMContentLoaded();
    assert.equal(posts,0);
    if (hash !== valid) {
      assert.equal(listeners.submit,undefined);
      continue;
    }
    const submit = (isTrusted=true) => listeners.submit({isTrusted, preventDefault(){}});
    await submit(false);
    assert.equal(posts,0);
    await Promise.all([submit(),submit()]);
    assert.equal(posts,1);
    assert.equal(ids.credentials.disabled,false);
    ids.password.value=newPassword;
    await submit();
    assert.equal(posts,1);
    ids.repeat.value=newPassword;
    await submit();
    assert.equal(ids.password.value,'');
    assert.equal(ids.factor.disabled,false);
    ids.code.value='012345';
    await submit();
    assert.equal(posts,3);
    assert.equal(ids.code.value,'');
    assert.equal(ids.setup.hidden,true);
    assert.equal(f.state.completions,1);
    if (noMember) {
      assert.equal(ids.title.textContent,'No se pudo confirmar el alta');
      assert.doesNotMatch(ids.message.textContent,/cuenta está habilitada|Inicia sesión/);
      await submit();
      assert.equal(posts,3);
      continue;
    }
    assert.equal(ids.title.textContent,'Authenticator confirmado');
    assert.equal(ids.message.textContent,'Tu cuenta está habilitada. Inicia sesión con tu correo, contraseña y Authenticator.');
    await submit();
    assert.equal(posts,3);
    location.hash = valid;
    listeners.hashchange();
    assert.equal(location.hash,'');
    assert.equal(ids.title.textContent,'Enlace reabierto');
    assert.match(ids.message.textContent,/ya se confirmó/);
    await submit();
    assert.equal(posts,3);
  }
});

test('alta en la misma pestaña descarta los dos enlaces y cualquier respuesta tardía', async t => {
  const f = onboarding(t);
  for (const phase of ['closed', 'before', 'pending', 'history', 'submit']) {
    const response = await f.send(null,phase==='closed' ? {settings:{}} : {});
    assert.equal(response.status,phase==='closed' ? 503 : 200);
    assert.equal(response.headers.has('set-cookie'),false);
    assert.match(response.headers.get('cache-control'),/no-store/);
    const js = (await response.text()).match(/<script>([\s\S]*?)<\/script>/)[1];
    assert.ok(response.headers.get('content-security-policy').includes(createHash('sha256').update(js).digest('base64')));
    const location = { hash:'#type=invite&token_hash='+invitation.token_hash, origin };
    const events = {}, ids = {};
    let posts = 0, resolve, signal;
    runInNewContext(js, { location, URLSearchParams, AbortController, setTimeout(){},
      history:{ replaceState(state,title,path) { assert.equal(path,invitePath); location.hash=''; } },
      window:{ addEventListener(name,fn){events[name]=fn;} },
      document:{ getElementById(id){ return ids[id] ??= { hidden:true, value:'', focus(){},
        reset(){this.cleared=true;}, remove(){this.removed=true;}, addEventListener(name,fn){events[name]=fn;} }; } },
      fetch(path,init) {
        posts++;
        signal = init.signal;
        return new Promise(done=>{resolve=done;});
      },
    });
    assert.equal(location.hash,'');
    events.DOMContentLoaded?.();
    const submit = () => events.submit({isTrusted:true,preventDefault(){}});
    const pending = phase==='pending' ? submit() : null;
    if (phase!=='history') location.hash='#type=invite&token_hash='+'z'.repeat(64);
    if (phase==='submit') await submit();
    else events[phase==='history' ? 'popstate' : 'hashchange']();
    assert.equal(location.hash,'');
    if (phase==='closed') {
      assert.equal(events.submit,undefined);
      assert.equal(posts,0);
      continue;
    }
    if (pending) {
      assert.equal(signal.aborted,true);
      resolve({status:200,url:origin+invitePath,json:async()=>({step:'password',ticket:'a'.repeat(32)+'.'+'b'.repeat(64)})});
      await pending;
    }
    assert.ok(ids.setup.removed && ids.setup.cleared);
    assert.equal(ids.qr.width,0);
    assert.equal(ids.title.textContent,'Enlace reabierto');
    assert.match(ids.message.textContent,/pestaña nueva/);
    await submit();
    assert.equal(posts,phase==='pending' ? 1 : 0);
  }
  assert.equal(f.calls.length,0);
});

const pendingRpc = 'admin_get_course_queue_filtered';
const roleRpc = 'admin_current_user_role';
function navigate(f, panel, move, fields = {}, source = f.target.origin) {
  const view = panel.html.match(/name="view" value="([a-f0-9]{64})"/)[1];
  const body = new URLSearchParams({ view, move, editorial: 'pending_review', quality: '', institution: '', ...fields });
  const request = new Request(f.target.origin + '/admin/', {
    method: 'POST', headers: { origin: source, cookie: panel.cookie, 'CF-Connecting-IP': ip }, body,
  });
  Object.defineProperty(request, 'cf', { value: { colo: 'LAB' } });
  return f.send(request);
}

async function startQueue(f) {
  f.state.db = dataset();
  const { cookie } = await enter(f.send);
  const first = await page(await get(f.send, cookie), cookie);
  assert.deepEqual(f.state.calls, [roleRpc, roleRpc, roleRpc, facets, pendingRpc, count, roleRpc]);
  assert.equal(f.counters.length, 7);
  assert.match(first.html, /Total · 21.*Página 1 de 2/);
  assert.equal(first.html.match(/<li>/g).length, 20);
  return first;
}

const editableKeys = ['name','price_pen','price_status','mode','duration','description_long','syllabus',
  'target_audience','requirements','certification','benefits','objectives','start_date_text'];
async function editor(f) {
  const first = await startQueue(f);
  const panel = await page(await navigate(f,first,'open:0'),first.cookie);
  assert.match(panel.html,/Editar borrador/);
  assert.deepEqual([...panel.html.matchAll(/<textarea\s+name="([^"]+)"/g)].map(m=>m[1]),[...editableKeys,'reason']);
  assert.doesNotMatch(panel.html,/privado|aaaa-4aaa|roi_months|actor_label/);
  return panel;
}
function save(f,panel,fields={}) {
  const view = panel.html.match(/name="view" value="([a-f0-9]{64})"/)[1];
  const initial = sample(f.state.db.courses[0]).current_values;
  const values = Object.fromEntries(editableKeys.map(k=>[k,initial[k]??'']));
  const body = new URLSearchParams({view,move:'save',...values,reason:'Motivo reservado de prueba',...fields});
  const request = new Request(f.target.origin+'/admin/',{method:'POST',headers:{
    origin:f.target.origin,cookie:panel.cookie,'CF-Connecting-IP':ip,
  },body});
  Object.defineProperty(request,'cf',{value:{colo:'LAB'}});
  return f.send(request);
}

test('sin reenvío tras acuse perdido, cuota denegada o retirada del rol durante la espera',async t=>{
  for(const scenario of ['lost','quota','role','audit','definition']) {
    const f=direct(scenario==='lost'?t:null,certificationTarget,true);
    const panel=await editor(f);
    f.state.onWrite=async()=>{
      if(scenario==='role') f.state.role='user';
      if(scenario==='quota') f.state.denyAt=f.counters.length+1;
    };
    f.state.change=(op,args,result)=>{
      if(scenario==='lost' && op===update) throw new Error('acuse perdido');
      if(scenario==='audit' && op===audit) result[0].events[0].new_values.version=0;
      if(scenario==='definition' && op===detail) result[0].field_definitions[0].is_editable=false;
    };
    const response=await save(f,panel,{name:'Cambio de prueba'});
    assert.equal(response.status,scenario==='role'?401:503);
    assert.doesNotMatch(await response.text(),/Guardado por ti|Cambio de prueba|acuse perdido|privado/);
    denied(await save(f,panel,{name:'Repetición'}),scenario==='role'?401:409);
    assert.equal(f.state.calls.filter(op=>op===update).length,['lost','audit'].includes(scenario)?1:0);
  }
});

test('reabrir un borrador guardado y recibir 422 conserva la edición sin éxito anterior', async t => {
  const f = direct(t, certificationTarget, true);
  const panel = await editor(f);
  const saved = await page(await save(f, panel, {name:'Versión confirmada'}), panel.cookie);
  assert.match(saved.html, /Guardado por ti/);
  const edit = await page(await navigate(f, saved, 'edit'), panel.cookie);
  const changes = {name:'Nueva propuesta', duration:'55 horas', price_pen:'-2', reason:'Corrección del precio'};
  const invalid = await save(f, edit, changes);
  assert.equal(invalid.status, 422);
  const html = await invalid.text();
  assert.match(html, /No se guardaron los cambios/);
  for (const value of Object.values(changes)) assert.ok(html.includes(value + '</textarea>'));
  const writes = () => f.state.calls.filter(op => op === update).length;
  assert.equal(writes(), 1);
  assert.equal(f.state.db.course.version, 4);
  assert.equal(f.state.db.course.current_values.name, 'Versión confirmada');
  assert.deepEqual({edit:edit.html.includes('Guardado por ti'), invalid:html.includes('Guardado por ti')},
    {edit:false, invalid:false});
  const corrected = await save(f, {html, cookie:panel.cookie}, {...changes, price_pen:'90'});
  const confirmed = await page(corrected, panel.cookie);
  assert.equal(writes(), 2);
  assert.match(confirmed.html, /Guardado por ti/);
  assert.match(confirmed.html, /Revisión 5/);
  const preview = await page(await navigate(f, confirmed, 'preview'), panel.cookie);
  assert.doesNotMatch(preview.html, /Guardado por ti|Borrador guardado/);
  assert.match(preview.html, /Vista previa del borrador/);
  assert.match(preview.html, /Revisión 5/);
  assert.match(preview.html, /Nueva propuesta/);
  assert.equal(writes(), 2);
});

function decide(f, panel, move = 'publish', override = {}) {
  const view = panel.html.match(/name="view" value="([a-f0-9]{64})"/)[1];
  const request = new Request(f.target.origin + '/admin/', {
    method: 'POST', headers: { origin:f.target.origin, cookie:panel.cookie, 'CF-Connecting-IP':ip },
    body: new URLSearchParams({ view, move, reason:'Decisión de ensayo', ...override }),
  });
  Object.defineProperty(request, 'cf', { value:{colo:'LAB'} });
  return f.send(request);
}

async function reviewEdition(t, target, scenario = '') {
  const calls = [];
  const f = direct(t,target,true,async (project,actor,command) => {
    assert.equal(project,target.project);
    assert.equal(actor,target === productionTarget ? '55555555-5555-4555-8555-555555555555' : subjects.a);
    const db = f.state.db;
    const row = db.course;
    if (command.inspect) {
      assert.equal(command.course,row.course_id);
      if (scenario === 'missing') return { available:false };
      const first = {
        action:command.inspect, course:row.course_id, version:row.version, revision:4, edition:'41',
        proof:'a'.repeat(64), date:'2027-03-04', name:row.current_values.name,
        institution:row.institution_name, values:row.current_values,
        display:{category:'Datos',course_type:null,seniority_level:null,brochure_url:null},
      };
      if (scenario === 'both' && command.inspect === 'withdraw') {
        return [first, {...first,edition:'42',date:'2027-09-04',revision:5,proof:'b'.repeat(64)}];
      }
      return first;
    }
    const ref = command.confirm;
    if (scenario === 'both' && ref.action === 'withdraw') {
      assert.equal(ref.edition,'42');
      assert.equal(ref.proof,'b'.repeat(64));
    }
    calls.push(ref.action);
    assert.equal(command.reason,'Decisión de ensayo');
    if (scenario === 'stale') return { conflict:true, committed:false };
    row.version++;
    row.editorial_status = ref.action === 'publish' ? 'published' : 'pending_review';
    db.courses[0].editorial_status = row.editorial_status;
    if (scenario === 'lost') throw new Error('Acuse perdido');
    return { reference:scenario === 'wrong' ? {...ref,edition:'42'} : ref,
      committed:true, version:row.version, at:'2026-12-25T01:00:00Z' };
  });
  const edit = await editor(f);
  f.state.db.course.current_values.start_date = '2027-03-04';
  // Refresh the private baseline with the now dated course.
  const list = await page(await get(f.send,edit.cookie),edit.cookie);
  const fresh = await page(await navigate(f,list,'open:0'),edit.cookie);
  const saved = await page(await save(f,fresh,{name:'Ensayo vigente'}),edit.cookie);
  assert.doesNotMatch(saved.html,/value="publish"/);
  const preview = await page(await navigate(f,saved,'preview'),edit.cookie);
  assert.deepEqual(calls,[]);
  assert.doesNotMatch(preview.html,/a{64}|aaaa-4aaa|Decisión de ensayo/);
  return {f,preview,calls};
}

{
  const target = certificationTarget;
  test(target.admin+'decisión explícita de edición solo tras previa, retiro y reserva única', async t => {
    const {f,preview,calls} = await reviewEdition(t,target);
    assert.match(preview.html,/Aprobar y publicar esta edición/);
    denied(await decide(f,preview,'publish',{edition:'42'}),403);
    const receipt = await page(await decide(f,preview),preview.cookie);
    assert.match(receipt.html,/Publicación confirmada/);
    denied(await decide(f,preview),409);
    const list = await page(await get(f.send,preview.cookie),preview.cookie);
    const published = await page(await navigate(f,list,'filter',{editorial:'published'}),list.cookie);
    assert.match(published.html,/Revisar retiro/);
    const retire = await page(await navigate(f,published,'retire:0',{editorial:'published'}),list.cookie);
    assert.match(retire.html,/Confirmar retiro de esta edición/);
    assert.match(retire.html,/2027-03-04 · Revisión 4/);
    const out = await page(await decide(f,retire,'withdraw'),list.cookie);
    assert.match(out.html,/Retiro confirmado/);
    denied(await decide(f,retire,'withdraw'),409);
    assert.deepEqual(calls,['publish','withdraw']);
  });
}

test('decisión sin acuse, discordante, en conflicto o sin autorización nunca reenvía',async t => {
  for (const scenario of ['lost','wrong','stale','quota','role','other','missing']) {
    const {f,preview,calls} = await reviewEdition(scenario === 'lost' ? t : null,certificationTarget,scenario);
    if (scenario === 'missing') assert.doesNotMatch(preview.html,/value="publish"/);
    if (scenario === 'quota') f.state.onWrite=()=>{f.state.denyAt=f.counters.length+1;};
    if (scenario === 'role') f.state.onWrite=()=>{f.state.role='user';};
    if (scenario === 'other') f.state.other=true;
    const response = await decide(f,preview);
    const revoked = ['role','other'].includes(scenario);
    assert.equal(response.status, revoked ? 401 : scenario === 'stale' ? 409 : 503,scenario);
    const html = await response.text();
    assert.doesNotMatch(html,/Publicación confirmada|Ensayo vigente|Acuse perdido/);
    if (scenario === 'stale') {
      assert.equal(response.headers.get('location'),null);
      assert.match(response.headers.get('cache-control'),/no-store/);
      assert.match(html,/role="alert"[^>]*>La revisión o la vigencia cambió. No se aplicó la decisión\./);
      assert.match(html,/Cola editorial/);
      assert.match(html,/action="\/admin\/"/);
      assert.doesNotMatch(html,/Retiro confirmado|Borrador guardado|value="publish"|value="withdraw"/);
      const view = body => body.match(/name="view" value="([a-f0-9]{64})"/)[1];
      assert.notEqual(view(html),view(preview.html));
    }
    if (['lost','wrong'].includes(scenario)) assert.match(html,/No se pudo confirmar la decisión/);
    denied(await decide(f,preview),revoked ? 401 : 409);
    assert.deepEqual(calls,['lost','wrong','stale'].includes(scenario) ? ['publish'] : [],scenario);
  }
});

test('un puerto editorial nunca habilita la entrada de producción y sin puerto tampoco hay POST de panel', async t => {
  for (const [target, injected] of [[certificationTarget,false], [productionTarget,true]]) {
    const f = direct(target === certificationTarget ? t : null, target, injected);
    const { cookie } = await enter(f.send);
    const panel = await page(await get(f.send, cookie), cookie);
    assert.doesNotMatch(panel.html, /Cola editorial|name="view"|Solicitudes de información/);
    const request = new Request(target.origin + '/admin/', { method: 'POST',
      headers: { cookie, origin: target.origin, 'CF-Connecting-IP': ip }, body: new URLSearchParams({move:'publish'}) });
    Object.defineProperty(request, 'cf', {value:{colo:'LAB'}});
    denied(await f.send(request),404);
    assert.ok(f.state.calls.every(operation => operation === roleRpc));
  }
});

import { boundPanel } from './panel.mjs';
test('007 servicio del panel tras AAL2, firma por operación y bandeja privada solo en certificación', async t=>{
  assert.equal(boundPanel({}),undefined);
  const db=dataset(), ops=[], proofs=new Set();
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_PANEL:{
    render:async()=>{throw Error('No se pidió previa');},
    async command(body,signature,context){
      const q=JSON.parse(body);
      assert.equal(context.subject,subjects.a);
      assert.equal(context.session,subjects.b);
      assert.equal(context.token.split('.')[1],encode({sub:subjects.a,aal:'aal2',session_id:subjects.b}));
      assert.equal(q.sessionProof,createHash('sha256').update(subjects.b).digest('hex'));
      assert.ok(!body.includes(context.token));
      assert.equal(q.project,certificationTarget.project);
      assert.equal(q.actor,subjects.a);
      assert.match(q.roleProof,/^[0-9a-f]{64}$/);
      assert(!proofs.has(q.roleProof));
      proofs.add(q.roleProof);
      assert.equal(signature,sign('a'.repeat(64),'studiamatch-panel-v1\n'+body));
      ops.push(q.operation);
      if(q.operation==='identity')return {alias:'Alba Norte · SM-1234567890'};
      if(q.operation==='contacts') return [{course:'Ficha en consulta',email:'prueba@example.invalid'}];
      if(q.operation===pendingRpc) return db.courses.slice(0,21);
      return answer(db,q.operation,q.args)[0];
    },
  }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  const {cookie}=await enter(f.send);
  assert.deepEqual(ops,[]);
  const view=await page(await get(f.send,cookie),cookie);
  assert.deepEqual(ops,['identity',facets,pendingRpc,count,'contacts']);
  assert.match(view.html,/Ficha en consulta/);
  assert.match(view.html,/Alba Norte · SM-1234567890/);
  assert.match(view.html,/Curso de ensayo 1/);
  assert.doesNotMatch(view.html,/roleProof|actor_label|manual_overrides/);
  f.state.role=null;
  assert.notEqual((await get(f.send,cookie)).status,200);
  assert.equal(ops.length,5);
});

test('007 recuperación conserva el TOTP, sin sesión, alta, cambio de factor ni repetición',async t=>{
  const f=onboarding(t);
  delete f.env.CERT_PANEL_VERSION;
  delete f.env.CERT_PANEL;
  delete f.env.CERT_ENROL;
  const url=origin+'/admin/login?recuperar=1';
  const send=data=>f.send(data,{url});
  denied(await send(invitation),503);
  f.env.CERT_PANEL_VERSION='20261229032727';
  f.state.recovery=f.state.existing=true;
  const html=await (await send()).text();
  assert.match(html,/type=recovery/);
  assert.doesNotMatch(html,/type=invite/);
  const first=await (await send(invitation)).json();
  assert.equal(first.step,'totp');
  assert.equal(first.qr,undefined);
  denied(await send({...first,step:'password',password:newPassword}),409);
  denied(await f.send({...first,code:'012345'}),503);
  const next=await (await send({...first,code:'012345'})).json();
  assert.equal(next.step,'password');
  assert(!f.calls.includes('PUT /user'));
  const payload={...next,password:newPassword};
  const final=await send(payload);
  assert(!final.headers.has('set-cookie'));
  assert.deepEqual(await final.json(),{step:'done'});
  denied(await send(payload),409);
  assert.equal(f.calls.filter(x=>x==='PUT /user').length,1);
  assert(!f.calls.includes('POST /factors'));
});
test('007 la recuperación falla sin factor previo', async t=>{
  const f=onboarding(t);f.state.recovery=true;f.env.CERT_PANEL_VERSION='20261229032727';
  denied(await f.send(invitation,{url:origin+'/admin/login?recuperar=1'}),403);
  assert(!f.calls.includes('PUT /user'));
});
test('007 UI de usuario editorial con MFA, sin administración ni bandeja',async t=>{
  const db=dataset(),ops=[];
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_PANEL:{
    render:async()=>assert.fail(),
    async command(body){
      const q=JSON.parse(body);ops.push(q.operation);
      if(q.operation==='identity')return {alias:'Alba Norte · SM-1234567890'};
      if(q.operation===facets)return {...answer(db,facets,{})[0],issues:[
        {institution:'Norte',reason:'date',source:'https://ensayo.invalid/inicio'},
        {institution:'Sur',reason:'identity',source:'https://ensayo.invalid/?privado=omitido'}]};
      if(q.operation===pendingRpc)return db.courses.slice(0,21);
      return answer(db,q.operation,q.args)[0];
    }
  }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  f.state.role='user';
  const {cookie}=await enter(f.send);
  const view=await page(await get(f.send,cookie),cookie);
  assert.deepEqual(ops,['identity',facets,pendingRpc,count]);
  assert.match(view.html,/Norte · Revisa fecha de inicio.*href="https:\/\/ensayo.invalid\/inicio"/);
  assert.match(view.html,/Sur · Revisa identidad de la ficha.*Fuente original sin verificar/);
  assert(!view.html.includes('privado=omitido'));
  assert.match(view.html,/Curso de ensayo 1/);
  assert.match(view.html,/Rol activo · Usuario/);
  assert.match(view.html,/Alba Norte · SM-1234567890.*a@example.invalid/s);
  assert.doesNotMatch(view.html,/Administrar portal|control:open|Solicitudes de información|Revisar retiro|Harvester|control:directory/);
});

import {formPage} from './access-forms.mjs';
test('007 enlace de ficha al inicio, cambios y decisión separados, sin enlaces no verificados',async()=>{
  const source='https://ensayo.invalid/ficha/';
  const draft={mode:'edit',institution:'Ensayo',missing:['mode','duration'],values:{name:'Título'},version:4,revision:3,
    changes:[{field:'name',before:'Texto previo',after:'Texto nuevo',author:'SM-123',role:'user',revision:3,at:'fecha',recent:true}],
    lastDecision:{author:'SM-321',action:'approve',revision:2,role:'admin',reason:'Razón diferente',at:'anterior'}};
  const view=source=>formPage('logout','a'.repeat(64),'user','Certificación',null,false,
    {draft:{...draft,source},csrf:'b'.repeat(64),memberRole:'user',email:'ensayo@example.invalid'}).text();
  const html=await view(source);
  assert.match(html,/target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="https:\/\/ensayo.invalid\/ficha\/"/);
  assert.ok(html.includes('Fuente original · '+source+'</a>'));
  assert(html.indexOf('Fuente original')<html.indexOf('name="name"'));
  assert.match(html,/Revisión necesaria · Modalidad, Duración/);
  assert.match(html,/Revisión 3/);
  assert.match(html,/Texto previo → Texto nuevo.*SM-123 · user/s);
  assert.match(html,/SM-321 · admin.*Razón diferente/s);
  assert.doesNotMatch(html,/control:quality/);
  for(const invalid of [null,42,source+'?x',source+'#x','javascript:void(0)','https://ensayo.invalid/']){
    assert.match(await view(invalid),/Fuente original sin verificar/);
  }
});

test('007 administración con CSRF rota la vista, reserva antes de enviar y no reintenta una entrega dudosa',async t=>{
  const db=dataset(),log=[];
  const event=crypto.randomUUID();
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_INVITE_TTL:'90',
    CERT_ENROL:{deadline:ttl=>({expires:Math.floor(Date.now()/1000)+ttl,authority:'c'.repeat(64)}),async send(ticket,address){
      assert.equal(ticket,event);assert.equal(address,'alta@example.invalid');log.push('envío');return false;
    }},CERT_PANEL:{
      render:async()=>assert.fail(),
      async command(body){
        const q=JSON.parse(body);
        if(q.operation==='identity')return {alias:'Alba Norte · SM-1234567890'};
        if(q.operation===pendingRpc)return db.courses.slice(0,21);
        if(q.operation==='contacts')return [];
        if(q.operation==='manage'){
          if(q.args.action==='overview')return {members:[],audit:[],pending:[],flows:[]};
          assert.equal(q.args.workName,'Luz Sierra');assert.equal(q.args.authority,'c'.repeat(64));
          assert.equal(q.args.action,'invite');assert.equal(q.args.role,'user');
          assert(!body.includes('alta@example.invalid'));
          assert.equal(q.args.recipient,createHash('sha256').update('alta@example.invalid').digest('hex'));
          log.push('reserva');return {committed:true,event};
        }
        return answer(db,q.operation,q.args)[0];
      }
    }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  const {cookie}=await enter(f.send);
  function post(html,move,fields={}){
    const view=html.match(/name="view" value="([a-f0-9]{64})"/)[1];
    const request=new Request(origin+'/admin/',{method:'POST',headers:{origin,cookie,'CF-Connecting-IP':ip},
      body:new URLSearchParams({view,move:'control:'+move,...fields})});
    Object.defineProperty(request,'cf',{value:{colo:'LAB'}});
    return f.send(request);
  }
  const queue=await page(await get(f.send,cookie),cookie);
  const controls=await page(await post(queue.html,'open'),cookie);
  assert.match(controls.html,/Enviar invitación/);
  const send=()=>post(controls.html,'invite',{role:'user',workName:'Luz Sierra',reason:'Colaboración de laboratorio',address:'alta@example.invalid'});
  const after=await page(await send(),cookie);
  assert.match(after.html,/No se confirmó la operación/);
  assert.doesNotMatch(after.html,/alta@example.invalid|Operación confirmada/);
  assert.equal((await send()).status,409);
  assert.deepEqual(log,['reserva','envío']);
});

test('011 catálogo privado de un uso en el panel MFA. Elegir, guardar sin clave y rechazar formulario repetido',async t=>{
  const db=dataset(),calls=[];
  const provider='groq',model='gpt-oss-20b',key='gsk_'+crypto.randomUUID();
  const envelope={provider,model,cipher:'a'.repeat(64),tag:'b'.repeat(32),iv:'c'.repeat(24)};
  const flow={station:'FG2',configured:false,generation:'0',chain:[]};
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_CUSTODY:{async directory(refresh){
    return refresh?{source:'index',entries:[{name:'Groq',id:'groq'},{name:'Otra',id:'otra'}],enabled:['groq']}:
      {source:'local',enabled:['groq']};
  },async catalog(name,supplied){
    assert(name===provider && supplied===key);calls.push('consulta');return [envelope];
  }},CERT_PANEL:{
    render:async()=>assert.fail(),
    async command(body){
      assert(!body.includes(key));
      const q=JSON.parse(body);
      if(q.operation==='identity')return {alias:'Admin · SM-1234567890'};
      if(q.operation===pendingRpc)return db.courses.slice(0,21);
      if(q.operation==='contacts')return [];
      if(q.operation==='manage')return {members:[],audit:[],pending:[],flows:[{...flow}]};
      if(q.operation==='settings'){
        assert.equal(q.args.change,'put');assert.deepEqual(q.args.sealed,envelope);
        assert.equal(q.args.generation,'0');
        calls.push('cambio');Object.assign(flow,{generation:'1',configured:true,chain:[{provider,model}]});
        return {committed:true,event:crypto.randomUUID()};
      }
      return answer(db,q.operation,q.args)[0];
    }
  }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  const {cookie}=await enter(f.send);
  const post=(page,action,fields={})=>{
    const view=page.html.match(/name="view" value="([a-f0-9]{64})"/)[1];
    const request=new Request(origin+'/admin/',{method:'POST',headers:{origin,cookie,'CF-Connecting-IP':ip},
      body:new URLSearchParams({view,move:'control:'+action,...fields})});
    Object.defineProperty(request,'cf',{value:{colo:'LAB'}});
    return f.send(request);
  };
  const first=await page(await get(f.send,cookie),cookie);
  const controls=await page(await post(first,'open'),cookie);
  assert.doesNotMatch(controls.html,/name="key"/);
  const directory=await page(await post(controls,'directory',{slot:'0'}),cookie);
  assert.match(directory.html,/Sin integración revisada/);
  const results=await page(await post(directory,'search',{query:'GrOq'}),cookie);
  assert.match(results.html,/1 de 2 en el directorio/);
  assert.doesNotMatch(results.html,/name="key"|name="model"/);
  const selected=await page(await post(results,'select:0',{provider}),cookie);
  assert.match(selected.html,/Clave API de Groq/);
  assert.match(selected.html,/Validar clave y consultar modelos/);
  const lookup=()=>post(selected,'catalog:groq',{key});
  const offer=await page(await lookup(),cookie);
  assert.match(offer.html,/openai\/gpt-oss-20b/);
  assert.doesNotMatch(offer.html,/gpt-oss-120b/);
  assert.equal((await lookup()).status,409);
  const save=()=>post(offer,'put:groq',{model,reason:'Selección de prueba'});
  const saved=await page(await save(),cookie);
  assert.match(saved.html,/Operación confirmada/);
  assert.match(saved.html,/Guardado para FG2 · Groq · openai\/gpt-oss-20b/);
  assert.match(saved.html,/Desactivar Groq/);
  assert.equal((await save()).status,409);
  const reloaded=await page(await post(saved,'open'),cookie);
  assert.match(reloaded.html,/Principal · Groq/);
  for(const item of [controls,directory,selected,offer,saved,reloaded])assert(!item.html.includes(key)&&!item.html.includes(envelope.cipher));
  assert.deepEqual(calls,['consulta','cambio']);
});

test('012 horarios por flujo. Vista de un uso, motivo, cancelación y relectura sin repetir',async t=>{
  const db=dataset(),writes=[];
  const flows=[
    {station:'FG1',paused:false,minute:490,next:'2030-03-22T08:10:00'},
    {station:'FG2',paused:true,minute:0,next:null,generation:'1',chain:[]},
    {station:'FG3',paused:false,minute:null,next:null},
  ].map((f,i)=>({...f,days:[[1,2,3,4,5,6,7],[1,3,7],[]][i],scheduleRevision:f.station+':1'}));
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_PANEL:{
    render:async()=>assert.fail(),
    async command(body){
      const {operation,args}=JSON.parse(body);
      if(operation==='identity')return {alias:'Admin de ensayo'};
      if(operation===pendingRpc)return db.courses.slice(0,21);
      if(operation==='contacts')return [];
      if(operation==='manage')return {members:[],audit:[],pending:[],flows:structuredClone(flows)};
      if(operation==='settings'){
        writes.push(args);
        if(writes.length>1)throw Error('Acuse perdido');
        Object.assign(flows[1],{paused:args.paused,minute:args.minute,days:args.days,scheduleRevision:'FG2:2'});
        return {committed:true,event:crypto.randomUUID()};
      }
      return answer(db,operation,args)[0];
    }
  }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  const {cookie}=await enter(f.send);
  function submit(screen,action,fields={}){
    const view=screen.html.match(/name="view" value="([a-f0-9]{64})"/)[1];
    const request=new Request(origin+'/admin/',{method:'POST',headers:{origin,cookie,'CF-Connecting-IP':ip},
      body:new URLSearchParams({view,move:'control:'+action,...fields})});
    Object.defineProperty(request,'cf',{value:{colo:'LAB'}});
    return f.send(request);
  }
  const go=async (...args)=>page(await submit(...args),cookie);
  const start=await go(await page(await get(f.send,cookie),cookie),'open');
  assert.match(start.html,/22\/03\/2030 · 08:10/);
  assert.match(start.html,/Sin programar/);
  assert.equal(start.html.match(/value="control:edit:FG[123]"/g).length,3);
  assert.match(start.html,/href="#horarios"/);
  assert.match(start.html,/Lun, Mié, Dom/);
  assert.doesNotMatch(start.html,/FG2:1/);
  const edit=await go(start,'edit:FG2');
  assert.match(edit.html,/name="station" value="FG2"[\s\S]*value="pause" selected[\s\S]*name="time" value="00:00"/);
  assert.deepEqual([...edit.html.matchAll(/name="day(\d)" value="1" checked/g)].map(m=>m[1]),['1','3','7']);
  const back=await go(edit,'back');
  assert.doesNotMatch(back.html,/name="station"/);
  const input={station:'FG2',status:'resume',frequency:'manual',time:'',reason:'Operación manual'};
  const cross=await go(await go(back,'edit:FG1'),'schedule',input);
  assert.match(cross.html,/No se confirmó/);
  const weekly={...input,frequency:'weekly',time:'00:30'};
  const none=await go(await go(cross,'edit:FG2'),'schedule',weekly);
  assert.match(none.html,/Selecciona al menos un día/);
  const invalid=await go(none,'schedule',{...weekly,day1:'1',time:'24:00'});
  assert.match(invalid.html,/entre 00:00 y 23:59/);
  const blank=await go(invalid,'schedule',{...input,reason:'         '});
  assert.match(blank.html,/Escribe un motivo/);
  assert.equal(writes.length,0);
  const saved=await go(blank,'schedule',input);
  assert.match(saved.html,/Horario de FG2 guardado/);
  assert.equal((await submit(blank,'schedule',input)).status,409);
  assert.deepEqual(writes,[{action:'schedule',station:'FG2',paused:false,minute:null,days:[],scheduleRevision:'FG2:1',reason:input.reason}]);
  const reloaded=await go(saved,'edit:FG2');
  assert.match(reloaded.html,/value="resume" selected[\s\S]*name="time" value=""/);
  const lost=await go(reloaded,'schedule',{...weekly,day2:'1',day5:'1',status:'pause',time:'23:59'});
  assert.match(lost.html,/No se confirmó el cambio/);
  assert.doesNotMatch(lost.html,/Horario de FG2 guardado|Acuse perdido/);
  assert.equal(writes.length,2);
  assert.equal(writes[1].scheduleRevision,'FG2:2');
  assert.deepEqual(writes[1].days,[2,5]);
  assert.equal(writes[1].minute,1439);
  assert.equal(writes[1].paused,true);
});

test('013 la vista de Admin confirma una única referencia privada con motivo en /admin/',async t=>{
  const db=dataset(),calls=[];
  const item={action:'FG2',name:'Escuela & Prueba',url:'https://curso.invalid/uno',ref:crypto.randomUUID(),
    digest:'a'.repeat(64),target:'b'.repeat(64),rule:'c'.repeat(64),operator:'d'.repeat(64),
    expires:new Date(Date.now()+200000).toISOString(),until:new Date(Date.now()+300000).toISOString(),state:'pending'};
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_PANEL:{
    render:async()=>assert.fail(),
    async command(body){
      const {operation,args}=JSON.parse(body);
      if(operation==='identity')return {alias:'Operación de prueba'};
      if(operation===pendingRpc)return db.courses.slice(0,21);
      if(operation==='contacts')return [];
      if(operation==='manage'){
        if(args.action==='overview')return {members:[],audit:[],pending:[],flows:[],orders:[{...item},{...item,action:'origin',state:'recorded',
          ref:crypto.randomUUID(),digest:'e'.repeat(64)}]};
        calls.push(args);
        item.state='confirmed';
        return {committed:true,event:crypto.randomUUID()};
      }
      return answer(db,operation,args)[0];
    }
  }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  const {cookie}=await enter(f.send);
  function post(html,move,fields={}){
    const view=html.match(/name="view" value="([a-f0-9]{64})"/)[1];
    const request=new Request(origin+'/admin/',{method:'POST',headers:{origin,cookie,'CF-Connecting-IP':ip},
      body:new URLSearchParams({view,move:'control:'+move,...fields})});
    Object.defineProperty(request,'cf',{value:{colo:'LAB'}});
    return f.send(request);
  }
  const queue=await page(await get(f.send,cookie),cookie);
  const controls=await page(await post(queue.html,'open'),cookie);
  assert.ok(controls.html.includes(item.url) && controls.html.includes(item.digest) &&
    controls.html.includes('Escuela &amp; Prueba') && !controls.html.includes(item.ref));
  // Órdenes y horarios comparten la base de tarjeta, solo Editar puede flotar.
  const cards=[...controls.html.matchAll(/<article class="pilot-order">([\s\S]*?)<\/article>/g)];
  assert.equal(cards.length,2);
  assert.match(cards[0][1],/<textarea[^>]*name="reason"[\s\S]*control:confirm-order:0/);
  assert.doesNotMatch(cards[1][1],/<form/);
  const css=controls.html.match(/<style>([\s\S]*?)<\/style>/)[1];
  assert.doesNotMatch(css,/\.schedules\s+article\s*>\s*form/,'El formulario de la orden debe quedar en el flujo de su tarjeta');
  assert.match(css,/#horarios article > form\s*\{\s*float:\s*right/);
  const reason='Verificación de fuente';
  const send=()=>post(controls.html,'confirm-order:0',{reason});
  const after=await page(await send(),cookie);
  assert.match(after.html,/Orden autorizada/);
  assert.doesNotMatch(after.html,/control:confirm-order/);
  assert.equal((await send()).status,409);
  assert.deepEqual(calls,[{action:'confirm_order',reason,digest:item.digest,ref:item.ref}]);
});

for(const mode of ['now','night'])test('014 un permiso de certificación con motivo y revocación en la misma vista · '+mode,async t=>{
  const db=dataset(),writes=[];
  const planned=new Date(Date.now()+3600000).toISOString();
  const night={state:'ready',planned,digest:'f'.repeat(64),urls:['https://curso.invalid/ficha'],active:0,steps:0};
  const service=boundPanel({CERT_PANEL_VERSION:'20261229032727',CERT_PANEL:{
    render:async()=>assert.fail(),
    async command(body){
      const {operation,args}=JSON.parse(body);
      if(operation==='identity')return {alias:'Persona de prueba'};
      if(operation===pendingRpc)return db.courses.slice(0,21);
      if(operation==='contacts')return [];
      if(operation!=='manage')return answer(db,operation,args)[0];
      if(args.action==='overview')return {members:[],audit:[],pending:[],flows:[],orders:[],night:{...night}};
      writes.push(args);
      night.state=args.mode==='revoke'?'revoked':args.mode==='now'?'running':'waiting';
      return {committed:true,event:crypto.randomUUID()};
    }
  }});
  const f=direct(t,certificationTarget,{...service,decisions:async()=>assert.fail()});
  const {cookie}=await enter(f.send);
  const reason='Consentimiento de prueba';
  function post(html,move){
    const view=html.match(/name="view" value="([a-f0-9]{64})"/)[1];
    const request=new Request(origin+'/admin/',{method:'POST',headers:{origin,cookie,'CF-Connecting-IP':ip},
      body:new URLSearchParams({view,move:'control:'+move,...move!=='open'&&{reason}})});
    Object.defineProperty(request,'cf',{value:{colo:'LAB'}});
    return f.send(request);
  }
  const queue=await page(await get(f.send,cookie),cookie);
  const {html}=await page(await post(queue.html,'open'),cookie);
  assert.match(html,/Ejecutar ahora/);
  assert.match(html,/Autorizar 01:00–05:00/);
  assert.ok(html.includes(night.urls[0])&&!html.includes(night.digest));
  const result=await page(await post(html,'night-'+mode),cookie);
  assert.match(result.html,/Permiso registrado/);
  assert.doesNotMatch(result.html,/Ejecutar ahora|Autorizar 01:00/);
  assert.equal((await post(html,'night-'+(mode==='now'?'night':'now'))).status,409);
  const revoked=await page(await post(result.html,'night-revoke'),cookie);
  assert.match(revoked.html,/Permiso revocado/);
  assert.doesNotMatch(revoked.html,/control:night-/);
  assert.deepEqual(writes,[mode,'revoke'].map(mode=>({action:'night',reason,digest:night.digest,mode})));
});

test('014 motivo inválido y acuse incierto reciben avisos distintos, sin reflejar datos ni reenviar',async()=>{
  const {controlPage,settingsPage}=await import('./management.mjs');
  const controls={members:[],pending:[],audit:[],flows:[],night:{state:'immediate',urls:[],digest:'b'.repeat(64)}};
  let writes=0;
  async function submit(reason){
    const form=new URLSearchParams({move:'control:night-now',reason});
    const result=await controlPage({form,previous:{controls}},async(op,args,write)=>{
      if(write){writes++;throw Error('Sin respuesta');}
      return controls;
    },{});
    const html=settingsPage(result.view,String,(move,label)=>label);
    assert.doesNotMatch(html,/incorrecto|Operación confirmada/);
    return html;
  }
  for(const reason of ['Motivo @ incorrecto','corto','línea\nincorrecto','x'.repeat(501)]){
    assert.match(await submit(reason),/Corrige el motivo/);
  }
  assert.equal(writes,0);
  assert.match(await submit('Motivo de ensayo'),/El servicio no confirmó/);
  assert.equal(writes,1);
});
