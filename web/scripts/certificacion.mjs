import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { certificationVersion } from '../../db/free-nueva.mjs';
import { confirm, source } from './version-certificacion.mjs';
import { validApproval, readApprovals } from './evidencia-certificacion.mjs';
import { checkDeployment } from './migraciones.mjs';
import { validStart, expireCatalog, keepReferences } from './pages-detalle.mjs';
import { displayCourse, readH2 } from '../src/lib/catalog-h2.cjs';
import { cpSync, mkdtempSync, existsSync, readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = fileURLToPath(new URL('../', import.meta.url));
const repository = 'https://api.github.com/repos/romelhc95/studiamatch';
const repositoryId = 1510608913;
const workflow = '.github/workflows/catalogo.yml';
const fields = readFileSync(join(web, 'src/lib/supabase.ts'), 'utf8')
  .match(/export const COURSE_PUBLIC_FIELDS = '([^']+)'/)[1];
const freeKeyPin = 'b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06';
const headers = '/*\n  X-Robots-Tag: noindex, nofollow\n  Cache-Control: private, no-store\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: same-origin\n  Content-Security-Policy: connect-src \'self\'; form-action \'self\'; frame-ancestors \'none\'\n';
const sha = bytes => createHash('sha256').update(bytes).digest('hex');

function requireValid(ok, message) {
  if (!ok) throw new Error(message);
}

function validatePages(env) {
  const commit = env.CF_PAGES_COMMIT_SHA;
  requireValid(env.CF_PAGES === '1' && env.CF_PAGES_BRANCH === 'develop' &&
    /^[0-9a-f]{40}$/.test(commit) &&
    /^https:\/\/(?:[0-9a-f]{8}\.)?studiamatch-certificacion-git\.pages\.dev$/.test(env.CF_PAGES_URL), 'Destino Pages inválido');
  requireValid(env.CERT_PERIMETRO === 'verificado' && env.CERTIFICACION_MODO === 'free', 'Certificación sin habilitar');
  for (const name of ['NODE_OPTIONS','NEXT_PUBLIC_SUPABASE_URL','NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
    'NEXT_PUBLIC_H3_MOCK_URL','NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD','NEXT_FONT_GOOGLE_MOCKED_RESPONSES',
    'NEXT_PUBLIC_CATALOGO_ENSAYO','NEXT_PUBLIC_CATALOGO_FREE','NEXT_PUBLIC_CATALOGO_PRO',
    'STUDIAMATCH_BUILD_TARGET','STUDIAMATCH_BUILD_COMMIT','STUDIAMATCH_SNAPSHOT_SHA256',
    'MAIN_PRO_URL','MAIN_PRO_PUBLICABLE','MIGRACIONES_PRO','MIGRACIONES_PRO_SHA256','CF_API_TOKEN','CF_ACCESS_CLIENT_ID','CF_ACCESS_CLIENT_SECRET','GITHUB_TOKEN']) {
    requireValid(!env[name], 'Configuración incompatible');
  }
  return commit;
}

export function validate(env) {
  const commit = validatePages(env);
  freeConfig(env, Date.now());
  return commit;
}

function quota(headers, name) {
  const value = headers?.get('x-ratelimit-' + name);
  return /^\d{1,12}$/.test(value) ? Number(value) : null;
}

