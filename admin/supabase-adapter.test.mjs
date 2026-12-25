import assert from 'node:assert/strict';
import { test } from 'node:test';
import { supabaseAdapter } from './supabase-adapter.js';

// The fixture accepts only an empty input and a simulation label. It never creates an SDK client.
const input = Object.freeze({});
const simulation = 'confirmación ficticia';
const ok = data => ({ data, error: null });
const failure = { data: null, error: { message: 'fallo simulado' } };
const user = id => ({ id });
const factor = (id = 'factor-A') => ({ id, status: 'verified', factor_type: 'totp' });

function fixture(id = 'A', role = 'admin') {
  const calls = [];
  const responses = {
    login: ok({ user: user(id), session: { user: user(id) } }),
    user: ok({ user: user(id) }),
    factors: ok({ totp: [factor('factor-' + id)] }),
    challenge: ok({ id: 'reto-' + id, type: 'totp' }),
    verify: ok({ user: user(id) }),
    level: ok({ currentLevel: 'aal2', nextLevel: 'aal2' }),
    admin_current_user_role: ok(role),
    logout: { error: null },
  };
  async function call(key, args) {
    calls.push([key, args]);
    const value = responses[key];
    return typeof value === 'function' ? value() : value;
  }
  const client = {
    auth: {
      signInWithPassword: value => call('login', value),
      getUser: () => call('user'),
      signOut: args => call('logout', args),
      mfa: {
        listFactors: () => call('factors'),
        challenge: args => call('challenge', args),
        verify: args => call('verify', args),
        getAuthenticatorAssuranceLevel: () => call('level'),
      },
    },
    rpc: name => {
      calls.push(['direct', name]);
      throw new Error('Acceso directo inesperado');
    },
  };
  const signedRole = async request => {
    const result = await call('admin_current_user_role', request);
    if (!result || result.error !== null) return null;
    return {
      operation: 'admin_current_user_role', subject: id, requestId: request.requestId,
      signature: 'verified', quota: { subject: id, status: 'consumed' },
      role: result.data, ...responses.gateway,
    };
  };
  return { client, responses, calls, signedRole, adapter: supabaseAdapter(() => client, signedRole) };
}

async function activate(adapter) {
  const pending = await adapter.open(input);
  assert.ok(pending?.totp);
  assert.equal(await adapter.confirmTotp(pending.handle, simulation), true);
  return pending.handle;
}

function blockOnce(responses, key) {
  let start, release;
  const started = new Promise(resolve => { start = resolve; });
  const wait = new Promise(resolve => { release = resolve; });
  const previous = responses[key];
  responses[key] = async () => {
    responses[key] = previous;
    start();
    await wait;
    return previous;
  };
  return { started, release };
}

for (const role of ['admin', 'user']) {
  test('TOTP, AAL2 y rol listo ' + role, async () => {
    const { adapter, calls, client } = fixture('A', role);
    const pending = await adapter.open(input);
    assert.equal(pending.id, 'A');
    assert.equal(pending.totp, true);
    assert.equal(JSON.stringify(pending.handle), '{}');
    assert.equal(await adapter.verifyIdentity(pending.handle), null);
    assert.deepEqual(calls.map(([method]) => method), ['login', 'user', 'factors']);
    assert.equal(await adapter.confirmTotp(pending.handle, simulation), true);
    assert.deepEqual(calls.slice(3).map(([method]) => method), [
      'user', 'factors', 'challenge', 'verify', 'user', 'factors', 'level',
      'admin_current_user_role', 'user',
    ]);
    const request = calls.find(([name]) => name === 'admin_current_user_role')[1];
    assert.equal(request.operation, 'admin_current_user_role');
    assert.equal(request.subject, 'A');
    assert.equal(request.auth, client.auth);
    assert.equal(typeof request.requestId, 'symbol');
    assert.ok(Object.isFrozen(request));
    assert.deepEqual(calls.find(([name]) => name === 'challenge')[1], { factorId: 'factor-A' });
    assert.deepEqual(calls.find(([name]) => name === 'verify')[1], {
      factorId: 'factor-A', challengeId: 'reto-A', code: simulation,
    });
    assert.equal(await adapter.confirmTotp(pending.handle, simulation), false);
    assert.deepEqual(await adapter.verifyIdentity(pending.handle), {
      id: 'A', name: 'Cuenta verificada', active: true, aal: 'aal2', role,
    });
    assert.ok(!calls.some(([name]) => name === 'direct'));
    assert.equal(await adapter.close(pending.handle), true);
    assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
    assert.equal(await adapter.verifyIdentity(pending.handle), null);
    assert.equal(await adapter.close(pending.handle), false);
  });
}

