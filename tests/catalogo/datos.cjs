// Datos compartidos por Next y por el navegador.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const crypto = require('node:crypto');
const catalogo = fs.readFileSync(__dirname + '/catalogo.json');
assert.equal(crypto.createHash('sha256').update(catalogo).digest('hex'),
  '42156a96f6d84325eb716a77133c555ef9f3fb78b62b69105a51db416bd5f7b3');
const {courses, institution, category} = JSON.parse(catalogo);
const api = 'http://127.0.0.1:3210';
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
assert.equal(courses.length, 2);
for (const field of ['id', 'slug', 'name']) assert.equal(new Set(courses.map(c => c[field])).size, 2);
for (const c of courses) {
  assert.match(c.id, uuid);
  assert.equal(c.institution_id, institution.id);
  assert.equal(c.category_id, category.id);
}
const endpoints = ['/rest/v1/courses_public_effective', '/rest/v1/institutions', '/rest/v1/categories'];

function lookup(url) {
  if (url.origin !== api || !endpoints.includes(url.pathname)) return;
  const q = url.searchParams;
  if (!q.get('select') || new Set(q.keys()).size !== q.size) return;
  const keys = [...q.keys()].sort().join(',');
  const result = (kind, rows) => ({kind, rows});
  if (url.pathname.endsWith('/categories')) {
    if (keys === 'select' && q.get('select') === 'id,name') return result('categories', [category]);
    return;
  }
  if (url.pathname.endsWith('/institutions')) {
    if (keys === 'select' && ['id,name,slug', 'id,slug'].includes(q.get('select'))) {
      return result('institutions', [institution]);
    }
    if (keys === 'limit,select,slug' && q.get('limit') === '1' && q.get('select') === 'id,name,slug') {
      return result('institution-detail', q.get('slug') === 'eq.' + institution.slug ? [institution] : []);
    }
    return;
  }
  if (keys === 'select' && q.get('select') === 'id,institution_id,slug,url') return result('paths', courses);
  if (keys === 'order,select' && q.get('order') === 'created_at.desc') return result('catalog', courses);
  if (keys === 'id,select') {
    const match = /^in\.\(([^)]+)\)$/.exec(q.get('id'));
    if (!match) return;
    const ids = match[1].split(',');
    if (ids.length > 2 || new Set(ids).size !== ids.length || !ids.every(x => uuid.test(x))) return;
    return result('compare', courses.filter(c => ids.includes(c.id)));
  }
  if (q.get('institution_id') !== 'eq.' + institution.id) return;
  if (keys === 'institution_id,select,slug' ||
      (keys === 'institution_id,limit,select,slug' && q.get('limit') === '1')) {
    return result('detail', courses.filter(c => q.get('slug') === 'eq.' + c.slug));
  }
  if (keys === 'category_id,id,institution_id,limit,select' &&
      q.get('category_id') === 'eq.' + category.id && q.get('limit') === '3' &&
      courses.some(c => q.get('id') === 'neq.' + c.id)) {
    return result('related-excluding-self', courses.filter(c => q.get('id') !== 'neq.' + c.id));
  }
}

module.exports = {api, courses, institution, category, endpoints, lookup};
