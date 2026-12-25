import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createAdmin, cookieName, origin } from './server.mjs';
import { controller } from './client.mjs';
import { createFixture } from './fixture.mjs';

function request(action, data, csrf, cookie = '', from = origin) {
  const headers = { cookie };
  if (data) {
    headers.origin = from;
    headers['content-type'] = 'application/json';
  }
  if (csrf) headers['x-csrf'] = csrf;
  if (action === 'start') headers['x-admin-start'] = '1';
  return new Request(origin + '/access/' + action, {
    headers, method: data ? 'POST' : 'GET', body: data && JSON.stringify(data),
  });
}

function lab(provider = createFixture(), now) {
  const handle = createAdmin(provider, now);
  const jar = { cookie: '', writes: 0 };
  async function send(input) {
    const response = await handle(input);
    assert.match(response.headers.get('cache-control'), /no-store/);
    const setCookie = response.headers.get('set-cookie');
    if (setCookie) {
      assert.match(setCookie, /^__Host-sm-admin=.*; Path=\/; Secure; HttpOnly; SameSite=Strict; Max-Age=/);
      jar.cookie = setCookie.split(';')[0];
      jar.writes++;
    }
    const data = await response.json();
    assert.equal('handle' in data, false);
    return data;
  }
  const call = (action, body, csrf) => send(request(action, body, csrf, jar.cookie));
  const login = async account => {
    const guest = await call('start', {});
    return call('login', { account }, guest.csrf);
  };
  const enter = async account => {
    const challenge = await login(account);
    assert.equal(challenge.phase, 'totp');
    assert.equal(challenge.id, undefined);
    return call('totp', { confirm: true }, challenge.csrf);
  };
  return { handle, jar, call, login, enter, send };
}

test('solo el segundo factor y la identidad verificada habilitan el rol', async () => {
  const { call, login, jar } = lab();
  assert.equal((await call('session')).phase, 'guest');
  const challenge = await login('a');
  assert.equal(challenge.phase, 'totp');
  assert.equal((await call('session')).role, undefined);
  const failed = await call('totp', { confirm: false }, challenge.csrf);
  assert.equal(failed.phase, 'denied');
  const result = await call('totp', { confirm: true }, challenge.csrf);
  assert.equal(result.role, 'user');
  const writes = jar.writes;
  assert.deepEqual(await call('session'), result);
  assert.equal(jar.writes, writes);
  assert.equal((await call('logout', {}, result.csrf)).phase, 'guest');
  assert.equal(jar.cookie, cookieName + '=');
  assert.equal((await call('session')).phase, 'guest');
});

for (const account of ['outside', 'inactive', 'missing', 'unknown']) {
  test('bloquea ' + account + ' sin publicar identidad', async () => {
    const { login, call } = lab();
    const result = await login(account);
    const denied = result.phase === 'totp' ? await call('totp', { confirm: true }, result.csrf) : result;
    assert.deepEqual(denied, { phase: 'denied' });
    assert.equal((await call('session')).phase, 'guest');
  });
}

for (const block of [{ aal: 'aal1' }, { active: false }, { id: 'a' }, { role: null }]) {
  test('identidad de servidor inválida ' + JSON.stringify(block), async () => {
    const provider = createFixture();
    const check = provider.verifyIdentity;
    provider.verifyIdentity = async handle => ({ ...await check(handle), ...block });
    const { enter, call } = lab(provider);
    assert.deepEqual(await enter('b'), { phase: 'denied' });
    assert.equal((await call('session')).phase, 'guest');
  });
}

test('rechaza mutaciones sin CSRF, origen ajeno y campos extra', async () => {
  const { enter, call, send, jar } = lab();
  const b = await enter('b');
  const writes = jar.writes;
  assert.equal((await call('logout', {})).phase, 'denied');
  assert.equal((await call('logout', {}, 'old')).phase, 'denied');
  assert.equal((await send(request('logout', {}, b.csrf, jar.cookie, 'https://other.invalid'))).phase, 'denied');
  assert.equal((await call('login', { account: 'a', extra: 'unexpected' }, b.csrf)).phase, 'denied');
  assert.equal((await call('logout', { marker: true }, b.csrf)).phase, 'denied');
  assert.equal((await call('session')).id, 'b');
  assert.equal(jar.writes, writes);
});

