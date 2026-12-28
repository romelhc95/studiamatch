import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { publicSnapshot, verifyExport } from '../../web/scripts/produccion-export.mjs';
import { buildPro } from '../../web/scripts/constructor-pro.mjs';
import nextConfig from '../../web/next.config.js';

const sha = value => createHash('sha256').update(value).digest('hex');

test('main rechaza entradas de ensayo y orígenes sin pin independiente antes de leer', async t => {
  const fetch = t.mock.method(globalThis,'fetch',() => assert.fail('Lectura externa'));
  const free = 'https://aqrldlmlszjtgpqiegaa.supabase.co';
  const url = 'https://pppppppppppppppppppp.supabase.co';
  const key = 'sb_publishable_' + 'x'.repeat(32);
  const input = { env:{ NEXT_PUBLIC_SUPABASE_URL:url, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY:key } };
  const options = { input, profile:{production:{url,keySha256:sha(key)}}, recheck:() => assert.fail('Recotejo') };
  for (const extra of [{send:fetch},{build:()=>{}},{clock:Date.now},{snapshot:'{}'},{catalog:{}},{pins:{}}]) {
    await assert.rejects(buildPro({...options,...extra}),/Entrada de producción incompatible/);
  }
  for (const origin of [free,url,'http://127.0.0.1:3210']) {
    await assert.rejects(buildPro({...options,profile:{production:{url:origin,keySha256:sha(key)}}}),
      /Origen Pro discordante/);
  }
  assert.equal(fetch.mock.callCount(),0);
});

test('Next exige selección sellada, sin ambiente de proveedor ni dobles en despliegue', async () => {
  const saved = process.env;
  const base = { NODE_ENV:'production', STUDIAMATCH_BUILD_TARGET:'produccion', STUDIAMATCH_BUILD_COMMIT:'a'.repeat(40) };
  try {
    for (const change of [
      {}, { NEXT_PUBLIC_CATALOGO_PRO:'{}' }, { NEXT_PUBLIC_CATALOGO_PRO:'{}', STUDIAMATCH_SNAPSHOT_SHA256:sha('{}') },
      { NEXT_PUBLIC_CATALOGO_FREE:'{}' }, { NEXT_PUBLIC_CATALOGO_ENSAYO:'{}' },
      { NEXT_PUBLIC_SUPABASE_URL:'https://pppppppppppppppppppp.supabase.co' },
      { NEXT_PUBLIC_H3_MOCK_URL:'http://127.0.0.1:3210',NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD:'true' },
      { CF_PAGES:'1',STUDIAMATCH_BUILD_TARGET:'local' },
    ]) {
      process.env = {...base,...change};
      await assert.rejects(nextConfig.generateBuildId());
    }
    const raw = JSON.stringify({ courses:[], institutions:[], categories:[] });
    process.env = {...base,NEXT_PUBLIC_CATALOGO_PRO:raw,STUDIAMATCH_SNAPSHOT_SHA256:sha(raw)};
    await assert.rejects(nextConfig.generateBuildId());
  } finally {
    process.env = saved;
  }
});

test('Pro conserva los 28 campos privados y rechaza ROI incluso nulo en HTML e hidratación', t => {
  const { courses, institution, category } = JSON.parse(readFileSync(new URL('catalogo.json', import.meta.url)));
  const course = { ...courses[0], expected_monthly_salary:null, view_count:null };
  const catalog = { courses:[course], institutions:[institution], categories:[category], retired:[] };
  const before = structuredClone(catalog);
  const snapshot = publicSnapshot(catalog);
  const row = JSON.parse(snapshot).courses[0];
  assert.deepEqual(catalog, before);
  assert.equal(Object.keys(course).length, 28);
  assert.equal(Object.keys(row).length, 27);
  assert.equal(Object.hasOwn(row, 'roi_months'), false);
  assert.equal(publicSnapshot({ ...catalog, courses:[{ ...course, roi_months:null }] }), snapshot);

  const folder = mkdtempSync(join(tmpdir(), 'ca6-'));
  t.after(() => rmSync(folder, { recursive:true, force:true }));
  const release = { sha:'a'.repeat(40), courses:1, retired:0 };
  const id = 'produccion-' + release.sha + '-12345678-1234-4123-8123-123456789abc';
  const profile = { free:{ url:'https://free.invalid' }, production:{ url:'https://pro.invalid' } };
  const verify = () => verifyExport(folder, catalog, release, id, profile);
  const put = (name, content = '') => {
    const path = join(folder, name);
    mkdirSync(dirname(path), { recursive:true });
    writeFileSync(path, id + '\n' + content);
  };
  const push = data => '<script>self.__next_f.push(' + JSON.stringify([1,data]) + ')</script>';
  const canonical = path => '<link rel="canonical" href="https://studiamatch.com/' + path + '"/>';
  for (const name of ['_buildManifest.js', '_ssgManifest.js']) put('_next/static/' + id + '/' + name);
  put('app.js', 'JSON.parse(' + JSON.stringify(snapshot) + ')');
  for (const page of ['compare','courses','terminos','privacidad','404','_not-found']) put(page + '/index.html');
  put('404.html');
  const detail = 'courses/' + institution.slug + '/' + course.slug + '/';
  const params = JSON.stringify({ institutionSlug:institution.slug, courseSlug:course.slug });
  const ld = { '@type':'Course', name:course.name, url:course.url, provider:{name:institution.name}, offers:{price:course.price_pen} };
  put(detail + 'index.html', canonical(detail) + push(params) +
    '<script type="application/ld+json">' + JSON.stringify(ld) + '</script>');
  for (const base of ['courses/',detail]) {
    const payload = base === detail ? params : '';
    for (const file of ['index.txt','__next._full.txt','__next._tree.txt',
      base === detail ? '__next.courses.$d$institution.$d$slug.__PAGE__.txt' : '__next.courses.__PAGE__.txt']) put(base + file, payload);
  }
  const data = extra => '1:' + JSON.stringify({ initialCourses:[{ ...row, institution_name:institution.name,
    institution_slug:institution.slug, category:category.name, ...extra }] });
  const home = extra => put('index.html', canonical('') + push(data(extra)));
  home({});
  for (const file of ['index.txt','__next._full.txt','__next.__PAGE__.txt']) put(file, data({}));
  assert.equal(verify().courses, 1);
  const segment = extra => put('__next.__PAGE__.txt', data(extra));
  segment({ expected_monthly_salary:undefined, view_count:undefined });
  assert.equal(verify().courses, 1);
  for (const extra of [{ comparison_count:undefined }, { brochure_url:undefined }, { view_count:0 }]) {
    segment(extra);
    assert.throws(verify, /contenido de portada/);
  }
  segment({});
  home({ view_count:undefined });
  assert.throws(verify, /contenido de portada/);
  home({ roi_months:null });
  assert.throws(verify, /campo privado/);
  home({});
  segment({ roi_months:null });
  assert.throws(verify, /campo privado/);
  segment({});
  put('extra.js', 'JSON.parse(' + JSON.stringify(JSON.stringify({ roi_months:null })) + ')');
  assert.throws(verify, /campo privado/);
  put('extra.js');
  segment({ name:'Otra ficha' });
  assert.throws(verify, /contenido de portada/);
});
