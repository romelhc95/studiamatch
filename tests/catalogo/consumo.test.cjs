'use strict';
const assert = require('node:assert/strict');
const { test } = require('node:test');
const fs = require('node:fs');
const ts = require('../../web/node_modules/typescript');
const { renderToStaticMarkup } = require('../../web/node_modules/react-dom/server');
const { api, courses, institution, lookup } = require('./datos.cjs');

process.env.NEXT_PUBLIC_SUPABASE_URL = api;
process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_test';
delete process.env.NEXT_PUBLIC_H3_MOCK_URL;
require.extensions['.ts'] = (module, file) => {
  const source = fs.readFileSync(file, 'utf8');
  if (file.endsWith('/app/page.tsx')) {
    const load = module.require.bind(module);
    module.require = name => {
      if (name === '@/lib/catalog-export') return load('../lib/catalog-export.ts');
      if (name === './HomeContent') return { default: props => JSON.stringify(props.initialCourses) };
      return load(name);
    };
  }
  module._compile(ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS,
      jsx: ts.JsxEmit.ReactJSX },
  }).outputText, file);
};
require.extensions['.tsx'] = require.extensions['.ts'];
const { loadCatalog, loadCourseDetail } = require('../../web/src/lib/catalog-export.ts');
const { default: Home } = require('../../web/src/app/page.tsx');

test('el catálogo de servidor no crea un cliente Realtime', () => {
  assert.equal(require('../../web/src/lib/supabase.ts').supabaseBrowserClient, null);
});

function fixture(change = () => {}) {
  globalThis.fetch = async (url, options) => {
    assert.equal(options.headers.Prefer, 'count=exact');
    const data = lookup(new URL(url));
    assert.ok(data);
    const rows = structuredClone(data.rows);
    const response = { status: 200, rows, range: rows.length ? `0-${rows.length - 1}/${rows.length}` : '*/0' };
    change(data.kind, response);
    return Response.json(response.rows, {
      status: response.status, headers: response.range ? { 'Content-Range': response.range } : {},
    });
  };
}

test('dos cursos, dos rutas y detalles coherentes con la portada', async () => {
  fixture();
  const html = renderToStaticMarkup(await Home());
  assert.ok(courses.every(course => html.includes(course.id)));
  const list = await loadCatalog();
  assert.deepEqual(list.map(x => x.display.id), courses.map(x => x.id));
  assert.deepEqual(list.map(x => x.route), courses.map(c => ({ institution: institution.slug, slug: c.slug })));
  for (const item of list) {
    const detail = await loadCourseDetail(item.route.institution, item.route.slug);
    assert.equal(detail.id, item.display.id);
    assert.equal(detail.institutions.name, institution.name);
  }
});

test('la portada rechaza claves adicionales antes de emitir HTML', async () => {
  fixture((kind, r) => {
    if (kind === 'catalog') r.rows[0].internal_note = 'CA2_INTERNAL_SENTINEL';
  });
  let html;
  await assert.rejects(async () => { html = renderToStaticMarkup(await Home()); }, /Registro inválido/);
  assert.equal(html, undefined);
});

test('vacío confirmado sin ruta ficticia', async () => {
  fixture((kind, r) => {
    if (kind === 'catalog') Object.assign(r, { rows: [], range: '*/0' });
  });
  assert.deepEqual(await loadCatalog(), []);
  await assert.rejects(loadCourseDetail('pucp', 'estudios-generales'), /Ficha ausente/);
});

for (const status of [200, 206]) {
  test('rechaza una fila de dos con HTTP ' + status, async () => {
    fixture((kind, r) => {
      if (kind === 'catalog') Object.assign(r, { status, rows: [r.rows[0]], range: '0-0/2' });
    });
    await assert.rejects(loadCatalog(), status === 200 ? /incompleta/ : /Error de lectura/);
  });
}

for (const kind of ['catalog', 'institutions', 'categories', 'detail']) {
  test('rechaza campo interno antes de renderizar ' + kind, async () => {
    fixture((name, r) => {
      if (name === kind) r.rows[0].internal_note = 'CA2_INTERNAL_SENTINEL';
    });
    const pending = kind === 'detail'
      ? loadCourseDetail(institution.slug, courses[0].slug) : loadCatalog();
    await assert.rejects(pending, error =>
      /Registro inválido/.test(error.message) && !error.message.includes('CA2_INTERNAL_SENTINEL'));
  });
}

for (const [label, change] of [
  ['fallo de origen', () => { throw new Error('privado'); }],
  ['HTTP 500', r => { r.status = 500; }],
  ['HTTP 206', r => { r.status = 206; }],
  ['total ausente', r => { r.range = ''; }],
  ['total desconocido', r => { r.range = '0-1/*'; }],
  ['total incompleto', r => { r.range = '0-1/3'; }],
  ['cuerpo truncado', r => { r.rows.pop(); }],
  ['rango desplazado', r => { r.range = '1-2/3'; }],
  ['vacío sin confirmar', r => { r.rows = []; }],
  ['objeto en vez de lista', r => { r.rows = {}; }],
  ['campo ausente', r => { delete r.rows[0].syllabus; }],
  ['id repetido', r => { r.rows[1].id = r.rows[0].id; }],
  ['ruta repetida', r => { r.rows[1].slug = r.rows[0].slug; }],
  ['slug ausente', r => { r.rows[0].slug = ''; }],
  ['institución ausente', r => { r.rows[0].institution_id = 'desconocida'; }],
]) {
  test('rechaza listado: ' + label, async () => {
    fixture((kind, r) => { if (kind === 'catalog') change(r); });
    await assert.rejects(loadCatalog(), error => !error.message.includes('privado'));
  });
}

for (const kind of ['institutions', 'categories']) {
  test('rechaza ' + kind + ' incompletas', async () => {
    fixture((name, r) => { if (name === kind) r.range = '0-0/2'; });
    await assert.rejects(loadCatalog(), /incompleta/);
  });
}

for (const [label, change] of [
  ['HTTP 503', r => { r.status = 503; }],
  ['dos coincidencias', r => { r.range = '0-0/2'; }],
  ['sin coincidencia', r => { r.rows = []; r.range = '*/0'; }],
  ['sustitución de id', r => { r.rows[0].id = courses[1].id; }],
  ['slug distinto', r => { r.rows[0].slug = courses[1].slug; }],
  ['institución distinta', r => { r.rows[0].institution_id = 'otra'; }],
  ['cambio de valor', r => { r.rows[0].duration = '1 mes'; }],
  ['campo ausente', r => { delete r.rows[0].price_pen; }],
]) {
  test('rechaza ficha: ' + label, async () => {
    fixture((kind, r) => { if (kind === 'detail') change(r); });
    await assert.rejects(loadCourseDetail(institution.slug, courses[0].slug));
  });
}
