import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { networkInterfaces } from 'node:os';
import { setTimeout as wait } from 'node:timers/promises';
import { createAdmin, origin, cookieName } from './server.mjs';
import { createFixture } from './fixture.mjs';

const require = createRequire(new URL('../tests/catalogo/package.json', import.meta.url));
const { chromium } = require('playwright-core');
const { verifySandbox } = require('./navegar.cjs');
const read = path => readFileSync(path, 'utf8');
const ci = process.env.CI === 'true';
const visible = process.argv.includes('--show');
const executablePath = ci ? '/opt/google/chrome/chrome' : process.env.CHROMIUM || '/usr/bin/chromium';
const profile = process.env.TMPDIR;
assert.equal(require('playwright-core/package.json').version, '1.63.0');
assert.equal(process.version, 'v20.20.2');
assert.ok(process.getuid() > 0);
assert.ok(Object.keys(networkInterfaces()).every(name => name === 'lo'));
assert.deepEqual(read('/proc/net/dev').trim().split('\n').slice(2)
  .map(line => line.split(':')[0].trim()), ['lo']);
assert.equal(read('/proc/net/route').trim().split('\n').length, 1);
assert.ok(profile && process.env.HOME === profile);
assert.deepEqual(readdirSync(profile), []);
if (ci) {
  assert.equal(visible, false);
  assert.equal(process.getuid(), Number(process.env.RUNNER_UID));
  assert.equal(process.getgid(), Number(process.env.RUNNER_GID));
  assert.equal(process.geteuid(), process.getuid());
  assert.equal(process.getegid(), process.getgid());
  assert.deepEqual(Object.keys(process.env).filter(key => !['PWD', 'SHLVL', '_'].includes(key)).sort(),
    ['CI', 'HOME', 'PATH', 'RUNNER_GID', 'RUNNER_UID', 'TMPDIR']);
  assert.deepEqual(Object.keys(networkInterfaces()), []);
  const status = read('/proc/self/status');
  assert.match(status, /^NoNewPrivs:\s+1$/m);
  for (const key of ['CapEff', 'CapPrm', 'CapInh', 'CapBnd', 'CapAmb']) {
    assert.match(status, new RegExp('^' + key + ':\\s+0+$', 'm'));
  }
}

const handle = createAdmin(createFixture());
const assets = new Map([
  ['/', ['index.html', 'text/html; charset=utf-8']],
  ['/regreso', ['index.html', 'text/html; charset=utf-8']],
  ['/ui.mjs', ['ui.mjs', 'text/javascript']],
  ['/client.mjs', ['client.mjs', 'text/javascript']],
  ['/admin.css', ['admin.css', 'text/css']],
]);
const blocked = [];
const errors = [];
let pending;

