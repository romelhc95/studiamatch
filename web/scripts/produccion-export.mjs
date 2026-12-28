import { displayCourse } from '../src/lib/catalog-h2.cjs';
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, readdirSync } from 'node:fs';
import { join, extname } from 'node:path';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const pages = ['index.html', '404.html', '404/index.html', '_not-found/index.html',
  'compare/index.html', 'courses/index.html', 'privacidad/index.html', 'terminos/index.html'];
const detail = ['index.html', 'index.txt', '__next._full.txt', '__next._tree.txt',
  '__next.courses.$d$institution.$d$slug.__PAGE__.txt'];

function check(value, reason) {
  if (!value) throw new Error('Export de producción rechazado: ' + reason);
}

export function inventory(folder) {
  check(lstatSync(folder).isDirectory(), 'directorio inválido');
  const files = new Map();
  for (const entry of readdirSync(folder, { recursive:true, withFileTypes:true })) {
    const path = join(entry.parentPath, entry.name);
    const name = path.slice(folder.length + 1);
    check(!entry.isSymbolicLink() && /^[A-Za-z0-9_./$\[\]-]+$/.test(name), 'ruta no admitida');
    if (entry.isDirectory()) continue;
    const stat = lstatSync(path);
    check(stat.isFile() && stat.nlink === 1 && stat.size > 0 && stat.size <= 25 * 1024 * 1024,
      'archivo no admitido');
    files.set(name, readFileSync(path));
  }
  check(files.size > 0 && files.size <= 20000, 'inventario incompleto');
  const manifest = [...files].map(([name, bytes]) => [name, hash(bytes)]).sort(([a],[b]) => a.localeCompare(b,'en'));
  return { files, manifest, sha256:hash(JSON.stringify(manifest)) };
}

function hydration(text) {
  const rows = text.split('\n').filter(line => line.includes('"initialCourses":'));
  check(rows.length === 1, 'hidratación de portada ambigua');
  const record = JSON.parse(rows[0].slice(rows[0].indexOf(':') + 1));
  const found = [];
  function visit(value) {
    if (!value || typeof value !== 'object') return;
    if (Object.hasOwn(value, 'initialCourses')) found.push(value.initialCourses);
    for (const child of Object.values(value)) visit(child);
  }
  visit(record);
  check(found.length === 1, 'hidratación de portada ambigua');
  return found[0];
}

function embedded(html) {
  return [...html.matchAll(/<script>self\.__next_f\.push\((\[1,".*?"\])\)<\/script>/gs)]
    .map(match => JSON.parse(match[1])[1]).join('');
}

function validateHome(files, catalog) {
  const html = files.get('index.html').toString();
  check(html.includes('<link rel="canonical" href="https://studiamatch.com/"/>'), 'portada ajena');
  for (const source of ['index.html', 'index.txt', '__next.__PAGE__.txt']) {
    const rows = hydration(source === 'index.html' ? embedded(html) : files.get(source).toString());
    // Only the segment payload omits undefined metrics instead of encoding "$undefined".
    const segment = source === '__next.__PAGE__.txt';
    check(Array.isArray(rows) && rows.length === catalog.courses.length &&
      new Set(rows.map(row => row.id)).size === rows.length, 'identidades de portada');
    for (const course of catalog.courses) {
      const row = rows.find(item => item.id === course.id);
      const center = catalog.institutions.find(item => item.id === course.institution_id);
      const area = catalog.categories.find(item => item.id === course.category_id);
      check(row && row.institution_name === center.name && row.institution_slug === center.slug &&
        (row.category === area?.name || (!area && row.category === '$undefined')) &&
        !Object.hasOwn(row, 'roi_months') && Object.entries(displayCourse(course)).every(([key,value]) => Object.is(row[key],value) ||
          (value === null && (row[key] === '$undefined' || (segment && !Object.hasOwn(row, key))) &&
            ['expected_monthly_salary','view_count','comparison_count'].includes(key))),
        'contenido de portada distinto del catálogo');
    }
  }
}

function validateDetail(files, route, course, center) {
  const html = files.get(route).toString();
  const data = [...html.matchAll(/<script type="application\/ld\+json">([^<]+)<\/script>/g)];
  check(data.length === 1, 'ficha sin datos estructurados únicos');
  const ld = JSON.parse(data[0][1]);
  const path = route.slice(0, -'index.html'.length);
  check(html.includes('<link rel="canonical" href="https://studiamatch.com/' + path + '"/>') &&
    ld['@type'] === 'Course' && ld.name === course.name && ld.url === course.url &&
    ld.provider?.name === center.name &&
    (course.price_pen > 0 ? ld.offers?.price === course.price_pen : !ld.offers), 'ficha discordante');
  const payload = files.get(path + 'index.txt').toString();
  check(payload.includes('"institutionSlug":"' + center.slug + '"') &&
    payload.includes('"courseSlug":"' + course.slug + '"') && embedded(html).includes('"courseSlug":"' + course.slug + '"'),
    'ruta hidratada discordante');
}