async function get(send, url, stage, budget) {
  for (let attempt = 1; attempt <= 2; attempt++) {
    let response;
    const signal = AbortSignal.timeout(8000);
    try {
      response = await send(url, {
        headers: { Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
        redirect: 'error', cache: 'no-store', credentials: 'omit', signal,
      });
    } catch {
      // Do not print transport exceptions, URLs, header values or response bodies.
    }
    const http = Number.isInteger(response?.status) && response.status >= 100 && response.status <= 599
      ? response.status : null;
    const headers = response?.headers;
    const link = headers?.has('link') ?? null;
    const remaining = quota(headers, 'remaining');
    const limit = quota(headers, 'limit');
    const retryAfter = headers?.has('retry-after') ?? null;
    const exact = response?.url === url && response.redirected === false;
    const transient = !response ? signal.aborted : exact && link === false &&
      [502, 503, 504].includes(http) && !retryAfter && remaining !== 0;
    const retry = transient && budget.retries > 0;
    console.info('GitHub CI', JSON.stringify({ stage, attempt, http, link, remaining, limit, retryAfter, exact, retry }));
    if (retry) {
      budget.retries--;
      await budget.delay();
      continue;
    }
    requireValid(remaining !== 0 || (http === 200 && stage === 'post.confirm'), 'Cuota de GitHub agotada');
    requireValid(http === 200 && exact && link === false && retryAfter === false,
      'Lectura de GitHub incompleta o redirigida');
    try {
      const data = await response.json();
      requireValid(data && typeof data === 'object' && !Array.isArray(data), 'Respuesta de GitHub inválida');
      return data;
    } catch {
      throw new Error('Respuesta de GitHub inválida');
    }
  }
  throw new Error('Lectura de GitHub agotada');
}

async function head(send, commit, stage, budget) {
  const branch = await get(send, repository + '/branches/develop', stage, budget);
  requireValid(branch.name === 'develop' && branch.protected === true && branch.commit?.sha === commit,
    'HEAD obsoleto o sin protección');
}

const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

// Pages ya está vinculada a Git. Solo espera la entrega efectiva de sus dependencias.
export async function waitRelease(commit,tree,send=fetch,wait=()=>pause(15000),final=false) {
  requireValid([commit,tree].every(x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x)), 'Corte inválido');
  const url='https://release-cert.studiamatch.com/ready/'+commit+'/'+tree;
  for(let n=0;n<=24;n++){
    const reply=await send(url,{method:'GET',redirect:'error',credentials:'omit',cache:'no-store',
      signal:AbortSignal.timeout(8000)});
    requireValid(!reply.redirected&&reply.url===url,'Destino de entrega inválido');
    if(reply.status===204)return;
    requireValid(!final&&reply.status===425&&n<24,'Servicios sin confirmar para esta revisión');
    await wait();
  }
}

export async function verifyCI(env, send, wait = () => pause(40000), { previous, budget = {
  retries: 1, delay: () => pause(1000),
} } = {}) {
  const commit = validatePages(env);
  const stage = previous ? 'post' : 'pre';
  if (previous) requireValid(previous.commit === commit, 'Revisión modificada durante la compilación');
  else await head(send, commit, 'pre.head', budget);
  for (let attempt = 0; attempt < (previous ? 1 : 12); attempt++) {
    const listing = await get(send, repository + '/actions/workflows/catalogo.yml/runs?branch=develop&event=push&head_sha=' + commit + '&per_page=100', stage + '.runs', budget);
    requireValid(Array.isArray(listing.workflow_runs) && listing.total_count === listing.workflow_runs.length &&
      listing.total_count <= 1, 'Ejecución ambigua');
    const run = listing.workflow_runs[0];
    if (previous) requireValid(run?.id === previous.run && run.run_attempt === previous.attempt
      && run.status === 'completed', 'Ejecución modificada durante la compilación');
    if (run) {
      requireValid(run.repository?.id === repositoryId && run.head_repository?.id === repositoryId &&
        run.path === workflow && run.head_branch === 'develop' && run.event === 'push' && run.head_sha === commit &&
        Number.isSafeInteger(run.id) && run.id > 0 && Number.isSafeInteger(run.run_attempt) && run.run_attempt > 0,
        'Ejecución ajena');
      if (run.status === 'completed') {
        requireValid(run.conclusion === 'success', 'CI fallida');
        const url = repository + '/actions/runs/' + run.id + '/attempts/' + run.run_attempt + '/jobs?per_page=100';
        const result = await get(send, url, stage + '.jobs', budget);
        requireValid(result.total_count === 2 && result.jobs?.length === 2, 'Jobs incompletos o ambiguos');
        const job = result.jobs.find(item => item.name === 'catalogo-ci');
        const migration = result.jobs.find(item => item.name === 'migraciones-free');
        requireValid([job,migration].every(item => item && item.run_id === run.id &&
          item.run_attempt === run.run_attempt && item.head_sha === commit && item.status === 'completed' &&
          item.conclusion === 'success' && Number.isSafeInteger(item.id) && item.id > 0) &&
          job.id !== migration.id, 'Job no aprobado');
        if (previous) requireValid(job.id === previous.job && migration.id === previous.migration,
          'Job modificado durante la compilación');
        await head(send, commit, stage + '.confirm', budget);
        return { commit, run: run.id, attempt: run.run_attempt, job: job.id, migration: migration.id };
      }
      requireValid(['queued','in_progress','pending','requested','waiting'].includes(run.status)
        && run.conclusion === null, 'Estado de CI incierto');
    }
    if (!previous && attempt < 11) await wait();
  }
  throw new Error('Plazo de CI agotado');
}

