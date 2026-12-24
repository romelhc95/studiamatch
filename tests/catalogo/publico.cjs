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
  return Response.json(data.rows);
};