export function publicSnapshot(catalog) {
  return JSON.stringify({
    courses:catalog.courses.map(displayCourse), categories:catalog.categories,
    institutions:catalog.institutions.map(({id,name,slug}) => ({id,name,slug})),
  });
}

export function verifyExport(folder, catalog, release, buildId, profile) {
  const { files, sha256, manifest } = inventory(folder);
  const prefix = 'produccion-' + release.sha + '-';
  check(buildId.startsWith(prefix) && /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
    .test(buildId.slice(prefix.length)), 'versión de construcción');
  for (const name of ['_buildManifest.js', '_ssgManifest.js']) {
    check(files.has('_next/static/' + buildId + '/' + name), 'manifiesto de versión ausente');
  }
  const required = new Set(pages);
  const courseFiles = new Set(['courses/index.html','courses/index.txt','courses/__next._full.txt',
    'courses/__next._tree.txt','courses/__next.courses.__PAGE__.txt']);
  for (const course of catalog.courses) {
    const center = catalog.institutions.find(item => item.id === course.institution_id);
    const base = 'courses/' + center.slug + '/' + course.slug + '/';
    for (const file of detail) courseFiles.add(base + file);
    required.add(base + 'index.html');
  }
  const snapshot = publicSnapshot(catalog);
  const quoted = "'" + snapshot.replaceAll('\\','\\\\').replaceAll("'", "\\'") + "'";
  let bound = false;
  for (const [name, bytes] of files) {
    check(!name.split('/').some(part => ['admin','functions','_worker.js','_routes.json','_redirects'].includes(part)) &&
      ['.html','.txt','.js','.css','.ico','.otf','.woff2','.png','.svg'].includes(extname(name)), 'recurso inesperado');
    if (name.endsWith('.html')) check(required.delete(name), 'página inesperada');
    if (name.startsWith('courses/')) check(courseFiles.delete(name), 'ruta o derivado inesperado');
    if (name.startsWith('_next/static/produccion-')) check(name.startsWith('_next/static/' + buildId + '/'), 'versión mezclada');
    if (!/\.(html|txt|js|css|svg)$/.test(name)) continue;
    const text = bytes.toString('utf8');
    check(!/certificacion-ensayo-|h3-mock-build|127\.0\.0\.1:3210|Simulación · datos ficticios|Certificación · Free/.test(text),
      'marcador de otro perfil');
    check(!text.includes(profile.free.url) && !text.includes(profile.production.url) &&
      !/https:\/\/[a-z0-9]{20}\.supabase\.co|sb_publishable_[A-Za-z0-9_-]+/.test(text),
      'origen ajeno en el export');
    if (name.endsWith('.js')) check(!/"roi_months\\?"\s*:/.test(text), 'campo privado en instantánea');
    const paired = name.endsWith('.js') &&
      [quoted,JSON.stringify(snapshot)].some(literal => text.includes('JSON.parse(' + literal + ')'));
    if (text.includes('local-publishable-key')) {
      check(paired && !text.replaceAll('||"local-publishable-key"', '').includes('local-publishable-key'),
        'clave local en el export');
    }
    if (paired) bound = true;
    for (const retired of catalog.retired) {
      const route = retired.route.replace(/\/index\.html$/, '');
      check(!text.includes(retired.id) && !text.includes(route), 'rastro de ficha retirada');
    }
    for (const id of text.match(/produccion-[0-9a-f]{40}-[0-9a-f-]{36}/g) ?? []) {
      check(id === buildId, 'versión mezclada');
    }
    if (name.endsWith('.html') || (name.endsWith('.txt') && !name.startsWith('fonts/'))) {
      check(!text.includes('roi_months'), 'campo privado en HTML o hidratación');
      check(text.includes(buildId), 'versión ausente');
    }
    if (name.endsWith('index.txt')) {
      check(bytes.equals(files.get(name.replace(/index\.txt$/, '__next._full.txt'))), 'derivado discordante');
    }
  }
  check(!required.size && !courseFiles.size && files.has('index.txt') && files.has('__next.__PAGE__.txt'),
    'rutas incompletas');
  check(bound, 'instantánea aprobada ausente');
  validateHome(files, catalog);
  for (const course of catalog.courses) {
    const center = catalog.institutions.find(item => item.id === course.institution_id);
    validateDetail(files, 'courses/' + center.slug + '/' + course.slug + '/index.html', course, center);
  }
  return Object.freeze({ buildId, sha256, files:files.size, courses:release.courses, retired:release.retired, manifest });
}
