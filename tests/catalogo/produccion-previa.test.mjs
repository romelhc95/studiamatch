import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { createProductionGuard } from '../../web/scripts/produccion-previa.mjs';

const { validateProduction, validateFinal } = createProductionGuard('8d50056104b20a4701e06d19754a07bd978b0aa4e53b6de18f0cb82c57aa39bf');
const fields = readFileSync(new URL('../../web/src/lib/supabase.ts', import.meta.url), 'utf8')
  .match(/COURSE_PUBLIC_FIELDS = '([^']+)'/)[1].split(',');
const row = (id, slug, category_id) => ({
  ...Object.fromEntries(fields.map(key => [key, null])),
  id, institution_id: 'i', category_id, name: 'Programa ' + id, slug,
  url: 'https://curso.invalid/' + id, start_date: '2027-01-15', price_pen: 200,
});
const catalog = {
  complete: true, courses: [row('a', 'programa-a', 'x'), row('b', 'programa-b', 'y')],
  institutions: [{ id: 'i', name: 'Centro', slug: 'centro', zone: 'America/Lima' }],
  categories: [{ id: 'x', name: 'Datos' }, { id: 'y', name: 'Diseño' }],
  retired: [{ id: 'anterior', route: 'courses/centro/retirado/index.html' }],
};
const now = 1800000000000;
const key = 'sb_publishable_fictional_pro_example_only';
const other = 'sb_publishable_fictional_free_example_only';
const profile = {
  repository: 123, sha: 'a'.repeat(40), tree: 'b'.repeat(40),
  production: { url: 'https://pppppppppppppppppppp.supabase.co', keySha256: 'b42a6365e5ef66c7dacfe3817f05cae73e8336c4af2ab9b2c1885a4978e4cfab' },
  free: { url: 'https://ffffffffffffffffffff.supabase.co', keySha256: '8deea2ede47c70635220711c7576d1a8f7dd45d415ce6688c3d88fc8dd3ea86b' },
  run: 12, attempt: 3, job: 45, editorialSha256: '37660ffa3bacc48ed4560973a3bb7899c6ad8e929f01fc7edfd1e76284de6df0',
};
const input = {
  repository: 123, branch: 'main', tree: 'b'.repeat(40),
  env: {
    NODE_ENV: 'production', STUDIAMATCH_BUILD_TARGET: 'produccion', STUDIAMATCH_BUILD_COMMIT: 'a'.repeat(40),
    NEXT_PUBLIC_SUPABASE_URL: 'https://pppppppppppppppppppp.supabase.co', NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: key,
  },
  ci: {
    runCount: 1, jobCount: 2,
    run: { repository: 123, headRepository: 123, path: '.github/workflows/catalogo.yml', event: 'push',
      branch: 'main', sha: 'a'.repeat(40), id: 12, attempt: 3, status: 'completed', conclusion: 'success' },
    migration: { name: 'migraciones-pro', runId: 12, attempt: 3, sha: 'a'.repeat(40), id: 46,
      status: 'completed', conclusion: 'success' },
    job: { name: 'catalogo-ci', runId: 12, attempt: 3, sha: 'a'.repeat(40), id: 45,
      status: 'completed', conclusion: 'success' },
  },
  editorial: {
    approved: true, target: 'produccion', repository: 123, branch: 'main', sha: 'a'.repeat(40), tree: 'b'.repeat(40),
    url: 'https://pppppppppppppppppppp.supabase.co', keySha256: 'b42a6365e5ef66c7dacfe3817f05cae73e8336c4af2ab9b2c1885a4978e4cfab', revision: 7,
    catalogSha256: '7a8b1f210f1fbbe2cd9916626a41d11e08cefb3868e1959a09286cd859b7c947', issuedAt: 1799999999000, expiresAt: 1800086400000,
  },
};

function rejects(change, reference = profile, clock = now) {
  assert.throws(() => validateProduction(reference, change, clock), /^Error: Producción rechazada:/);
}

