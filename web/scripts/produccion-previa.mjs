import { createHash } from 'node:crypto';

const digest = value => createHash('sha256').update(value, 'utf8').digest('hex');
const isHash = (value, length) => typeof value === 'string' && value.length === length && /^[a-f0-9]+$/.test(value);
const positive = value => Number.isSafeInteger(value) && value > 0;

function check(condition, reason) {
  if (!condition) throw new Error('Producción rechazada: ' + reason);
}

function shape(value, keys, reason) {
  check(value && typeof value === 'object' && !Array.isArray(value) &&
    [null, Object.prototype].includes(Object.getPrototypeOf(value)) &&
    Reflect.ownKeys(value).length === keys.length &&
    keys.every(key => Object.getOwnPropertyDescriptor(value, key)?.enumerable &&
      Object.hasOwn(Object.getOwnPropertyDescriptor(value, key), 'value')), reason);
}

function source(pair) {
  shape(pair, ['url', 'keySha256'], 'referencia de origen');
  check(typeof pair.url === 'string' && /^https:\/\/[a-z0-9]{20}\.supabase\.co$/.test(pair.url) &&
    isHash(pair.keySha256, 64), 'referencia de origen');
}

function verifyCI(profile, ci) {
  shape(ci, ['runCount', 'run', 'jobCount', 'job', 'migration'], 'evidencia CI');
  const { run, job, migration } = ci;
  shape(run, ['repository', 'headRepository', 'path', 'event', 'branch', 'sha', 'id',
    'attempt', 'status', 'conclusion'], 'ejecución CI');
  shape(job, ['name', 'runId', 'attempt', 'sha', 'id', 'status', 'conclusion'], 'job CI');
  shape(migration, ['name', 'runId', 'attempt', 'sha', 'id', 'status', 'conclusion'], 'job de migraciones');
  check(ci.runCount === 1 && ci.jobCount === 2 &&
    migration.name === 'migraciones-pro' && migration.runId === run.id && migration.attempt === run.attempt &&
    migration.sha === run.sha && positive(migration.id) && migration.id !== job.id &&
    migration.status === 'completed' && migration.conclusion === 'success' &&
    run.repository === profile.repository && run.headRepository === profile.repository &&
    run.path === '.github/workflows/catalogo.yml' && run.event === 'push' &&
    run.branch === 'main' && run.sha === profile.sha && run.id === profile.run &&
    run.attempt === profile.attempt && run.status === 'completed' && run.conclusion === 'success' &&
    job.name === 'catalogo-ci' && job.runId === run.id && job.attempt === run.attempt &&
    job.sha === run.sha && job.id === profile.job && job.status === 'completed' &&
    job.conclusion === 'success', 'CI sin aprobación del intento exacto');
}

function verifyEditorial(profile, grant, now) {
  const fields = ['approved', 'target', 'repository', 'branch', 'sha', 'tree', 'url',
    'keySha256', 'revision', 'catalogSha256', 'issuedAt', 'expiresAt'];
  shape(grant, fields, 'evidencia editorial');
  check(grant.approved === true && grant.target === 'produccion' &&
    grant.repository === profile.repository && grant.branch === 'main' &&
    grant.sha === profile.sha && grant.tree === profile.tree &&
    grant.url === profile.production.url && grant.keySha256 === profile.production.keySha256 &&
    positive(grant.revision) && isHash(grant.catalogSha256, 64) &&
    positive(grant.issuedAt) && positive(grant.expiresAt) &&
    grant.issuedAt <= now && now < grant.expiresAt &&
    digest(JSON.stringify(fields.map(field => grant[field]))) === profile.editorialSha256,
    'aprobación editorial ausente, vencida o discordante');
}

// Caller supplies independently verified references, an isolated input and epoch milliseconds.
// This checks consistency only. It neither collects evidence nor authorizes a deployment.
function validate(profile, input, now, anchor) {
  shape(profile, ['repository', 'sha', 'tree', 'production', 'free', 'run', 'attempt',
    'job', 'editorialSha256'], 'perfil independiente');
  check(positive(now) && positive(profile.repository) && positive(profile.run) &&
    positive(profile.attempt) && positive(profile.job) && isHash(profile.sha, 40) &&
    isHash(profile.tree, 40) && isHash(profile.editorialSha256, 64), 'perfil independiente');
  source(profile.production);
  source(profile.free);
  check(profile.production.url !== profile.free.url &&
    profile.production.keySha256 !== profile.free.keySha256, 'orígenes mezclados');

  const identity = [profile.repository, profile.sha, profile.tree,
    profile.production.url, profile.production.keySha256, profile.free.url, profile.free.keySha256,
    profile.run, profile.attempt, profile.job, profile.editorialSha256];
  check(digest(JSON.stringify(identity)) === anchor, 'perfil distinto del ancla independiente');

  shape(input, ['repository', 'branch', 'tree', 'env', 'ci', 'editorial'], 'entrada');
  const { env } = input;
  shape(env, ['NODE_ENV', 'STUDIAMATCH_BUILD_TARGET', 'STUDIAMATCH_BUILD_COMMIT',
    'NEXT_PUBLIC_SUPABASE_URL', 'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY'], 'variables de compilación');
  check(input.repository === profile.repository && input.branch === 'main' &&
    input.tree === profile.tree && env.NODE_ENV === 'production' &&
    env.STUDIAMATCH_BUILD_TARGET === 'produccion' && env.STUDIAMATCH_BUILD_COMMIT === profile.sha,
    'revisión o destino');
  const key = env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  check(env.NEXT_PUBLIC_SUPABASE_URL === profile.production.url &&
    typeof key === 'string' && /^sb_publishable_[A-Za-z0-9_-]{20,128}$/.test(key) &&
    digest(key) === profile.production.keySha256, 'origen o clave publicable');

  verifyCI(profile, input.ci);
  verifyEditorial(profile, input.editorial, now);
  return Object.freeze({ repository: profile.repository, branch: 'main', sha: profile.sha,
    tree: profile.tree, run: profile.run, attempt: profile.attempt, job: profile.job,
    editorialRevision: input.editorial.revision, catalogSha256: input.editorial.catalogSha256 });
}

