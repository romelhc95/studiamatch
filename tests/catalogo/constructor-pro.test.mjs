import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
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