test('sin puerto firmado no se abre un cliente ni se consulta el rol', async () => {
  const { client, calls } = fixture();
  for (const port of [undefined, null, {}]) {
    const adapter = supabaseAdapter(() => {
      calls.push(['factory']);
      return client;
    }, port);
    assert.equal(await adapter.open(input), null);
  }
  assert.deepEqual(calls, []);
});

test('firma, cuota y vínculo de la respuesta son obligatorios al entrar y al revalidar', async () => {
  const failures = [
    { signature: 'invalid' }, { signature: null }, { signature: undefined },
    { quota: null }, { quota: { subject: 'A', status: 'exhausted' } },
    { quota: { subject: 'A', status: 'unavailable' } },
    { quota: { subject: 'B', status: 'consumed' } },
    { subject: 'B' }, { requestId: Symbol() }, { operation: 'other' },
  ];
  for (const gateway of failures) {
    for (const active of [false, true]) {
      const { adapter, responses, calls } = fixture();
      const handle = active ? await activate(adapter) : (await adapter.open(input)).handle;
      responses.gateway = gateway;
      if (active) assert.equal(await adapter.verifyIdentity(handle), null);
      else assert.equal(await adapter.confirmTotp(handle, simulation), false);
      assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
      const count = calls.length;
      assert.equal(await adapter.verifyIdentity(handle), null);
      assert.equal(await adapter.confirmTotp(handle, simulation), false);
      assert.equal(calls.length, count);
      assert.ok(!calls.some(([name]) => name === 'direct'));
    }
  }
});

test('puerto indisponible o respuesta nula cierra sin recurrir al SDK para el rol', async () => {
  for (const response of [null, failure, () => { throw new Error('indisponible'); }]) {
    const { adapter, responses, calls } = fixture();
    const handle = await activate(adapter);
    responses.admin_current_user_role = response;
    assert.equal(await adapter.verifyIdentity(handle), null);
    assert.equal(await adapter.verifyIdentity(handle), null);
    assert.equal(calls.filter(([name]) => name === 'admin_current_user_role').length, 2);
    assert.ok(!calls.some(([name]) => name === 'direct'));
    assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
  }
});

test('la respuesta firmada de una lectura anterior no autoriza otra solicitud del mismo usuario', async () => {
  const { client, signedRole, calls } = fixture();
  let prior;
  const adapter = supabaseAdapter(() => client, async request => {
    if (!prior) prior = await signedRole(request);
    return prior;
  });
  const handle = await activate(adapter);
  assert.equal(await adapter.verifyIdentity(handle), null);
  assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
  assert.ok(!calls.some(([name]) => name === 'direct'));
});

test('una sesión por cliente y por instancia Auth, sin reutilización', async () => {
  const { adapter, client, calls, signedRole } = fixture();
  const handle = await activate(adapter);
  assert.equal(await adapter.open(input), null);
  const other = supabaseAdapter(() => ({ ...client }), signedRole);
  assert.equal(await other.open(input), null);
  assert.equal(await other.verifyIdentity(handle), null);
  assert.equal(await other.close(handle), false);
  assert.equal(await adapter.verifyIdentity({ ...handle }), null);
  assert.equal((await adapter.verifyIdentity(handle)).id, 'A');
  assert.equal(calls.filter(([name]) => name === 'login').length, 1);
  assert.equal(await adapter.close(handle), true);
  assert.equal(await adapter.open(input), null);
});