const courseFields = ('id,institution_id,category_id,name,slug,url,price_pen,price_status,mode,duration,' +
  'description_long,syllabus,target_audience,requirements,certification,benefits,objectives,start_date,' +
  'start_date_text,course_type,brochure_url,expected_monthly_salary,seniority_level,roi_months,' +
  'view_count,comparison_count,created_at,updated_at').split(',');

const nonempty = value => typeof value === 'string' && value.trim().length > 0;
const slug = value => nonempty(value) && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value);

function index(rows, fields) {
  check(Array.isArray(rows), 'catálogo incompleto');
  const byId = new Map();
  for (const row of rows) {
    shape(row, fields, 'campos del catálogo');
    check(nonempty(row.id) && !byId.has(row.id), 'identidad ausente o repetida');
    for (const key of fields) {
      const value = row[key];
      check(value === null || typeof value === 'string' || typeof value === 'boolean' ||
        Number.isFinite(value), 'valor de catálogo inválido');
    }
    byId.set(row.id, row);
  }
  const canonical = [...byId.keys()].sort().map(id => fields.map(key => byId.get(id)[key]));
  return { byId, canonical };
}

function checkDate(date, zone, now) {
  check(nonempty(date) && /^\d{4}-\d\d-\d\d$/.test(date) &&
    Number.isFinite(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date &&
    nonempty(zone), 'fecha o zona institucional ausente');
  let parts;
  try {
    parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(now);
  } catch {
    throw new Error('Producción rechazada: zona institucional inválida');
  }
  const today = ['year', 'month', 'day'].map(key => parts.find(part => part.type === key).value).join('-');
  check(date >= today, 'fecha institucional vencida');
}

function checkCatalog(catalog, now, expected) {
  shape(catalog, ['complete', 'courses', 'institutions', 'categories', 'retired'], 'catálogo efectivo');
  check(catalog.complete === true, 'catálogo incompleto');
  const courses = index(catalog.courses, courseFields);
  const institutions = index(catalog.institutions, ['id', 'name', 'slug', 'zone']);
  const categories = index(catalog.categories, ['id', 'name']);
  const retired = index(catalog.retired, ['id', 'route']);
  const withdrawn = new Set();
  for (const item of retired.byId.values()) {
    check(nonempty(item.route) && !withdrawn.has(item.route), 'retiro inválido');
    withdrawn.add(item.route);
  }
  const routes = new Set();
  for (const course of courses.byId.values()) {
    const institution = institutions.byId.get(course.institution_id);
    const category = categories.byId.get(course.category_id);
    check(nonempty(course.name) && slug(course.slug) && nonempty(institution?.name) &&
      slug(institution.slug) && (course.category_id === null || nonempty(category?.name)), 'relación inválida');
    const route = 'courses/' + institution.slug + '/' + course.slug + '/index.html';
    check(!routes.has(route) && !retired.byId.has(course.id) && !withdrawn.has(route),
      'ruta duplicada o ficha retirada');
    routes.add(route);
    checkDate(course.start_date, institution.zone, now);
  }
  const actual = digest(JSON.stringify([courses.canonical, institutions.canonical,
    categories.canonical, retired.canonical]));
  check(actual === expected, 'huella del catálogo discordante');
  return Object.freeze({ courses: routes.size, retired: withdrawn.size });
}

export function createProductionGuard(anchor) {
  check(isHash(anchor, 64), 'ancla independiente ausente');
  function validateProduction(profile, input, now) {
    return validate(profile, input, now, anchor);
  }
  function validateFinal(profile, input, catalog, now) {
    const receipt = validateProduction(profile, input, now);
    const counts = checkCatalog(catalog, now, receipt.catalogSha256);
    return Object.freeze({ ...receipt, ...counts });
  }
  return Object.freeze({ validateProduction, validateFinal });
}
