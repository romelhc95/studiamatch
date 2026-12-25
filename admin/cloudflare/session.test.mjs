import assert from 'node:assert/strict';
import { test } from 'node:test';
import { supabaseAdapter } from '../supabase-adapter.js';
import { privateSessions } from './session.mjs';

function memory() {
  const rows = new Map();
  return {
    rows,
    transaction(work) {
      const copy = new Map(rows);
      const result = work({
        get: key => copy.get(key),
        insert(key, row) {
          assert.ok(!copy.has(key));
          copy.set(key, row);
        },
        advance(key) {
          const row = copy.get(key);
          copy.set(key, { ...row, revision: row.revision + 1 });
        },
        remove: key => copy.delete(key),
        expire(time) {
          for (const [key, row] of copy) if (row.expires <= time) copy.delete(key);
        },
      });
      assert.ok(!(result instanceof Promise));
      rows.clear();
      for (const row of copy) rows.set(...row);
      return result;
    },
  };
}

const identity = (id = 'A', role = 'admin') => ({ id, role, active: true, aal: 'aal2' });
const ok = data => ({ data, error: null });
const cookie = response => response.headers.get('set-cookie').split(';')[0];

function check(response, status, setCookie = false) {
  assert.equal(response.status, status);
  assert.equal(response.headers.get('cache-control'), 'no-store, private');
  assert.equal(response.headers.has('set-cookie'), setCookie);
  if (status !== 200) assert.equal(response.body, null);
}

function hold() {
  let release, entered;
  const started = new Promise(resolve => { entered = resolve; });
  const wait = new Promise(resolve => { release = resolve; });
  return { started, release, pause: () => { entered(); return wait; } };
}

test('cookie opaca y estado mínimo entre instancias y tras reinicio', async () => {
  const { rows, transaction } = memory();
  const first = privateSessions({ transaction, verifyIdentity: () => identity('A') });
  const issued = await first.issue();
  check(issued, 204, true);
  const token = cookie(issued);
  assert.match(issued.headers.get('set-cookie'),
    /^__Host-sm-admin=[0-9a-f]{64}; Path=\/; HttpOnly; Secure; SameSite=Strict; Max-Age=1800$/);
  assert.equal(rows.size, 1);
  const [[key, row]] = rows;
  assert.match(key, /^[a-f0-9]{64}$/);
  assert.notEqual(key, token.split('=')[1]);
  assert.deepEqual(Object.keys(row).sort(), ['binding', 'expires', 'revision']);
  assert.match(row.binding, /^[a-f0-9]{64}$/);
  assert.notEqual(row.binding, key);
  assert.equal(row.revision, 0);
  const restarted = privateSessions({ transaction, verifyIdentity: () => identity('A', 'user') });
  const next = await restarted.read('otra=1; ' + token);
  check(next, 200);
  assert.deepEqual(await next.json(), { role: 'user' });
  assert.equal(rows.get(key).expires, row.expires);
  const other = await first.issue();
  assert.notEqual(cookie(other), token);
  assert.equal(rows.size, 2);
});

test('cookie inválida, repetida o ajena no consulta identidad ni elimina sesiones', async () => {
  const { rows, transaction } = memory();
  let count = 0;
  const service = privateSessions({ transaction, verifyIdentity: () => { count++; return identity(); } });
  const token = cookie(await service.issue());
  for (const bad of [null, '', 'x=1', token + '; ' + token, token + '0', '__Host-sm-admin=' + '0'.repeat(64)]) {
    check(await service.read(bad), 401);
    check((await service.revoke(bad)).response, 401);
  }
  assert.equal(count, 1);
  assert.equal(rows.size, 1);
  check(await service.read(token), 200);
});

test('caducidad fija durante una lectura y rechazo después del vencimiento', async () => {
  const { rows, transaction } = memory();
  let time = 1000;
  const options = { transaction, now: () => time, verifyIdentity: () => identity() };
  const first = privateSessions(options);
  const token = cookie(await first.issue());
  time += 1799999;
  check(await first.read(token), 200);
  const gate = hold();
  const other = privateSessions({ ...options, verifyIdentity: async () => {
    await gate.pause();
    return identity();
  } });
  const read = other.read(token);
  await gate.started;
  time++;
  gate.release();
  check(await read, 409);
  check(await first.read(token), 401);
  assert.equal(rows.size, 0);
});

test('sin identidad verificable tras reinicio se revoca y no se recupera el acceso', async () => {
  for (const verifyIdentity of [
    undefined, () => null, () => identity('B'), () => ({ ...identity(), aal: 'aal1' }),
    () => ({ ...identity(), active: false }), () => identity('A', 'inactive'),
    () => { throw new Error('indisponible'); },
  ]) {
    const { transaction, rows } = memory();
    const valid = privateSessions({ transaction, verifyIdentity: () => identity() });
    const token = cookie(await valid.issue());
    const invalid = privateSessions({ transaction, verifyIdentity });
    check(await invalid.read(token), 401);
    assert.equal(rows.size, 0);
    check(await valid.read(token), 401);
  }
});