test('rechaza identidad, sesión o factor ausentes, incoherentes o ambiguos', async () => {
  const cases = [
    ['login', null], ['login', failure], ['login', ok(null)],
    ['login', ok({ user: null, session: null })],
    ['login', ok({ user: user('A'), session: null })],
    ['login', ok({ user: user('A'), session: { user: user('B') } })],
    ['user', ok({ user: user('B') })], ['user', ok({ user: null })],
    ['factors', failure], ['factors', ok(null)], ['factors', ok({ totp: [] })],
    ['factors', ok({ totp: [null] })], ['factors', ok({ totp: [factor(), factor('otro')] })],
    ['factors', ok({ totp: [{ ...factor(), factor_type: 'phone' }] })],
    ['factors', ok({ totp: [{ ...factor(), status: 'unverified' }] })],
    ['factors', ok({ totp: [factor('')] })],
  ];
  for (const [key, value] of cases) {
    const { adapter, responses, calls } = fixture();
    responses[key] = value;
    assert.equal(await adapter.open(input), null, key);
    assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
    assert.ok(!calls.some(([name]) => name === 'challenge' || name.startsWith('admin_')));
  }
});

test('rechazo definitivo de reto, verificación, AAL o membresía incompletos', async () => {
  const cases = [
    ['challenge', ok(null)], ['challenge', ok({ id: 'reto', type: 'phone' })],
    ['challenge', ok({ id: '', type: 'totp' })], ['challenge', failure],
    ['verify', failure], ['verify', ok(null)], ['verify', ok({ user: user('B') })],
    ['level', ok(null)], ['level', ok({ currentLevel: 'aal1', nextLevel: 'aal2' })],
    ['level', ok({ currentLevel: null, nextLevel: 'aal2' })],
    ...[null, 'authenticated', 'anon', 'error', 'ready', 'inactive', ['admin']].map(role =>
      ['admin_current_user_role', ok(role)]),
    ['admin_current_user_role', failure],
  ];
  for (const [key, value] of cases) {
    const { adapter, responses, calls } = fixture();
    const { handle } = await adapter.open(input);
    responses[key] = value;
    assert.equal(await adapter.confirmTotp(handle, simulation), false, key);
    assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
    assert.equal(await adapter.verifyIdentity(handle), null);
    assert.equal(await adapter.confirmTotp(handle, simulation), false);
    if (key !== 'admin_current_user_role') {
      assert.ok(!calls.some(([name]) => name === 'admin_current_user_role'));
    }
  }
});

test('identidad o factor revocados antes del reto impiden iniciarlo', async () => {
  for (const [key, value] of [
    ['user', ok({ user: user('B') })], ['factors', ok({ totp: [] })],
    ['factors', ok({ totp: [factor('otro')] })],
  ]) {
    const { adapter, responses, calls } = fixture();
    const { handle } = await adapter.open(input);
    responses[key] = value;
    assert.equal(await adapter.confirmTotp(handle, simulation), false);
    assert.ok(!calls.some(([name]) => name === 'challenge'));
    assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
    assert.equal(await adapter.verifyIdentity(handle), null);
  }
});

test('el booleano del laboratorio y una confirmación vacía se rechazan antes del reto', async () => {
  for (const value of [true, false, '', ' ', null]) {
    const { adapter, calls } = fixture();
    const { handle } = await adapter.open(input);
    assert.equal(await adapter.confirmTotp(handle, value), false);
    assert.ok(!calls.some(([name]) => name === 'challenge'));
    assert.equal(await adapter.verifyIdentity(handle), null);
  }
});

test('revocar el factor, AAL2 o membresía invalida el acceso sin reactivación', async () => {
  for (const [key, value] of [
    ['factors', ok({ totp: [] })], ['factors', ok({ totp: [factor('otro')] })],
    ['level', ok({ currentLevel: 'aal1' })],
    ['admin_current_user_role', ok('authenticated')], ['user', ok({ user: user('B') })],
    ['user', () => { throw new Error('fallo simulado'); }],
  ]) {
    const { adapter, responses, calls } = fixture();
    const handle = await activate(adapter);
    const previous = responses[key];
    responses[key] = value;
    assert.equal(await adapter.verifyIdentity(handle), null);
    assert.deepEqual(calls.at(-1), ['logout', { scope: 'local' }]);
    responses[key] = previous;
    const count = calls.length;
    assert.equal(await adapter.verifyIdentity(handle), null);
    assert.equal(calls.length, count);
  }
});

