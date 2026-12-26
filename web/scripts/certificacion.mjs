import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = fileURLToPath(new URL('../', import.meta.url));
const free = 'https://aqrldlmlszjtgpqiegaa.supabase.co';
const name = 'studiamatch-certificacion';
const projectId = '84be2b4d-63f6-4ea7-bd09-9f9dc0e21871';
const branch = 'certificacion';
const domain = name + '.pages.dev';
const host = 'certificacion.studiamatch.com';
const fields = readFileSync(join(web, 'src/lib/supabase.ts'), 'utf8')
  .match(/export const COURSE_PUBLIC_FIELDS = '([^']+)'/)[1];
const headers = '/*\n  X-Robots-Tag: noindex, nofollow\n  Cache-Control: private, no-store\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n';
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const digest = value => sha(JSON.stringify(value, (_, item) => item && typeof item === 'object' && !Array.isArray(item)
  ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b, 'en'))) : item));

function requireValid(ok, message) {
  if (!ok) throw new Error(message);
}

export function validate(env, now = Date.now()) {
  const commit = env.GITHUB_SHA;
  requireValid(env.GITHUB_REPOSITORY === 'romelhc95/studiamatch' && env.GITHUB_REPOSITORY_ID === '1510608913'
    && env.GITHUB_EVENT_NAME === 'push' && env.GITHUB_REF === 'refs/heads/develop' && env.GITHUB_REF_PROTECTED === 'true'
    && /^[0-9a-f]{40}$/.test(commit) && env.STUDIAMATCH_BUILD_COMMIT === commit, 'Revisión no autorizada');
  requireValid(env.STUDIAMATCH_BUILD_TARGET === branch && env.NEXT_PUBLIC_CERTIFICACION === 'true'
    && env.NEXT_PUBLIC_SUPABASE_URL === free && !env.NODE_OPTIONS && !env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES
    && !env.NEXT_PUBLIC_H3_MOCK_URL && !env.NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD, 'Entorno incompatible');
  const key = env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  requireValid(/^sb_publishable_[a-zA-Z0-9_-]{20,}$/.test(key) && sha(key) === env.CERT_FREE_KEY_SHA256
    && /^[a-f0-9]{64}$/.test(env.CERT_CATALOGO_SHA256), 'Referencia de Free ausente o distinta');
  requireValid(env.CERT_PERIMETRO === 'verificado' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(env.CERT_HASTA)
    && now < Date.parse(env.CERT_HASTA), 'Vigencia o perímetro sin acreditar');
}

async function request(send, url, options = {}) {
  const response = await send(url, { ...options, redirect: 'error', cache: 'no-store', signal: AbortSignal.timeout(15000) });
  requireValid(response.status === 200 && response.url === url && !response.redirected, 'Respuesta inesperada');
  return response;
}

async function current(env, send) {
  validate(env);
  const url = 'https://api.github.com/repos/romelhc95/studiamatch/branches/develop';
  const head = await (await request(send, url)).json();
  requireValid(head.name === 'develop' && head.protected && head.commit?.sha === env.GITHUB_SHA, 'Revisión obsoleta');
}

async function rows(env, send, table, columns, extra = '') {
  const url = free + '/rest/v1/' + table + '?select=' + columns + extra;
  const response = await request(send, url, { headers: { apikey: env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, Prefer: 'count=exact' } });
  const list = await response.json();
  const keys = columns.split(',');
  requireValid(Array.isArray(list) && list.length <= 1000 && response.headers.get('content-range') ===
    (list.length ? '0-' + (list.length - 1) + '/' + list.length : '*/0'), 'Lectura parcial');
  const ids = new Set();
  for (const row of list) {
    requireValid(row && typeof row.id === 'string' && row.id && !ids.has(row.id) &&
      Object.keys(row).length === keys.length && keys.every(k => Object.hasOwn(row, k)), 'Fila o ID inválido');
    ids.add(row.id);
  }
  return list;
}

