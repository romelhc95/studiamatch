// Shared PostgREST boundary for Next and the private Pages build.
async function readRows(origin, key, table, fields, filter = '', transport) {
  const url = origin + '/rest/v1/' + table + '?select=' + fields + filter;
  const headers = { apikey: key, Prefer: 'count=exact' };
  let response, rows;
  try {
    response = transport
      ? await transport(url, { method: 'GET', headers, redirect: 'error', cache: 'no-store',
          credentials: 'omit', signal: AbortSignal.timeout(10000) })
      : await fetch(url, { headers, next: { revalidate: 3600 } });
    if (response.status !== 200 || (transport && (response.url !== url || response.redirected))) throw new Error();
    rows = await response.json();
  } catch {
    throw new Error('Error de lectura de ' + table);
  }
  const range = response.headers.get('content-range');
  if (!Array.isArray(rows) || (transport && rows.length > 1000) ||
      range !== (rows.length ? '0-' + (rows.length - 1) + '/' + rows.length : '*/0')) {
    throw new Error('Respuesta incompleta de ' + table);
  }
  const keys = fields.split(',');
  const ids = new Set();
  for (const row of rows) {
    if (!row || typeof row.id !== 'string' || !row.id.trim() || ids.has(row.id) ||
        Object.keys(row).length !== keys.length || keys.some(key => !Object.hasOwn(row, key))) {
      throw new Error('Registro inválido de ' + table);
    }
    ids.add(row.id);
  }
  return rows;
}

function readH2(origin, key, fields, transport) {
  return Promise.all([
    readRows(origin, key, 'courses_public_effective', fields, '&order=created_at.desc', transport),
    readRows(origin, key, 'institutions', 'id,name,slug', '', transport),
    readRows(origin, key, 'categories', 'id,name', '', transport),
  ]);
}

// The private validation/approval still covers the original 28 columns.
function displayCourse(row) {
  const copy = { ...row };
  delete copy.roi_months;
  return copy;
}

module.exports = { readRows, readH2, displayCourse };
