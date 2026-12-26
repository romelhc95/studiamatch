import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = fileURLToPath(new URL('../', import.meta.url));
const repository = 'https://api.github.com/repos/romelhc95/studiamatch';
const repositoryId = 1510608913;
const workflow = '.github/workflows/catalogo.yml';
const fields = readFileSync(join(web, 'src/lib/supabase.ts'), 'utf8')
  .match(/export const COURSE_PUBLIC_FIELDS = '([^']+)'/)[1];
const fixture = readFileSync(join(web, '../tests/catalogo/catalogo.json'));
const headers = '/*\n  X-Robots-Tag: noindex, nofollow\n  Cache-Control: private, no-store\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n  Content-Security-Policy: connect-src \'self\'; form-action \'self\'; frame-ancestors \'none\'\n';
const sha = bytes => createHash('sha256').update(bytes).digest('hex');

function requireValid(ok, message) {
  if (!ok) throw new Error(message);
}

export function validate(env) {
  const commit = env.CF_PAGES_COMMIT_SHA;
  requireValid(env.CF_PAGES === '1' && env.CF_PAGES_BRANCH === 'develop' &&
    /^[0-9a-f]{40}$/.test(commit) &&
    /^https:\/\/(?:[0-9a-f]{8}\.)?studiamatch-certificacion-git\.pages\.dev$/.test(env.CF_PAGES_URL), 'Destino Pages inválido');
  requireValid(env.CERT_PERIMETRO === 'verificado' && env.CERTIFICACION_MODO === 'ensayo', 'Ensayo sin habilitar');
  for (const name of ['NODE_OPTIONS','NEXT_PUBLIC_SUPABASE_URL','NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
    'NEXT_PUBLIC_H3_MOCK_URL','NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD','NEXT_FONT_GOOGLE_MOCKED_RESPONSES',
    'NEXT_PUBLIC_CATALOGO_ENSAYO','CF_API_TOKEN','CF_ACCESS_CLIENT_ID','CF_ACCESS_CLIENT_SECRET','GITHUB_TOKEN']) {
    requireValid(!env[name], 'Configuración incompatible');
  }
  return commit;
}