async function intercept(route) {
  const req = route.request();
  const url = new URL(req.url());
  if (url.origin !== origin || url.search) {
    blocked.push('outside-scope');
    return route.abort();
  }
  if (req.method() === 'GET' && url.pathname === '/favicon.ico') {
    return route.fulfill({ status: 204, headers: { 'Cache-Control': 'no-store' } });
  }
  if (req.method() === 'GET' && assets.has(url.pathname)) {
    const [filename, contentType] = assets.get(url.pathname);
    return route.fulfill({
      body: readFileSync(new URL(filename, import.meta.url)), contentType,
      headers: { 'Cache-Control': 'no-store', 'Content-Security-Policy':
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'" },
    });
  }
  const session = req.method() === 'GET' && url.pathname === '/access/session';
  const mutation = req.method() === 'POST' && /^\/access\/(start|login|totp|logout)$/.test(url.pathname);
  if (!session && !mutation) {
    blocked.push(url.pathname);
    return route.abort();
  }
  const held = session && pending?.page === req.frame().page() ? pending : null;
  if (held) pending = null;
  const input = new Request(req.url(), {
    method: req.method(), headers: await req.allHeaders(), body: req.postData() ?? undefined,
  });
  const response = await handle(input);
  if (held) {
    assert.equal(response.status, 200);
    assert.equal(response.headers.has('set-cookie'), false);
    assert.equal((await response.clone().json()).id, held.account);
    held.ready();
    await held.gate;
  }
  return route.fulfill({
    status: response.status, headers: Object.fromEntries(response.headers), body: await response.text(),
  });
}

async function login(page, account) {
  await page.locator('[data-account=' + account + ']').click();
  await page.locator('#confirm').click();
  await checkView(page, account);
}

async function checkView(page, account) {
  const name = account ? 'Cuenta ' + account.toUpperCase() : '';
  const role = account ? (account === 'b' ? 'Admin' : 'Editor') : '';
  const message = account ? 'Sesión verificada en el servidor · AAL2' : 'Sesión cerrada.';
  await page.getByText(message, { exact: true }).waitFor();
  assert.equal(await page.locator('#name').textContent(), name);
  assert.equal(await page.locator('#role').textContent(), role);
  assert.equal(await page.locator('#account').isVisible(), Boolean(account));
  assert.equal(await page.evaluate(() => document.cookie), '');
  assert.deepEqual(await page.evaluate(() => [localStorage.length, sessionStorage.length]), [0, 0]);
}

async function checkCookie(context, account) {
  const cookies = await context.cookies();
  if (!account) return assert.deepEqual(cookies, []);
  assert.equal(cookies.length, 1);
  const [cookie] = cookies;
  assert.equal(cookie.name, cookieName);
  assert.ok(cookie.httpOnly && cookie.secure && cookie.sameSite === 'Strict' && cookie.path === '/');
  return cookie.value;
}

async function navigate(page, direction) {
  await page[direction]({ waitUntil: 'domcontentloaded' });
  assert.equal(page.url(), origin + (direction === 'goBack' ? '/' : '/regreso'));
  assert.equal(await page.evaluate(() => performance.getEntriesByType('navigation')[0].type), 'back_forward');
}

async function transition(first, second, previous, next, direction) {
  const context = first.context();
  const oldCookie = await checkCookie(context, previous);
  let ready, release;
  const held = new Promise(resolve => { ready = resolve; });
  const gate = new Promise(resolve => { release = resolve; });
  pending = { page: first, account: previous, ready, gate };
  const timer = new AbortController();
  try {
    await navigate(first, direction);
    await Promise.race([
      held,
      wait(10000, null, { signal: timer.signal }).then(() => { throw new Error('Faltó la lectura anterior'); }),
    ]);
    if (next) await login(second, next);
    else await second.locator('#logout').click();
    await Promise.all([checkView(first, next), checkView(second, next)]);
    const currentCookie = await checkCookie(context, next);
    assert.ok(oldCookie !== currentCookie);
    const late = first.waitForResponse(async response => {
      if (response.url() !== origin + '/access/session' || response.status() !== 200) return false;
      return (await response.json()).id === previous;
    });
    release();
    const delivered = await late;
    assert.equal(await delivered.finished(), null);
    await first.evaluate(() => new Promise(resolve => setTimeout(resolve, 0)));
    await Promise.all([checkView(first, next), checkView(second, next)]);
    assert.equal(await checkCookie(context, next), currentCookie);
    const names = await first.evaluate(() => window.seenNames);
    assert.ok(names.every(name => next && name === 'Cuenta ' + next.toUpperCase()));
    console.log('CA01', previous, '→', next || 'salida', direction, 'respuesta anterior recibida');
  } finally {
    timer.abort();
    release();
    pending = null;
  }
}

async function run(context, first) {
  const second = await context.newPage();
  await second.goto(origin);
  await login(first, 'a');
  await checkView(second, 'a');
  await first.goto(origin + '/regreso');
  await checkView(first, 'a');
  await transition(first, second, 'a', 'b', 'goBack');
  await transition(first, second, 'b', 'a', 'goForward');
  await transition(first, second, 'a', 'c', 'goBack');
  await transition(first, second, 'c', null, 'goForward');
  for (const direction of ['goBack', 'goForward']) {
    await navigate(first, direction);
    await checkView(first, null);
    assert.deepEqual(await first.evaluate(() => window.seenNames), []);
    await checkCookie(context, null);
  }
  await checkView(second, null);
  assert.deepEqual(blocked, []);
  assert.deepEqual(errors, []);
  console.log('CA01: dos pestañas, cambio de rol y mismo rol, historial y cierre sin cookies');
}

const context = await chromium.launchPersistentContext(profile, {
  executablePath, headless: !visible, chromiumSandbox: true, serviceWorkers: 'block',
  args: ['--renderer-process-limit=1', '--num-raster-threads=1', '--disable-gpu'],
});
try {
  context.setDefaultTimeout(10000);
  await verifySandbox(context, profile, executablePath);
  context.on('page', page => page.on('pageerror', () => errors.push('pageerror')));
  await context.route('**/*', intercept);
  if (!visible) {
    // Keep even transient insertions of the old name, without changing the app or its events.
    await context.addInitScript(() => {
      window.seenNames = [];
      new MutationObserver(records => {
        for (const record of records) {
          if (record.target.id !== 'name') continue;
          for (const node of record.addedNodes) {
            if (node.textContent) window.seenNames.push(node.textContent);
          }
        }
      }).observe(document, { childList: true, subtree: true });
    });
  }
  const first = await context.newPage();
  await first.goto(origin);
  if (visible) await new Promise(resolve => first.once('close', resolve));
  else await run(context, first);
} finally {
  await context.close();
}