export async function readCatalog(env, send) {
  await current(env, send);
  const courses = await rows(env, send, 'courses_public_effective', fields, '&order=created_at.desc');
  const institutions = await rows(env, send, 'institutions', 'id,name,slug');
  const categories = await rows(env, send, 'categories', 'id,name');
  const routes = new Map();
  requireValid(fields.split(',').length === 28 && courses.length, 'Contrato incompleto o vacío');
  for (const course of courses) {
    const institution = institutions.find(row => row.id === course.institution_id);
    const category = categories.find(row => row.id === course.category_id);
    requireValid(course.name?.trim() && institution?.name?.trim() && (!course.category_id || category?.name?.trim())
      && [institution.slug, course.slug].every(value => /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value)), 'Relación o ruta inválida');
    const route = 'courses/' + institution.slug + '/' + course.slug + '/index.html';
    requireValid(!routes.has(route), 'Ruta repetida');
    routes.set(route, { course, institution, category });
  }
  const ordered = values => [...values].sort((a, b) => a.id.localeCompare(b.id, 'en'));
  const snapshot = digest([ordered(courses), ordered(institutions), ordered(categories)]);
  requireValid(snapshot === env.CERT_CATALOGO_SHA256, 'Catálogo fuera del corte autorizado');
  validate(env);
  return { routes, snapshot };
}

