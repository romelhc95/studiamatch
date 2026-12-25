'use strict';
const { lookup } = require('./datos.cjs');

globalThis.fetch = async function fixtureFetch(input, options) {
  const url = new URL(typeof input === 'string' || input instanceof URL ? input : input.url);
  const method = options?.method ?? input?.method ?? 'GET';
  const data = method === 'GET' && lookup(url);
  if (!data) {
    console.error('fixture: solicitud no prevista');
    throw new Error('Solicitud fuera de la prueba');
  }
  console.log('fixture: ' + url.pathname);
  if (data.kind === 'catalog' && process.env.CA2_ESCENARIO) {
    const scenario = process.env.CA2_ESCENARIO;
    console.log('fixture: CA2 ' + scenario);
    if (scenario === 'vacio') return Response.json([], { headers: { 'Content-Range': '*/0' } });
    if (scenario === 'origen') throw new Error('Origen sintético no disponible');
    if (scenario === 'recorte') {
      return Response.json(data.rows.slice(0, 1), { headers: { 'Content-Range': '0-0/2' } });
    }
    if (scenario !== 'valido') throw new Error('Escenario desconocido');
  }
  const total = data.rows.length;
  return Response.json(data.rows, {
    headers: { 'Content-Range': total ? `0-${total - 1}/${total}` : '*/0' }
  });
};