const free = 'https://qulwlgpjoqkkwzinqsjh.supabase.co';

function utc(value) {
  requireValid(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value) && Number.isFinite(Date.parse(value))
    && new Date(value).toISOString() === value.slice(0, -1) + '.000Z', 'Plazo inválido');
  return Date.parse(value);
}

function freeConfig(env, now) {
  requireValid(env.CERT_NUEVA_KEY_SHA256 === freeKeyPin, 'Huella Free ajena');
  const key = env.CERT_NUEVA_PUBLICABLE;
  requireValid(env.CERT_NUEVA_URL === free && /^sb_publishable_[a-zA-Z0-9_-]{20,}$/.test(key)
    && sha(key) === env.CERT_NUEVA_KEY_SHA256, 'Origen o clave publicable Free sin acreditar');
  requireValid(env.CERT_NUEVA_PERMISO && sha(env.CERT_NUEVA_PERMISO) === env.CERT_NUEVA_PERMISO_SHA256,
    'Permiso editorial sin referencia independiente');
  const permit = JSON.parse(env.CERT_NUEVA_PERMISO);
  requireValid(permit?.origin === free && Number.isSafeInteger(permit.version) && permit.version > 0
    && String(permit.version) === env.CERT_NUEVA_VERSION && Array.isArray(permit.approved)
    && utc(permit.since) <= now && now < utc(permit.until), 'Permiso editorial ausente o vencido');
  const ids = new Set();
  const editions = new Set();
  for (const grant of permit.approved) {
    requireValid(grant.is_mock_data === false && grant.id && grant.edition && !ids.has(grant.id)
      && !editions.has(grant.edition) && Number.isSafeInteger(grant.revision) && grant.revision > 0
      && /^[a-f0-9]{64}$/.test(grant.sha256) && grant.zone && validApproval(grant,now),
      'Edición sin aprobación verificable');
    requireValid(validStart(grant.start, grant.zone, now), 'Ficha sin acreditación válida');
    ids.add(grant.id);
    editions.add(grant.edition);
  }
  return permit;
}

const fingerprint = value => sha(JSON.stringify(value, (_, item) => item && typeof item === 'object' && !Array.isArray(item)
  ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b, 'en'))) : item));

