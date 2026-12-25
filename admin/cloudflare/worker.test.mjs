import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { test } from 'node:test';
import worker from './worker.mjs';
import './admin-session.test.mjs';

const origin = 'https://admin.invalid';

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

test('la página estática informa en español que el acceso de certificación está cerrado', async () => {
  const response = await worker.fetch(new Request(origin));
  checkClosed(response);
  const page = await response.text();
  assert.match(page, /<html lang="es">/);
  assert.match(page, /<meta name="robots" content="noindex, nofollow, noarchive">/);
  assert.match(page, /<strong>StudiaMatch<\/strong>/);
  assert.match(page, /Entorno de certificación/);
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