async function get(send, url) {
  const response = await send(url, {
    headers: { Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
    redirect: 'error', cache: 'no-store', signal: AbortSignal.timeout(8000),
  });
  requireValid(response.status === 200 && !response.redirected && response.url === url &&
    !response.headers.has('link'), 'Lectura de GitHub incompleta o redirigida');
  return response.json();
}

async function head(send, commit) {
  const branch = await get(send, repository + '/branches/develop');
  requireValid(branch.name === 'develop' && branch.protected === true && branch.commit?.sha === commit,
    'HEAD obsoleto o sin protección');
}

export async function verifyCI(env, send, wait = () => new Promise(resolve => setTimeout(resolve, 20000))) {
  const commit = validate(env);
  await head(send, commit);
  for (let attempt = 0; attempt < 12; attempt++) {
    const listing = await get(send, repository + '/actions/workflows/catalogo.yml/runs?branch=develop&event=push&head_sha=' + commit + '&per_page=100');
    requireValid(Array.isArray(listing.workflow_runs) && listing.total_count === listing.workflow_runs.length &&
      listing.total_count <= 1, 'Ejecución ambigua');
    const run = listing.workflow_runs[0];
    if (run) {
      requireValid(run.repository?.id === repositoryId && run.head_repository?.id === repositoryId &&
        run.path === workflow && run.head_branch === 'develop' && run.event === 'push' && run.head_sha === commit &&
        Number.isSafeInteger(run.id) && run.id > 0 && Number.isSafeInteger(run.run_attempt) && run.run_attempt > 0,
        'Ejecución ajena');
      if (run.status === 'completed') {
        requireValid(run.conclusion === 'success', 'CI fallida');
        const url = repository + '/actions/runs/' + run.id + '/attempts/' + run.run_attempt + '/jobs?per_page=100';
        const result = await get(send, url);
        requireValid(result.total_count === 1 && result.jobs?.length === 1, 'Jobs incompletos o ambiguos');
        const job = result.jobs[0];
        requireValid(job.name === 'catalogo-ci' && job.run_id === run.id && job.run_attempt === run.run_attempt &&
          job.head_sha === commit && job.status === 'completed' && job.conclusion === 'success' &&
          Number.isSafeInteger(job.id) && job.id > 0, 'Job no aprobado');
        await head(send, commit);
        return { commit, run: run.id, attempt: run.run_attempt, job: job.id };
      }
      requireValid(['queued','in_progress','pending','requested','waiting'].includes(run.status)
        && run.conclusion === null, 'Estado de CI incierto');
    }
    if (attempt < 11) await wait();
  }
  throw new Error('Plazo de CI agotado');
}

export function demo() {
  requireValid(sha(fixture) === '42156a96f6d84325eb716a77133c555ef9f3fb78b62b69105a51db416bd5f7b3', 'Muestra modificada');
  const { courses, institution, category } = JSON.parse(fixture);
  const routes = new Map();
  for (const course of courses) {
    requireValid(course.institution_id === institution.id && course.category_id === category.id &&
      Object.keys(course).length === 28 && fields.split(',').every(field => Object.hasOwn(course, field)), 'Muestra inválida');
    routes.set('courses/' + institution.slug + '/' + course.slug + '/index.html', { course, institution, category });
  }
  requireValid(routes.size === 2, 'Muestra incompleta');
  return { routes };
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
    const safePath = file.replace(/^_next\/static\/chunks\/app\/courses\/\[institution\](?:\/\[slug\])?(?=\/|$)/, '_next/static/chunks/app/courses/route');
    requireValid(!entry.isSymbolicLink() && /^[a-zA-Z0-9_.$/-]+$/.test(safePath) &&
      !file.split('/').some(part => ['admin','functions','_worker.js','_routes.json','_redirects'].includes(part)), 'Ruta fuera del export');
    if (entry.isDirectory()) continue;
    requireValid(entry.isFile() && (file === '_headers' || types[extname(file)]), 'Recurso no permitido');
    const bytes = readFileSync(path);
    requireValid(bytes.length > 0 && bytes.length <= 25 * 1024 * 1024, 'Tamaño no admitido');
    if (['.js','.txt','.html'].includes(extname(file))) {
      requireValid(!/h3-mock-build|sb_publishable_[a-zA-Z0-9_-]{8,}|127\.0\.0\.1:3210|aqrldlmlszjtgpqiegaa\.supabase\.co/.test(bytes.toString()), 'Fuente externa o mock detectado');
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
  requireValid(home.includes('Simulación · datos ficticios') && home.includes('certificacion-ensayo-' + commit + '-') &&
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
async function main() {
  const commit = validate(process.env);
  const git = (...args) => execFileSync('git', args, { cwd: web, encoding: 'utf8' }).trim();
  requireValid(git('rev-parse','--verify','HEAD') === commit && !git('status','--porcelain'), 'Checkout discordante');
  const out = join(web, 'out');
  const stage = join(web, '.next/ensayo-verificado');
  requireValid(!existsSync(out) && !existsSync(join(web, '.next')), 'Restos de otra compilación');
  const catalog = demo();
  const before = await verifyCI(process.env, fetch);
  try {
    execFileSync(process.execPath, ['./node_modules/next/dist/bin/next', 'build', '--webpack'], {
      cwd: web, stdio: 'inherit', env: {
        PATH: process.env.PATH, HOME: process.env.HOME, NODE_ENV: 'production', NEXT_TELEMETRY_DISABLED: '1',
        NEXT_PUBLIC_CERTIFICACION: 'true', NEXT_PUBLIC_CATALOGO_ENSAYO: fixture.toString('utf8'),
        STUDIAMATCH_BUILD_TARGET: 'certificacion-ensayo', STUDIAMATCH_BUILD_COMMIT: commit,
      },
    });
  } finally {
    if (existsSync(out)) renameSync(out, stage);
  }
  const id = readFileSync(join(web, '.next/BUILD_ID'), 'utf8');
  requireValid(id.startsWith('certificacion-ensayo-' + commit + '-') && /^[a-f0-9-]{36}$/.test(id.slice(-36)), 'Build discordante');
  writeFileSync(join(stage, '_headers'), headers, { flag: 'wx' });
  const files = verifyExport(stage, catalog, commit);
  const after = await verifyCI(process.env, fetch);
  requireValid(JSON.stringify(before) === JSON.stringify(after) && git('rev-parse','--verify','HEAD') === commit,
    'Revisión o intento modificado durante la compilación');
  renameSync(stage, out);
  console.log('Ensayo verificado', id, files.size, JSON.stringify(after));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => {
    console.error('Certificación detenida:', error.message);
    process.exitCode = 1;
  });
}