test('acepta únicamente la combinación fijada y devuelve evidencia sin la clave', () => {
  const before = structuredClone([profile, input]);
  const receipt = validateProduction(profile, input, now);
  assert.deepEqual(receipt, {
    repository: 123, branch: 'main', sha: profile.sha, tree: profile.tree, run: 12, attempt: 3, job: 45,
    editorialRevision: 7, catalogSha256: '7a8b1f210f1fbbe2cd9916626a41d11e08cefb3868e1959a09286cd859b7c947',
  });
  assert.ok(Object.isFrozen(receipt));
  assert.ok(!JSON.stringify(receipt).includes(key));
  assert.deepEqual([profile, input], before);
  assert.deepEqual(validateProduction(profile, input, now), receipt);
});

test('matriz 72 de CI/CD: solo producción con par correcto y sin banderas ni instantáneas', () => {
  let accepted = 0;
  let denied = 0;
  for (const target of ['produccion', 'certificacion']) {
    for (const origin of ['esperado', 'intercambiado', 'ausente']) {
      const pro = (origin === 'esperado') === (target === 'produccion');
      for (const flag of [undefined, 'false', 'true']) {
        for (const mode of ['ninguno', 'free', 'ensayo', 'ambos']) {
          const env = { ...input.env, STUDIAMATCH_BUILD_TARGET: target };
          if (origin === 'ausente') {
            delete env.NEXT_PUBLIC_SUPABASE_URL;
            delete env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
          } else {
            env.NEXT_PUBLIC_SUPABASE_URL = pro ? profile.production.url : profile.free.url;
            env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = pro ? key : other;
          }
          if (flag !== undefined) env.NEXT_PUBLIC_CERTIFICACION = flag;
          if (['free', 'ambos'].includes(mode)) env.NEXT_PUBLIC_CATALOGO_FREE = '{}';
          if (['ensayo', 'ambos'].includes(mode)) env.NEXT_PUBLIC_CATALOGO_ENSAYO = '{}';
          if (target === 'produccion' && origin === 'esperado' && !flag && mode === 'ninguno') {
            validateProduction(profile, { ...input, env }, now);
            accepted++;
          } else {
            rejects({ ...input, env });
            denied++;
          }
        }
      }
    }
  }
  assert.deepEqual({ accepted, denied }, { accepted: 1, denied: 71 });
});

test('pares incompletos, cruzados, privados y origen local o no canónico', () => {
  for (const [url, value] of [
    [undefined, key], [profile.production.url, undefined], [profile.production.url, other],
    [profile.free.url, key], [profile.production.url, 'sb_secret_fake'], [profile.production.url, 'sb_publishable_test'],
    ['http://localhost:3210', key], [profile.production.url + '/', key], [profile.production.url + '?test', key],
  ]) {
    rejects({ ...input, env: { ...input.env, NEXT_PUBLIC_SUPABASE_URL: url, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: value } });
  }
  rejects(input, { ...profile, production: profile.free });
  rejects(input, { ...profile, free: { ...profile.free, keySha256: profile.production.keySha256 } });
  rejects(input, { ...profile, production: { ...profile.production, url: 'https://127.0.0.1' } });
  rejects(input, { ...profile, production: { ...profile.production, keySha256: '0'.repeat(64) } });
});

test('solo variables permitidas, incluso si el indicador es vacío, falso o una precarga', () => {
  for (const [field, value] of [
    ['NODE_OPTIONS', '--require=mock.cjs'], ['NODE_OPTIONS', '--import=mock.mjs'],
    ['NODE_OPTIONS', '--experimental-loader=mock.mjs'], ['NODE_OPTIONS', ''],
    ['NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD', 'false'], ['NEXT_PUBLIC_H3_MOCK_URL', 'http://localhost'],
    ['NEXT_FONT_GOOGLE_MOCKED_RESPONSES', 'fuentes.cjs'], ['CF_PAGES_BRANCH', 'develop'],
    ['CERT_FREE_URL', profile.free.url], ['CERTIFICACION_MODO', 'free'], ['CI', 'true'],
    ['GITHUB_TOKEN', 'ficticio'], ['NODE_PATH', '/fixture'], ['NODE_ENV', 'development'],
  ]) rejects({ ...input, env: { ...input.env, [field]: value } });
  rejects({ ...input, env: Object.create(input.env) });
  rejects({ ...input, env: Object.defineProperty({ ...input.env }, 'NODE_OPTIONS', { value: 'mock' }) });
  rejects({ ...input, env: { ...input.env, get NODE_ENV() { assert.fail('lectura indebida'); } } });
});