test('cambio de identidad durante la lectura del rol', async () => {
  const { adapter, responses } = fixture();
  const handle = await activate(adapter);
  responses.admin_current_user_role = () => {
    responses.user = ok({ user: user('B') });
    return ok('admin');
  };
  assert.equal(await adapter.verifyIdentity(handle), null);
  assert.equal(await adapter.close(handle), false);
});

test('salida local inmediata aunque falle o se demore la salida del SDK', async () => {
  for (const failureMode of [failure, null, () => { throw new Error('fallo simulado'); }]) {
    const { adapter, responses, calls } = fixture();
    const handle = await activate(adapter);
    responses.logout = failureMode;
    const closed = adapter.close(handle);
    assert.equal(await adapter.verifyIdentity(handle), null);
    assert.equal(await closed, false);
    assert.equal(await adapter.close(handle), false);
    assert.equal(calls.filter(([name]) => name === 'logout').length, 1);
  }
  const { adapter, responses } = fixture();
  const handle = await activate(adapter);
  const gate = blockOnce(responses, 'logout');
  const closed = adapter.close(handle);
  await gate.started;
  assert.equal(await adapter.verifyIdentity(handle), null);
  gate.release();
  assert.equal(await closed, true);
});

test('una lectura anterior no recupera un rol sustituido en la misma sesión', async () => {
  const { adapter, responses } = fixture();
  const handle = await activate(adapter);
  const gate = blockOnce(responses, 'admin_current_user_role');
  const prior = adapter.verifyIdentity(handle);
  await gate.started;
  responses.admin_current_user_role = ok('user');
  assert.equal((await adapter.verifyIdentity(handle)).role, 'user');
  gate.release();
  assert.equal(await prior, null);
  assert.equal((await adapter.verifyIdentity(handle)).role, 'user');
});

test('revocación durante una lectura pendiente descarta también el resultado anterior', async () => {
  const { adapter, responses } = fixture();
  const handle = await activate(adapter);
  const gate = blockOnce(responses, 'admin_current_user_role');
  const prior = adapter.verifyIdentity(handle);
  await gate.started;
  responses.admin_current_user_role = ok('authenticated');
  assert.equal(await adapter.verifyIdentity(handle), null);
  gate.release();
  assert.equal(await prior, null);
  assert.equal(await adapter.verifyIdentity(handle), null);
});

for (const key of ['challenge', 'verify', 'admin_current_user_role']) {
  test('respuesta tardía de A en ' + key + ' después de cerrar A y activar B', async () => {
    const a = fixture();
    const b = fixture('B', 'user');
    const queue = [a.client, b.client];
    const adapter = supabaseAdapter(() => queue.shift(), request =>
      (request.auth === a.client.auth ? a : b).signedRole(request));
    const reading = key === 'admin_current_user_role';
    const old = reading ? await activate(adapter) : (await adapter.open(input)).handle;
    const gate = blockOnce(a.responses, key);
    const late = reading ? adapter.verifyIdentity(old) : adapter.confirmTotp(old, simulation);
    await gate.started;
    assert.equal(await adapter.close(old), true);
    const fresh = await activate(adapter);
    const callsAfterClose = a.calls.length;
    gate.release();
    assert.equal(await late, reading ? null : false);
    assert.equal(await adapter.verifyIdentity(old), null);
    assert.equal(a.calls.length, callsAfterClose);
    assert.equal(b.calls.filter(([name]) => name === 'logout').length, 0);
    const current = await adapter.verifyIdentity(fresh);
    assert.equal(current.id, 'B');
    assert.equal(current.role, 'user');
    assert.ok([...a.calls, ...b.calls].every(([name]) => name !== 'direct'));
  });
}
