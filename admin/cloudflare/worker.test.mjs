import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import worker from './worker.mjs';
import './admin-session.test.mjs';

const origin = 'https://admin.invalid';

function checkUpdateDescriptor(metadata) {
  assert.deepEqual(metadata, {
    main_module: 'certification-free.mjs',
    compatibility_date: '2026-10-19',
    compatibility_flags: ['fetch_redirect_error'],
    bindings: [
      { type: 'durable_object_namespace', name: 'ADMIN_SESSIONS', class_name: 'AdminSession' },
    ],
  });
}

test('la actualización cerrada reproduce la configuración de workerd y conserva el vínculo inicial', async () => {
  const update = JSON.parse(await readFile(new URL('./certification-free.metadata.json', import.meta.url), 'utf8'));
  const initial = JSON.parse(await readFile(new URL('./certification.metadata.json', import.meta.url), 'utf8'));
  checkUpdateDescriptor(update);
  assert.deepEqual(update.bindings, initial.bindings);
});

test('el contrato rechaza cambios del módulo, fecha, flags, vínculos, migraciones y secretos', async () => {
  const update = JSON.parse(await readFile(new URL('./certification-free.metadata.json', import.meta.url), 'utf8'));
  const [session] = update.bindings;
  for (const change of [
    { main_module: 'certification.mjs' },
    { compatibility_date: '2026-10-20' },
    { compatibility_flags: [] },
    { compatibility_flags: ['fetch_redirect_error', 'nodejs_compat'] },
    { bindings: [] },
    { bindings: [{ ...session, name: 'OTRO' }] },
    { bindings: [{ ...session, class_name: 'OtraClase' }] },
    { bindings: [{ ...session, type: 'kv_namespace' }] },
    { bindings: [session, { type: 'secret_text', name: 'OTRO' }] },
    { migrations: {} },
    { secrets: {} },
  ]) {
    assert.throws(() => checkUpdateDescriptor({ ...update, ...change }), { code: 'ERR_ASSERTION' });
  }
});

test('certificación conserva la sesión y enlaza exclusivamente el contador privado de certificación', async () => {
  const previous = JSON.parse(await readFile(new URL('./certification-free.metadata.json', import.meta.url), 'utf8'));
  const update = JSON.parse(await readFile(new URL('./certification-free-quota.metadata.json', import.meta.url), 'utf8'));
  checkUpdateDescriptor(previous);
  assert.deepEqual(update, { ...previous, bindings: [...previous.bindings,
    { type: 'service', name: 'ADMIN_QUOTA', service: 'studiamatch-admin-quota-certificacion' }] });
});

test('Producción crea su propio namespace SQLite y enlaza solo su contador privado', async () => {
  const metadata = JSON.parse(await readFile(new URL('./production-pro.metadata.json', import.meta.url), 'utf8'));
  assert.deepEqual(metadata, {
    main_module: 'production-pro.mjs',
    compatibility_date: '2026-10-19',
    compatibility_flags: ['fetch_redirect_error'],
    bindings: [
      { type: 'durable_object_namespace', name: 'ADMIN_PRO_SESSIONS', class_name: 'AdminSession' },
      { type: 'service', name: 'ADMIN_PRO_QUOTA', service: 'studiamatch-admin-quota-produccion' },
    ],
    migrations: { new_tag: 'admin-pro-sessions-v1', new_sqlite_classes: ['AdminSession'] },
  });
});

function checkClosed(response) {
  assert.equal(response.status, 503);
  assert.equal(response.ok, false);
  const { headers } = response;
  assert.equal(headers.get('content-type'), 'text/html; charset=utf-8');
  assert.equal(headers.get('cache-control'), 'no-store, max-age=0');
  assert.equal(headers.get('x-robots-tag'), 'noindex, nofollow, noarchive');
  assert.equal(headers.get('x-content-type-options'), 'nosniff');
  assert.equal(headers.get('x-frame-options'), 'DENY');
  assert.equal(headers.get('referrer-policy'), 'no-referrer');
  for (const name of ['set-cookie', 'location', 'www-authenticate', 'access-control-allow-origin']) {
    assert.equal(headers.has(name), false);
  }
}

test('la página estática informa del cierre de Administración', async () => {
  const response = await worker.fetch(new Request(origin));
  checkClosed(response);
  const page = await response.text();
  assert.match(page, /<html lang="es">/);
  assert.match(page, /<meta name="robots" content="noindex, nofollow, noarchive">/);
  assert.match(page, /<strong>StudiaMatch<\/strong>/);
  assert.match(page, /<span>Administración<\/span>/);
  assert.match(page, /<h1>Acceso cerrado<\/h1>/);
  assert.match(page, /panel de administración/);
  assert.doesNotMatch(page, /<(script|form|input|textarea|button|iframe|a|img|link|object)\b/i);
  assert.doesNotMatch(page, /\b(?:src|href|action|on\w+)\s*=|url\s*\(|@import/i);
});

test('la CSP solo permite la hoja de estilo incluida y bloquea formularios y marcos', async () => {
  const response = await worker.fetch(new Request(origin));
  const style = (await response.text()).match(/<style>([\s\S]*?)<\/style>/);
  assert.ok(style);
  const hash = createHash('sha256').update(style[1]).digest('base64');
  assert.equal(response.headers.get('content-security-policy'),
    "default-src 'none'; style-src 'sha256-" + hash +
    "'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'");
});

test('todas las rutas y métodos devuelven 503, sin reflejar ni consumir la solicitud', async () => {
  const page = await worker.fetch(new Request(origin)).text();
  const routes = ['/', '/admin', '/access/login', '/access/session', '/api', '/robots.txt',
    '/.well-known/example', '/desconocida?dato=marcador'];
  for (const path of routes) {
    for (const method of ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'CUSTOM']) {
      const body = ['POST', 'PUT', 'PATCH'].includes(method) ? 'marcador' : undefined;
      const request = new Request(origin + path, { method, body, headers: { 'X-Prueba': 'marcador' } });
      const response = await worker.fetch(request);
      checkClosed(response);
      assert.equal(await response.text(), method === 'HEAD' ? '' : page);
      assert.equal(request.bodyUsed, false);
    }
  }
});

test('ni el entorno ni el contexto ni la red intervienen en la respuesta', async t => {
  const denied = () => assert.fail('Acceso inesperado');
  const inaccessible = new Proxy({}, { get: denied, has: denied, ownKeys: denied });
  const network = t.mock.method(globalThis, 'fetch', denied);
  for (const method of ['GET', 'OPTIONS', 'TRACE', 'CONNECT', 'OTRO']) {
    const request = new Proxy({ method }, {
      get: (target, key) => key === 'method' ? target.method : denied(),
    });
    const response = await worker.fetch(request, inaccessible, inaccessible);
    checkClosed(response);
  }
  assert.equal(network.mock.callCount(), 0);
});