test('rama, repositorio, SHA, árbol y la única ejecución aprobada del intento actual', () => {
  for (const change of [{ branch: 'develop' }, { repository: 124 }, { tree: 'c'.repeat(40) }])
    rejects({ ...input, ...change });
  for (const sha of ['abc', 'b'.repeat(40), 'a'.repeat(40) + '\n'])
    rejects({ ...input, env: { ...input.env, STUDIAMATCH_BUILD_COMMIT: sha } });
  for (const change of [{ runCount: 0 }, { jobCount: 1 }, { migration:null }, { run: null }, { job: null }])
    rejects({ ...input, ci: { ...input.ci, ...change } });
  for (const change of [
    { repository: 124 }, { headRepository: 124 }, { event: 'pull_request' }, { branch: 'develop' },
    { path: 'other.yml' }, { sha: 'c'.repeat(40) }, { attempt: 2 }, { id: 44 },
    { status: 'queued' }, { conclusion: 'failure' },
  ]) rejects({ ...input, ci: { ...input.ci, run: { ...input.ci.run, ...change } } });
  for (const change of [
    { name: 'otro' }, { runId: 20 }, { id: 999 }, { attempt: 2 }, { sha: 'd'.repeat(40) },
    { status: 'in_progress' }, { conclusion: 'cancelled' },
  ]) rejects({ ...input, ci: { ...input.ci, job: { ...input.ci.job, ...change } } });
  rejects(input, { ...profile, attempt: 4 });
  rejects(input, { ...profile, tree: 'f'.repeat(40) });
  rejects(input, { ...profile, sha: 'abc' });
});

test('evidencia editorial independiente, completa y vigente en el instante de validación', () => {
  rejects({ ...input, editorial: null });
  rejects({ ...input, editorial: {} });
  rejects(input, { ...profile, editorialSha256: '1'.repeat(64) });
  for (const change of [
    { approved: false }, { target: 'certificacion' }, { repository: 124 }, { branch: 'develop' },
    { sha: 'd'.repeat(40) }, { tree: 'd'.repeat(40) }, { url: profile.free.url },
    { keySha256: profile.free.keySha256 }, { revision: 8 }, { catalogSha256: 'd'.repeat(64) },
    { issuedAt: now + 1 }, { expiresAt: now + 2 },
  ]) rejects({ ...input, editorial: { ...input.editorial, ...change } });
  for (const instant of [input.editorial.issuedAt - 1, input.editorial.expiresAt, NaN, 0])
    rejects(input, profile, instant);
  validateProduction(profile, input, input.editorial.issuedAt);
  validateProduction(profile, input, input.editorial.expiresAt - 1);
});

test('el ancla externa impide invertir perfil, entrada y autorización en bloque', () => {
  const changed = { ...profile, production: profile.free, free: profile.production, editorialSha256: 'c50f450a9d42e9aef051b4050a9ee6ae4a0815f2cbd26912c35f4e69a0e74abf' };
  const swapped = { ...input, env: { ...input.env, NEXT_PUBLIC_SUPABASE_URL: profile.free.url,
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: other }, editorial: { ...input.editorial,
    url: profile.free.url, keySha256: profile.free.keySha256 } };
  assert.throws(() => validateProduction(changed, swapped, now), /ancla independiente/);
  assert.throws(() => validateFinal(changed, swapped, catalog, now), /ancla independiente/);
  assert.throws(() => createProductionGuard(), /ancla independiente/);
  rejects(input, { ...profile, repository: 456 });
  rejects(input, { ...profile, free: { ...profile.free, url: 'https://zzzzzzzzzzzzzzzzzzzz.supabase.co' } });
  rejects(input, { ...profile, free: { ...profile.free, keySha256: 'f'.repeat(64) } });
});