function htmlCheck(html) {
  const directives = new Set();
  for (const [, tag, attrs] of html.matchAll(/<(meta|link)\b([^>]+)>/gi)) {
    const data = Object.fromEntries(Array.from(attrs.matchAll(/([^\s=]+)=(["'])(.*?)\2/g),
      ([, attr, , value]) => [attr.toLowerCase(), value.toLowerCase()]));
    requireValid(tag.toLowerCase() !== 'link' || !data.rel?.split(/\s+/).includes('canonical'), 'Canonical en certificación');
    if (data.name === 'robots') for (const directive of data.content.split(/[\s,]+/)) directives.add(directive);
  }
  requireValid(directives.has('noindex') && directives.has('nofollow') &&
    !['index', 'follow', 'all'].some(d => directives.has(d)), 'Robots inválido');
}

const types = {
  '.html': 'text/html', '.txt': 'text/plain', '.css': 'text/css', '.js': 'application/javascript',
  '.ico': 'image/x-icon', '.otf': 'font/otf', '.woff2': 'font/woff2', '.png': 'image/png', '.svg': 'image/svg+xml',
};

export function verifyExport(folder, catalog, commit) {
  const files = new Map();
  const pages = new Set(['index.html', 'compare/index.html', 'courses/index.html', 'terminos/index.html',
    'privacidad/index.html', '404.html', '404/index.html', '_not-found/index.html', ...catalog.routes.keys()]);
  for (const entry of readdirSync(folder, { recursive: true, withFileTypes: true })) {
    const path = join(entry.parentPath, entry.name);
    const file = path.slice(folder.length + 1);
    requireValid(!entry.isSymbolicLink() && /^[a-zA-Z0-9_.$/-]+$/.test(file) &&
      !file.split('/').some(part => ['admin','functions','_worker.js','_routes.json','_redirects'].includes(part)), 'Ruta fuera del export');
    if (entry.isDirectory()) continue;
    requireValid(entry.isFile() && (file === '_headers' || types[extname(file)]), 'Recurso no permitido');
    const bytes = readFileSync(path);
    requireValid(bytes.length > 0 && bytes.length <= 25 * 1024 * 1024, 'Tamaño no admitido');
    if (['.js','.txt','.html'].includes(extname(file))) {
      requireValid(!/h3-mock-build|sb_publishable_test|127\.0\.0\.1:3210|11111111-1111-4111-8111-111111111111|22222222-2222-4222-8222-222222222222/.test(bytes.toString()), 'Datos de ensayo');
    }
    if (file.endsWith('.html')) {
      requireValid(pages.delete(file), 'HTML fuera de rutas');
      htmlCheck(bytes.toString());
    }
    files.set(file, bytes);
  }
  requireValid(!pages.size && files.get('_headers')?.toString() === headers && files.size <= 20000, 'Export incompleto');
  const home = files.get('index.html').toString();
  const data = files.get('index.txt').toString();
  const lines = data.split('\n').filter(part => part.includes('"initialCourses":'));
  requireValid(lines.length === 1, 'Hidratación ambigua');
  const line = lines[0];
  const matches = JSON.parse(line.slice(line.indexOf(':') + 1));
  const display = matches[3].children[3].initialCourses;
  requireValid(Array.isArray(display) && new Set(display.map(row => row.id)).size === display.length,
    'Identidades de portada repetidas');
  requireValid(home.includes('Entorno de pruebas') && home.includes('certificacion-' + commit + '-') &&
    display.length === catalog.routes.size, 'Portada distinta');
  for (const [route, { course, institution, category }] of catalog.routes) {
    const row = display.find(item => item.id === course.id);
    requireValid(row && home.includes(course.id) && row.institution_slug === institution.slug &&
      row.institution_name === institution.name && row.category === category?.name &&
      Object.keys(course).every(k => Object.is(row[k], course[k]) ||
        (course[k] === null && row[k] === undefined && ['expected_monthly_salary','view_count','comparison_count'].includes(k))),
      'Datos de portada discordantes');
    const html = files.get(route).toString();
    const ld = JSON.parse(html.match(/<script type="application\/ld\+json">([^<]+)<\/script>/)[1]);
    requireValid(ld['@type'] === 'Course' && ld.name === course.name && ld.provider.name === institution.name &&
      ld.url === course.url && (!course.price_pen || ld.offers?.price === course.price_pen), 'Ficha discordante');
  }
  return files;
}
async function api(send, url, token, body) {
  const options = { headers: { Authorization: 'Bearer ' + token } };
  if (body) {
    options.method = 'POST';
    if (body instanceof FormData) options.body = body;
    else {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
  }
  const result = await (await request(send, url, options)).json();
  requireValid(result.success === true && !result.errors?.length, 'Cloudflare rechazó la operación');
  return result.result;
}

async function protectedRoute(env, send, origin, path, expected) {
  const url = origin + path;
  const response = await send(url, { redirect: 'manual', cache: 'no-store', signal: AbortSignal.timeout(10000) });
  requireValid(response.status === 403 || (response.status === 302 &&
    /^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com\/cdn-cgi\/access\/login\//.test(response.headers.get('location'))),
    'Acceso anónimo al sitio');
  if (!expected) return;
  const checked = await request(send, url, { headers: {
    'CF-Access-Client-Id': env.CF_ACCESS_CLIENT_ID, 'CF-Access-Client-Secret': env.CF_ACCESS_CLIENT_SECRET,
  } });
  requireValid(/\bnoindex\b/i.test(checked.headers.get('x-robots-tag')) &&
    /\bnofollow\b/i.test(checked.headers.get('x-robots-tag')) &&
    /\bno-store\b/i.test(checked.headers.get('cache-control')) &&
    sha(Buffer.from(await checked.arrayBuffer())) === sha(expected), 'Cabeceras o bytes distintos');
}

export async function publish(env, send, files, snapshot) {
  validate(env);
  requireValid(/^[a-f0-9]{32}$/.test(env.CF_ACCOUNT_ID) && env.CF_API_TOKEN &&
    env.CF_ACCESS_CLIENT_ID && env.CF_ACCESS_CLIENT_SECRET, 'Falta autorización de publicación');
  const base = 'https://api.cloudflare.com/client/v4/accounts/' + env.CF_ACCOUNT_ID + '/pages/';
  const project = base + 'projects/' + name;
  const getProject = async () => {
    const p = await api(send, project, env.CF_API_TOKEN);
    requireValid(p.id === projectId && p.name === name && p.production_branch === branch && p.subdomain === domain &&
      !p.source && p.domains?.includes(domain) && p.domains.includes(host) &&
      p.domains.every(d => [host,domain].includes(d)) && p.canonical_deployment?.environment === 'production' &&
      p.canonical_deployment?.deployment_trigger?.metadata?.branch === branch, 'Proyecto o rama discordante');
    return p.canonical_deployment;
  };
  const prior = await getProject();
  await current(env, send);
  for (const site of [domain, host]) await protectedRoute(env, send, 'https://' + site, '/');
  const access = await request(send, 'https://' + host + '/', { headers: {
    'CF-Access-Client-Id': env.CF_ACCESS_CLIENT_ID, 'CF-Access-Client-Secret': env.CF_ACCESS_CLIENT_SECRET,
  } });
  await access.body?.cancel();
  requireValid(snapshot === env.CERT_CATALOGO_SHA256, 'Corte de publicación distinto');
  const { blake3 } = await import('@noble/hashes/blake3');
  const manifest = {};
  const assets = new Map();
  for (const [file, bytes] of files) {
    if (file === '_headers') continue;
    const value = bytes.toString('base64');
    const key = Buffer.from(blake3(value + extname(file).slice(1))).toString('hex').slice(0,32);
    manifest['/' + file] = key;
    assets.set(key, { key, value, metadata: { contentType: types[extname(file)] }, base64: true });
  }
  const assetApi = 'https://api.cloudflare.com/client/v4/pages/assets/';
  const upload = (await api(send, project + '/upload-token', env.CF_API_TOKEN)).jwt;
  requireValid(upload, 'Falta permiso de subida');
  const hashes = [...assets.keys()];
  const missing = await api(send, assetApi + 'check-missing', upload, { hashes });
  requireValid(Array.isArray(missing) && missing.every(key => assets.has(key)), 'Inventario inesperado');
  let group = [];
  let size = 0;
  for (const key of missing) {
    const item = assets.get(key);
    if (size + item.value.length > 8 * 1024 * 1024 || group.length === 1000) {
      await api(send, assetApi + 'upload', upload, group);
      group = [];
      size = 0;
    }
    group.push(item);
    size += item.value.length;
  }
  if (group.length) await api(send, assetApi + 'upload', upload, group);
  await api(send, assetApi + 'upsert-hashes', upload, { hashes });
  const remaining = await api(send, assetApi + 'check-missing', upload, { hashes });
  requireValid(Array.isArray(remaining) && !remaining.length, 'Recursos sin confirmar');
  const payload = new FormData();
  payload.set('branch', branch);
  payload.set('commit_hash', env.GITHUB_SHA);
  payload.set('commit_dirty', 'false');
  payload.set('manifest', JSON.stringify(manifest));
  payload.set('_headers', new Blob([headers], { type: 'text/plain' }), '_headers');
  requireValid((await getProject()).id === prior.id, 'Cambio concurrente en Pages');
  requireValid((await readCatalog(env, send)).snapshot === snapshot, 'Cambio de datos');
  await current(env, send);
  const deployment = await api(send, project + '/deployments', env.CF_API_TOKEN, payload);
  requireValid(/^[a-f0-9-]{36}$/.test(deployment.id) && deployment.environment === 'production' &&
    deployment.project_id === projectId && deployment.deployment_trigger?.metadata?.branch === branch &&
    deployment.deployment_trigger?.metadata?.commit_hash === env.GITHUB_SHA, 'Acuse incierto');
  console.log('Despliegue recibido', deployment.id, 'anterior', prior.id);
  let checked;
  for (let attempt = 0; attempt < 12; attempt++) {
    checked = await api(send, project + '/deployments/' + deployment.id, env.CF_API_TOKEN);
    if (checked.latest_stage?.status === 'success') break;
    requireValid(['active','idle'].includes(checked.latest_stage?.status), 'Despliegue fallido');
    await new Promise(resolve => setTimeout(resolve, 3000));
  }
  requireValid(checked.latest_stage?.status === 'success' && (await getProject()).id === deployment.id, 'Publicación sin confirmar');
  requireValid(checked.url === 'https://' + deployment.id.slice(0,8) + '.' + domain, 'URL de versión inesperada');
  await protectedRoute(env, send, checked.url, '/');
  await protectedRoute(env, send, 'https://' + domain, '/');
  const target = 'https://' + host;
  for (const [file, bytes] of files) {
    if (file === 'index.html' || file.startsWith('courses/') && file.endsWith('/index.html')) {
      await protectedRoute(env, send, target, '/' + file.slice(0,-'index.html'.length), bytes);
    }
  }
  await current(env, send);
  return deployment.id;
}

async function main() {
  const env = process.env;
  const step = process.argv[2];
  requireValid(['comprobar','preparar','publicar'].includes(step), 'Fase desconocida');
  const catalog = await readCatalog(env, fetch);
  const folder = join(web, 'out');
  if (step === 'comprobar') {
    requireValid(!existsSync(folder) && !existsSync(join(web, '.next')), 'Build anterior');
    return;
  }
  const id = readFileSync(join(web, '.next/BUILD_ID'), 'utf8');
  requireValid(id.startsWith(branch + '-' + env.GITHUB_SHA + '-') && /^[a-f0-9-]{36}$/.test(id.slice(-36)), 'Build distinto');
  if (step === 'preparar') writeFileSync(join(folder, '_headers'), headers, { flag: 'wx' });
  const files = verifyExport(folder, catalog, env.GITHUB_SHA);
  const manifest = digest([...files].map(([file, bytes]) => [file, sha(bytes)]).sort());
  const receipt = JSON.stringify({ id, snapshot: catalog.snapshot, manifest });
  const path = join(web, '.next/certificacion.json');
  if (step === 'preparar') writeFileSync(path, receipt, { flag: 'wx' });
  else {
    requireValid(readFileSync(path,'utf8') === receipt, 'Export alterado');
    await publish(env, fetch, files, catalog.snapshot);
  }
  console.log('Certificación', step, id, manifest, files.size);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(() => {
    console.error('Certificación detenida. Revisar etapa y recibo antes de continuar.');
    process.exitCode = 1;
  });
}