// Las vistas H2 continúan cerradas en 007. Una selección positiva requiere un
// corte de servidor, permiso independiente y revalidación viva por Pages.
function projection(rows) {
  const maps=[new Map(),new Map(),new Map()];
  const shapes=[fields,'id,name,slug','id,name'].map(list=>list.split(','));
  for(const {projection} of rows) {
    requireValid(Array.isArray(projection) && projection.length===3,'Proyección incompleta');
    projection.forEach((item,i)=>{
      const keys=shapes[i];
      requireValid(item && Object.keys(item).length===keys.length && keys.every(k=>Object.hasOwn(item,k))
        && (!maps[i].has(item.id) || (i>0 && fingerprint(maps[i].get(item.id))===fingerprint(item))),
        'Proyección incompatible');
      maps[i].set(item.id,item);
    });
  }
  return maps.map(map=>[...map.values()]);
}
const evidence = new WeakMap();
export async function readFree(env, send, now = Date.now(), query) {
  const permit = freeConfig(env, now);
  const live = !!permit.approved.length && !query;
  const cut = env.CERT_NUEVA_CORTE;
  requireValid(!live || (typeof cut==='string' && sha(cut)===env.CERT_NUEVA_CORTE_SHA256),
    'Falta el lector privado de 006 y su corte 007');
  let [courses,institutions,categories] = await readH2(free, env.CERT_NUEVA_PUBLICABLE, fields, send);
  if (live) {
    requireValid(!courses.length && !institutions.length && !categories.length,'Doble origen de catálogo');
    const rows=JSON.parse(cut);
    requireValid(Array.isArray(rows) && rows.length===permit.approved.length,'Corte incompleto');
    [courses,institutions,categories]=projection(rows);
    query=async()=>rows;
  }
  const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  const slug = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
  requireValid([...courses,...institutions,...categories].every(row =>
    uuid.test(row.id) && typeof row.name === 'string' && row.name.trim()) &&
    institutions.every(row => typeof row.slug === 'string' && slug.test(row.slug)), 'Directorio o curso inválido');
  const paths = new Set();
  const routes = new Map();
  const approved = new Map(permit.approved.map(item => [item.id, item]));
  const selected = { courses: [], institutions: [], categories: [] };
  for (const course of courses) {
    const institution = institutions.find(entry => entry.id === course.institution_id);
    const category = categories.find(entry => entry.id === course.category_id);
    requireValid(institution && (course.category_id === null || category)
      && typeof course.slug === 'string' && slug.test(course.slug), 'Relación o ruta inválida');
    const route = 'courses/' + institution.slug + '/' + course.slug + '/index.html';
    requireValid(!paths.has(route), 'Ruta repetida');
    paths.add(route);
    const grant = approved.get(course.id);
    if (!grant) continue;
    const start = course.start_date;
    requireValid(grant.route === route && grant.url === course.url && grant.start === start &&
      grant.sha256 === fingerprint([course, institution, category ?? null]), 'Ficha sin acreditación válida');
    routes.set(route, { course, institution, category });
    selected.courses.push(course);
    if (!selected.institutions.includes(institution)) selected.institutions.push(institution);
    if (category && !selected.categories.includes(category)) selected.categories.push(category);
  }
  requireValid(routes.size === approved.size, 'Falta una ficha autorizada');
  const checked = await readApprovals(permit.approved, query, fingerprint, now);
  const pin = env.CERT_NUEVA_PERMISO_SHA256;
  const catalog = { routes, selected, snapshot:fingerprint([pin, courses, institutions, categories, ...checked.values()]) };
  evidence.set(catalog,{pin,checked,live});
  return catalog;
}