test('cotejo final con los 28 campos H2, relaciones, rutas y retiros', () => {
  const before = structuredClone(catalog);
  const expected = validateFinal(profile, input, catalog, now);
  assert.deepEqual(expected, { ...validateProduction(profile, input, now), courses: 2, retired: 1 });
  const reordered = { ...catalog, courses: [...catalog.courses].reverse(), categories: [...catalog.categories].reverse() };
  assert.deepEqual(validateFinal(profile, input, reordered, now), expected);
  assert.deepEqual(catalog, before);
  assert.equal(fields.length, 28);
  const reject = change => assert.throws(() => validateFinal(profile, input, { ...catalog, ...change }, now));
  for (const field of fields) {
    const row = { ...catalog.courses[0] };
    delete row[field];
    reject({ courses: [row, catalog.courses[1]] });
  }
  for (const change of [
    { complete: false }, { courses: [] }, { courses: [catalog.courses[0]] },
    { courses: [catalog.courses[0], catalog.courses[0]] },
    { institutions: [] }, { categories: [] }, { retired: [] },
    { institutions: [{ ...catalog.institutions[0], name: 'Cambio' }] },
    { categories: [{ ...catalog.categories[0], name: 'Otra' }, catalog.categories[1]] },
  ]) reject(change);
  for (const change of [
    { price_pen: 0 }, { slug: 'otro' }, { slug: catalog.courses[1].slug },
    { category_id: 'ajena' }, { institution_id: 'ajena' }, { is_mock_data: false },
    { start_date: '2027-02-30' }, { start_date: null }, { start_date: '5 de enero' },
    { updated_at: '2027-01-15T05:00:00Z' },
  ]) reject({ courses: [{ ...catalog.courses[0], ...change }, catalog.courses[1]] });
  for (const retired of [
    { id: catalog.courses[0].id, route: 'courses/otro/otro/index.html' },
    { id: 'otro', route: 'courses/centro/programa-a/index.html' },
  ]) assert.throws(() => validateFinal(profile, input, { ...catalog, retired: [retired] }, now), /retirada/);
  assert.throws(() => validateFinal(profile, input, undefined, now), /catálogo efectivo/);
});

test('el cierre comprueba de nuevo CI, decisión y vencimiento local exacto', () => {
  const midnight = Date.parse('2027-01-16T05:00:00Z');
  validateFinal(profile, input, catalog, midnight - 1);
  assert.throws(() => validateFinal(profile, input, catalog, midnight), /institucional vencida/);
  assert.throws(() => validateFinal(profile, input, catalog, input.editorial.expiresAt), /editorial/);
  assert.throws(() => validateFinal(profile, { ...input, ci: { ...input.ci, jobCount: 0 } }, catalog, now), /CI/);
  assert.throws(() => validateFinal(profile, { ...input, editorial: null }, catalog, now), /editorial/);
  for (const zone of ['', 'Invalida/Local']) {
    const institutions = [{ ...catalog.institutions[0], zone }];
    assert.throws(() => validateFinal(profile, input, { ...catalog, institutions }, now), /zona/);
  }
});

test('vacío legítimo únicamente con evidencia editorial propia y vigente', () => {
  const empty = { ...catalog, courses: [], institutions: [], categories: [] };
  const pinned = createProductionGuard('2ec43233b254aae85dab162887fcb536896ba777357a43cdd84f483e3a36235a');
  const reference = { ...profile, editorialSha256: 'bbd8b348c81d0809f244c28c98a926970149faaeb82d792d02ea839b904783f9' };
  const approval = { ...input, editorial: { ...input.editorial, catalogSha256: 'a32dcad4855b7b4604bf8890eed837d486b8b7bd787609005bb8be69434ee777' } };
  assert.equal(pinned.validateFinal(reference, approval, empty, now).courses, 0);
  assert.throws(() => pinned.validateFinal(reference, approval, empty, input.editorial.expiresAt), /editorial/);
  assert.throws(() => validateFinal(profile, input, empty, now), /huella/);
});

test('Pro exige el control de migraciones del intento exacto', () => {
  for (const change of [{name:'migraciones-free'}, {id:45}, {sha:'d'.repeat(40)},
    {runId:11}, {attempt:4}, {status:'in_progress'}, {conclusion:'failure'}]) {
    rejects({...input, ci:{...input.ci, migration:{...input.ci.migration,...change}}});
  }
});