test('revocación anterior a la salida remota, incluida salida fallida o tardía', async () => {
  const { transaction, rows } = memory();
  const gate = hold();
  const a = privateSessions({ transaction, verifyIdentity: () => identity() });
  const token = cookie(await a.issue());
  let seen;
  const exit = privateSessions({ transaction, signOut: async key => {
    seen = rows.has(key);
    await gate.pause();
    throw new Error('fallo simulado');
  } });
  const result = await exit.revoke(token);
  check(result.response, 204, true);
  assert.equal(result.response.headers.get('set-cookie'),
    '__Host-sm-admin=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0');
  await gate.started;
  assert.equal(seen, false);
  check(await a.read(token), 401);
  const b = privateSessions({ transaction, verifyIdentity: () => identity('B', 'user') });
  const fresh = cookie(await b.issue());
  gate.release();
  assert.equal(await result.settled, false);
  check((await exit.revoke(token)).response, 401);
  check(await a.read(token), 401);
  assert.deepEqual(await (await b.read(fresh)).json(), { role: 'user' });
  assert.equal(rows.size, 1);
});

test('lectura demorada de A tras revocación y nueva sesión B', async () => {
  const { transaction, rows } = memory();
  const a = privateSessions({ transaction, verifyIdentity: () => identity() });
  const token = cookie(await a.issue());
  const gate = hold();
  const other = privateSessions({ transaction, verifyIdentity: async () => {
    await gate.pause();
    return identity();
  }, signOut: () => true });
  const pending = other.read(token);
  await gate.started;
  const closed = await other.revoke(token);
  check(closed.response, 204, true);
  assert.equal(await closed.settled, true);
  const b = privateSessions({ transaction, verifyIdentity: () => identity('B', 'user') });
  const fresh = cookie(await b.issue());
  gate.release();
  check(await pending, 409);
  assert.equal(rows.size, 1);
  assert.deepEqual(await (await b.read(fresh)).json(), { role: 'user' });
});

test('una lectura más reciente invalida la anterior incluso con el mismo usuario', async () => {
  const { transaction } = memory();
  const current = privateSessions({ transaction, verifyIdentity: () => identity('A', 'user') });
  const token = cookie(await current.issue());
  const gate = hold();
  const prior = privateSessions({ transaction, verifyIdentity: async () => {
    await gate.pause();
    return identity('A', 'admin');
  } });
  const pending = prior.read(token);
  await gate.started;
  assert.deepEqual(await (await current.read(token)).json(), { role: 'user' });
  gate.release();
  check(await pending, 409);
});

test('fallo de almacenamiento sin emisión de cookies, identidad o salida remota', async () => {
  const { transaction } = memory();
  const valid = privateSessions({ transaction, verifyIdentity: () => identity() });
  const token = cookie(await valid.issue());
  let called = false;
  const error = privateSessions({
    transaction: () => { throw new Error('indisponible'); },
    verifyIdentity: () => identity(),
    signOut: () => { called = true; },
  });
  check(await error.issue(), 503);
  check(await error.read(token), 503);
  check((await error.revoke(token)).response, 503);
  assert.equal(called, false);
  let count = 0;
  const interrupted = privateSessions({
    transaction: work => {
      if (++count === 2) throw new Error('fallo al confirmar');
      return transaction(work);
    },
    verifyIdentity: () => identity(),
  });
  check(await interrupted.read(token), 503);
});

async function provider() {
  const state = { level: 'aal2', signature: 'verified', quota: 'consumed', factor: true };
  const user = { id: 'A' };
  const client = { auth: {
    signInWithPassword: () => ok({ user, session: { user } }),
    getUser: () => ok({ user }),
    signOut: () => ({ error: null }),
    mfa: {
      listFactors: () => ok({ totp: state.factor ? [{ id: 'F', factor_type: 'totp', status: 'verified' }] : [] }),
      challenge: () => ok({ id: 'R', type: 'totp' }),
      verify: () => ok({ user }),
      getAuthenticatorAssuranceLevel: () => ok({ currentLevel: state.level }),
    },
  } };
  const adapter = supabaseAdapter(() => client, request => {
    assert.equal(request.auth, client.auth);
    return okRole(request);
  });
  function okRole(request) {
    return {
      operation: 'admin_current_user_role', subject: user.id, requestId: request.requestId,
      signature: state.signature, quota: { subject: user.id, status: state.quota }, role: 'admin',
    };
  }
  const { handle } = await adapter.open({});
  assert.equal(await adapter.confirmTotp(handle, 'confirmación ficticia'), true);
  return { state, verifyIdentity: () => adapter.verifyIdentity(handle) };
}

test('el adaptador exige MFA, firma y cuota antes de emitir y en cada lectura', async () => {
  for (const [field, value] of [
    ['signature', 'invalid'], ['quota', 'exhausted'], ['quota', 'unavailable'],
    ['level', 'aal1'], ['factor', false],
  ]) {
    for (const active of [false, true]) {
      const { transaction, rows } = memory();
      const { state, verifyIdentity } = await provider();
      const service = privateSessions({ transaction, verifyIdentity });
      const token = active ? cookie(await service.issue()) : null;
      state[field] = value;
      check(active ? await service.read(token) : await service.issue(), 401);
      assert.equal(rows.size, 0);
    }
  }
});