test('cambio de cuenta sin remontaje, dos pestañas y respuesta tardía', async () => {
  const { call, jar, send } = lab();
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const events = [];
  const views = [[], []];
  let hold = false;
  const tabs = views.map((view, index) => controller({
    request: async (...args) => {
      const result = await call(...args);
      if (hold && index === 0 && args[0] === 'session') await gate;
      return result;
    },
    render: state => view.push(state),
    broadcast: event => events.push(tabs[1-index].receive(event)),
  }));
  await tabs[0].login('a');
  await tabs[0].confirm(true);
  await Promise.all(events.splice(0));
  assert.ok(views.every(view => view.at(-1).id === 'a'));
  const old = await call('session');
  const staleLogout = request('logout', {}, old.csrf, jar.cookie);
  hold = true;
  const late = tabs[0].refresh();
  await tabs[1].login('b');
  await tabs[1].confirm(true);
  const writes = jar.writes;
  const cutoff = views[0].length;
  hold = false;
  release();
  await late;
  await Promise.all(events);
  await tabs[0].refresh();
  assert.ok(views.every(view => view.at(-1).id === 'b' && view.at(-1).role === 'admin'));
  assert.ok(views[0].slice(cutoff).every(view => view.id !== 'a'));
  assert.equal((await send(staleLogout)).phase, 'denied');
  assert.equal((await call('session')).id, 'b');
  assert.equal(jar.writes, writes);
  await tabs[0].logout();
  await Promise.all(events);
  assert.ok(views.every(view => view.at(-1).phase === 'guest' && view.at(-1).id === undefined));
});

test('la verificación tardía en el servidor no renueva ni entrega A', async () => {
  const provider = createFixture();
  const identity = provider.verifyIdentity;
  let release;
  const barrier = new Promise(resolve => { release = resolve; });
  let hold = false;
  provider.verifyIdentity = async session => {
    const verified = await identity(session);
    if (hold && session.id === 'a') await barrier;
    return verified;
  };
  const { enter, call, jar } = lab(provider);
  const old = await enter('a');
  hold = true;
  const late = call('session');
  const pending = await call('login', { account: 'b' }, old.csrf);
  const active = await call('totp', { confirm: true }, pending.csrf);
  assert.equal(active.role, 'admin');
  const writes = jar.writes;
  release();
  assert.deepEqual(await late, { phase: 'stale' });
  assert.deepEqual(await call('session'), active);
  assert.equal(jar.writes, writes);
});

test('expiración del reto y de la sesión sin prolongar el plazo mediante lecturas', async () => {
  let time = 0;
  const { login, enter, call } = lab(createFixture(), () => time);
  const pending = await login('a');
  time += 300000;
  assert.equal((await call('totp', { confirm: true }, pending.csrf)).phase, 'denied');
  await enter('b');
  time += 1799999;
  assert.equal((await call('session')).id, 'b');
  time++;
  assert.equal((await call('session')).phase, 'guest');
});

test('revocación de membresía en una sesión activa', async () => {
  const provider = createFixture();
  const identity = provider.verifyIdentity;
  let revoked = false;
  provider.verifyIdentity = async session => ({ ...await identity(session), active: !revoked });
  const { call, enter, jar } = lab(provider);
  const previous = await enter('b');
  const writes = jar.writes;
  revoked = true;
  assert.deepEqual(await call('session'), { phase: 'denied' });
  assert.equal((await call('session')).phase, 'guest');
  assert.equal((await call('logout', {}, previous.csrf)).phase, 'denied');
  assert.equal(jar.writes, writes);
  revoked = false;
  assert.equal((await enter('a')).id, 'a');
});

test('una respuesta pendiente no repone datos tras cerrar la sesión', async () => {
  const { call, enter, jar } = lab();
  const active = await enter('a');
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const views = [];
  const client = controller({
    request: async (...args) => {
      const state = await call(...args);
      if (args[0] === 'session') await gate;
      return state;
    },
    render: state => views.push(state),
    broadcast: () => {},
  });
  const late = client.refresh();
  await call('logout', {}, active.csrf);
  client.receive('changing');
  const writes = jar.writes;
  release();
  await late;
  await client.receive('changed');
  assert.equal(views.at(-1).phase, 'guest');
  assert.ok(views.every(state => !state.id));
  assert.equal(jar.writes, writes);
});