export async function confirmFree(env, send, snapshot, query) {
  const current = await readFree(env, send, Date.now(), query);
  requireValid(current.snapshot === snapshot, 'Catálogo modificado durante la compilación');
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

export function verifyExport(folder, catalog, commit, shell=false) {
  requireValid(catalog.selected, 'Solo catálogo Free');
  const files = new Map();
  const pages = new Set(['index.html', 'compare/index.html', 'courses/index.html', 'terminos/index.html',
    'privacidad/index.html', '404.html', '404/index.html', '_not-found/index.html', ...catalog.routes.keys()]);
  for (const entry of readdirSync(folder, { recursive: true, withFileTypes: true })) {
    const path = join(entry.parentPath, entry.name);
    const file = path.slice(folder.length + 1);
    const safePath = file.replace(/^_next\/static\/chunks\/app\/courses\/\[institution\](?:\/\[slug\])?(?=\/|$)/, '_next/static/chunks/app/courses/route');
    requireValid(!entry.isSymbolicLink() && /^[a-zA-Z0-9_.$/-]+$/.test(safePath) &&
      !file.split('/').some(part => ['admin','functions','_worker.js','_routes.json','_redirects'].includes(part)), 'Ruta fuera del export');
    if (entry.isDirectory()) continue;
    requireValid(entry.isFile() && (file === '_headers' || types[extname(file)]), 'Recurso no permitido');
    const bytes = readFileSync(path);
    requireValid(bytes.length > 0 && bytes.length <= 25 * 1024 * 1024, 'Tamaño no admitido');
    if (['.js','.txt','.html'].includes(extname(file))) {
      requireValid(!/certificacion-ensayo-|Simulación · datos ficticios|11111111-1111-4111-8111-111111111111|22222222-2222-4222-8222-222222222222/.test(bytes.toString()), 'Muestra de ensayo');
      requireValid(!/h3-mock-build|sb_publishable_[a-zA-Z0-9_-]{8,}|127\.0\.0\.1:3210|[a-z0-9-]+\.supabase\.co/.test(bytes.toString()), 'Fuente externa o mock detectado');
    }
    if (file.endsWith('.js')) requireValid(!/"roi_months\\?"\s*:/.test(bytes.toString()), 'Campo privado en instantánea');
    if (/\.(html|txt)$/.test(file)) {
      requireValid(!bytes.includes('roi_months'), 'Datos de portada discordantes o campo privado en la ficha');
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
  if(shell){
    requireValid(!catalog.routes.size && !catalog.selected.courses.length && home.includes('Certificación · Free') &&
      home.includes('certificacion-' + commit + '-') && home.includes('Cargando programas') &&
      files.get('compare/index.html').toString().includes('Cargando programas') &&
      !data.includes('"initialCourses"') && !home.includes('application/ld+json') &&
      ![...files.keys()].some(file=>file.startsWith('courses/')&&file.split('/').length>2),'Plantilla de ediciones inválida');
    return files;
  }
  if (!catalog.routes.size) {
    requireValid(!catalog.routes.size && home.includes('Certificación · Free') &&
      home.includes('certificacion-' + commit + '-') && home.includes('No hay programas disponibles') &&
      files.get('compare/index.html').toString().includes('No hay programas para comparar') &&
      !data.includes('"initialCourses"') && !home.includes('application/ld+json') &&
      ![...files.keys()].some(file => file.startsWith('courses/') && file.split('/').length > 2),
      'La salida vacía contiene fichas o datos de cursos');
    return files;
  }
  const lines = data.split('\n').filter(part => part.includes('"initialCourses":'));
  requireValid(lines.length === 1, 'Hidratación ambigua');
  const line = lines[0];
  const matches = JSON.parse(line.slice(line.indexOf(':') + 1));
  const display = matches[3].children[3].initialCourses;
  requireValid(Array.isArray(display) && new Set(display.map(row => row.id)).size === display.length,
    'Identidades de portada repetidas');
  requireValid(home.includes('Certificación · Free') &&
    home.includes('certificacion-' + commit + '-') &&
    display.length === catalog.routes.size, 'Portada distinta');
  for (const [route, { course, institution, category }] of catalog.routes) {
    const row = display.find(item => item.id === course.id);
    requireValid(row && home.includes(course.id) && row.institution_slug === institution.slug &&
      row.institution_name === institution.name && row.category === category?.name &&
      !Object.hasOwn(row, 'roi_months') && Object.entries(displayCourse(course)).every(([k,value]) => Object.is(row[k], value) ||
        (value === null && (row[k] === undefined || row[k] === '$undefined') &&
          ['expected_monthly_salary','view_count','comparison_count'].includes(k))),
      'Datos de portada discordantes');
    const html = files.get(route).toString();
    const ld = JSON.parse(html.match(/<script type="application\/ld\+json">([^<]+)<\/script>/)[1]);
    requireValid(ld['@type'] === 'Course' && ld.name === course.name && ld.provider.name === institution.name &&
      ld.url === course.url && (!course.price_pen || ld.offers?.price === course.price_pen), 'Ficha discordante');
  }
  return files;
}
const detailFiles = ['index.html', 'index.txt', '__next._full.txt', '__next._tree.txt',
  '__next.courses.$d$institution.$d$slug.__PAGE__.txt'];

// The earliest civil boundary is found in the institution's zone, including DST transitions.
function deadline(permit, now, catalog, pin) {
  const verified = evidence.get(catalog);
  requireValid(verified?.pin === pin, 'Catálogo sin cotejo vigente');
  let end = utc(permit.until);
  for (const grant of permit.approved) {
    const until = verified.checked.get(grant.id)?.until;
    requireValid(until > now, 'Evidencia de ficha vencida');
    end = Math.min(end, until);
    if (!validStart(grant.start, grant.zone, end - 1)) {
      let low = now;
      let high = end;
      while (high - low > 1) {
        const mid = low + Math.floor((high - low) / 2);
        if (validStart(grant.start, grant.zone, mid)) low = mid;
        else high = mid;
      }
      end = high;
    }
  }
  return end;
}

export function prepareExport(folder, catalog, id, env, now = Date.now()) {
  const files = verifyExport(folder, catalog, env.CF_PAGES_COMMIT_SHA,!!env.CERT_NUEVA_EDICIONES_SHA256);
  if (catalog.routes.size) {
    const permit = freeConfig(env, now);
    const until = deadline(permit, now, catalog, env.CERT_NUEVA_PERMISO_SHA256);
    const tags = permit.approved.map(grant => {
      requireValid(/^[a-zA-Z0-9_-]{1,64}$/.test(grant.id), 'Referencia inválida');
      return '<meta name="sm-info-' + grant.id + '" content="' + fingerprint(grant) + '">';
    }).join('');
    const ids = JSON.stringify(catalog.selected.courses.map(({id}) => id)).replaceAll('<', '\\u003c');
    for (const [name, bytes] of files) {
      if (!name.endsWith('.html')) continue;
      const approved = name === 'index.html' ? ids : 'undefined';
      const script = '<script>(' + expireCatalog.toString() + ')(' + until + ',' + approved + ',' +
        keepReferences.toString() + ')</script>';
      const html = bytes.toString();
      requireValid(html.split('<head>').length === 2, 'Cabecera de export ambigua');
      const guarded = Buffer.from(html.replace('<head>', '<head>' + script + tags));
      requireValid(guarded.length <= 25 * 1024 * 1024, 'Tamaño no admitido');
      writeFileSync(join(folder, name), guarded);
      files.set(name, guarded);
    }
  }
  return { files, artifacts:detailArtifacts(files, catalog, id, env, now) };
}

export function detailArtifacts(files, catalog, id, env, now = Date.now()) {
  requireValid(catalog.selected, 'Solo catálogo Free');
  const permit = freeConfig(env, now);
  const mode = 'free';
  validatePages(env);
  const host = new URL(env.CF_PAGES_URL).host;
  const prefix = 'certificacion-' + env.CF_PAGES_COMMIT_SHA + '-';
  requireValid(env.CERTIFICACION_MODO === mode && id.startsWith(prefix) &&
    /^[a-f0-9-]{36}$/.test(id.slice(prefix.length)), 'Versión de fichas discordante');
  const lease = {
    pin: env.CERT_NUEVA_PERMISO_SHA256, version: String(permit.version),
    from: utc(permit.since), until: utc(permit.until), deadline:deadline(permit, now, catalog, env.CERT_NUEVA_PERMISO_SHA256),
  };
  const offers = {};
  const assets = {};
  const remaining = new Set([...files.keys()].filter(file => file.startsWith('courses/') && file.split('/').length > 2));
  for (const [route, { course }] of catalog.routes) {
    const grant = permit?.approved.find(item => item.route === route);
    requireValid(grant?.id === course.id && grant.start === course.start_date, 'Ficha no autorizada');
    const window = {
      start: grant.start, zone: grant.zone, until: evidence.get(catalog).checked.get(grant.id).until,
    };
    offers[fingerprint(grant)] = window;
    const base = route.slice(0, -'index.html'.length);
    for (const suffix of detailFiles) {
      const name = base + suffix;
      const bytes = files.get(name);
      requireValid(remaining.delete(name) && bytes?.length, 'Recurso de ficha ausente');
      const path = '/' + base + (suffix === 'index.html' ? '' : suffix);
      assets[path] = { length: bytes.length, sha256: sha(bytes), window, type:types[extname(name)] };
    }
  }
  requireValid(!remaining.size && permit.approved.length === catalog.routes.size, 'Fichas fuera del manifiesto');
  for (const [name, bytes] of files) {
    if (name === '_headers' || (name.startsWith('courses/') && name.split('/').length > 2)) continue;
    const path = ('/' + name).replace(/\/index\.html$/, '/');
    const type = types[extname(name)];
    requireValid(type && bytes.length && !Object.hasOwn(assets, path), 'Recurso común inválido');
    assets[path] = { length: bytes.length, sha256:sha(bytes), type };
  }
  const scope=env.CERT_NUEVA_EDICIONES_SHA256;
  if(scope!==undefined)requireValid(/^[0-9a-f]{64}$/.test(scope) && !catalog.routes.size &&
    !permit.approved.length && !env.CERT_NUEVA_CORTE,'No mezclar el permiso por institución con cortes estáticos');
  const pilot=env.CERT_NUEVA_PILOTO;
  if(pilot!==undefined)requireValid(['015','016','021'].includes(pilot) && !!scope && mode==='free','Permiso de lectura incompatible');
  const manifest = JSON.stringify({ id, mode, host, scope, pilot, lease, assets, offers, live:evidence.get(catalog)?.live, empty:!catalog.routes.size });
  const template = readFileSync(new URL('./pages-detalle.mjs', import.meta.url), 'utf8');
  const service = readFileSync(new URL('./informacion.mjs', import.meta.url), 'utf8');
  const header = /^import \{ requestInformation \} from '\.\/informacion\.mjs';/;
  requireValid(header.test(template), 'Entrada de solicitudes distinta');
  const worker = template.replace(header, () => service) + '\nexport default createDetailWorker(' + manifest + ", '" + sha(manifest) + "');\n";
  const routes = JSON.stringify({ version: 1, include: ['/*'], exclude: [] });
  return { '_worker.js': worker, '_routes.json': routes };
}

export function emptyWorkspace() {
  const folder = mkdtempSync(join(web, '.certificacion-'));
  const detail = join(web, 'src/app/courses/[institution]/[slug]/page.tsx');
  for (const name of ['package.json','next.config.js','tsconfig.json','postcss.config.mjs','src','public']) {
    cpSync(join(web, name), join(folder, name), { recursive: true, filter: file => file !== detail });
  }
  return folder;
}

export function cleanCheckout(status, temporary) {
  if (status === '') return true;
  return /^web\/\.certificacion-[a-zA-Z0-9]{6}$/.test(temporary) &&
    status === '?? ' + temporary + '/\0';
}

async function main() {
  const commit = validate(process.env);
  const git = (...args) => execFileSync('git', args, { cwd: web, encoding: 'utf8', stdio:['ignore','pipe','ignore'] }).trim();
  requireValid(git('rev-parse','--verify','HEAD') === commit && !git('status','--porcelain'), 'Checkout discordante');
  const out = join(web, 'out');

  requireValid(!existsSync(out) && !existsSync(join(web, '.next')), 'Restos de otra compilación');
  const target = 'certificacion';
  const budget = { retries: 1, delay: () => pause(1000) };
  const before = await verifyCI(process.env, fetch, undefined, { budget });
  const tree = git('rev-parse','HEAD^{tree}');
  const schema = checkDeployment('develop',commit,tree,process.env);
  const receipt = source(process.env);
  await confirm(certificationVersion, receipt, fetch);
  await waitRelease(commit,tree);
  const catalog = await readFree(process.env, fetch);
  // Evidence and approval cover all 28 fields. Only the display projection enters Next.
  const display = JSON.stringify({ ...catalog.selected, courses: catalog.selected.courses.map(displayCourse) });
  const workspace = catalog.routes.size ? web : emptyWorkspace();
  const stage = join(workspace, '.next/free-verificado');
  const generated = join(workspace, 'out');
  try {
    execFileSync(process.execPath, [join(web, 'node_modules/next/dist/bin/next'), 'build', '--webpack'], {
      cwd: workspace, stdio: 'inherit', env: {
        PATH: process.env.PATH, HOME: process.env.HOME, NODE_ENV: 'production', NEXT_TELEMETRY_DISABLED: '1',
        NEXT_PUBLIC_CERTIFICACION: 'true',
        SM_EDITION_SHELL:process.env.CERT_NUEVA_EDICIONES_SHA256?'1':'0',
        NEXT_PUBLIC_CATALOGO_FREE: display,
        STUDIAMATCH_SNAPSHOT_SHA256: sha(display),
        STUDIAMATCH_BUILD_TARGET: target, STUDIAMATCH_BUILD_COMMIT: commit,
      },
    });
  } finally {
    if (existsSync(generated)) renameSync(generated, stage);
  }
  const id = readFileSync(join(workspace, '.next/BUILD_ID'), 'utf8');
  requireValid(id.startsWith(target + '-' + commit + '-') && /^[a-f0-9-]{36}$/.test(id.slice(-36)), 'Build discordante');
  writeFileSync(join(stage, '_headers'), headers, { flag: 'wx' });
  const {files, artifacts} = prepareExport(stage, catalog, id, process.env);
  for (const [file, bytes] of Object.entries(artifacts)) writeFileSync(join(stage, file), bytes, { flag: 'wx' });
  await confirmFree(process.env, fetch, catalog.snapshot);
  await confirm(certificationVersion, receipt, fetch);
  const after = await verifyCI(process.env, fetch, undefined, { previous: before, budget });
  requireValid(JSON.stringify(before) === JSON.stringify(after) && git('rev-parse','--verify','HEAD') === commit,
    'Revisión o intento modificado durante la compilación');
  validate(process.env);
  const temporary = workspace === web ? '' : 'web/' + workspace.slice(web.length);
  requireValid(cleanCheckout(git('status','--porcelain=v1','-z','--untracked-files=normal'), temporary) &&
    git('rev-parse','HEAD^{tree}') === tree &&
    JSON.stringify(checkDeployment('develop',commit,tree,process.env)) === JSON.stringify(schema),
    'Esquema o árbol modificado durante la compilación');
  await waitRelease(commit,tree,fetch,undefined,true);
  if (catalog.routes.size) {
    const now = Date.now();
    deadline(freeConfig(process.env, now), now, catalog, process.env.CERT_NUEVA_PERMISO_SHA256);
  }
  renameSync(stage, out);
  console.log('Certificación verificada', id, files.size, JSON.stringify(after));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => {
    console.error('Certificación detenida:', error.message);
    process.exitCode = 1;
  });
}
