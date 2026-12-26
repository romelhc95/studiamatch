import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { validate, verifyCI, demo } from '../../web/scripts/certificacion.mjs';
import nextConfig from '../../web/next.config.js';

const sha = 'ab'.repeat(20);
const env = {
  CF_PAGES:'1', CF_PAGES_BRANCH:'develop', CF_PAGES_COMMIT_SHA:sha,
  CF_PAGES_URL:'https://a1b2c3d4.studiamatch-certificacion-git.pages.dev',
  CERT_PERIMETRO:'verificado', CERTIFICACION_MODO:'ensayo',
};
const run = {
  id:19, run_attempt:2, path:'.github/workflows/catalogo.yml', head_branch:'develop', event:'push',
  head_sha:sha, repository:{id:1510608913}, head_repository:{id:1510608913}, status:'completed', conclusion:'success',
};
const job = {
  id:31, name:'catalogo-ci', run_id:19, run_attempt:2, head_sha:sha, status:'completed', conclusion:'success',
};
function github(options = {}) {
  const calls = [];
  const send = async (url, init) => {
    assert.ok(url.startsWith('https://api.github.com/repos/romelhc95/studiamatch/'));
    assert.equal(init.redirect,'error');
    assert.equal(init.headers.Authorization,undefined);
    calls.push(url);
    let value;
    if (url.endsWith('/branches/develop')) value = {
      name:'develop', protected:true, commit:{sha:options.stale || options.moved && calls.length>1 ? 'cd'.repeat(20) : sha},
    };
    else if (url.includes('/actions/workflows/catalogo.yml/runs?')) {
      const query = new URL(url).searchParams;
      assert.equal(query.get('event'),'push');
      assert.equal(query.get('head_sha'),sha);
      assert.equal(query.get('branch'),'develop');
      const runs = options.empty ? [] : [{...run,...options.run}];
      value = { total_count:options.partial ? 2 : runs.length, workflow_runs:runs };
    } else {
      assert.ok(url.endsWith('/actions/runs/19/attempts/2/jobs?per_page=100'));
      value = { total_count:1, jobs:[{...job,...options.job}] };
    }
    return { status:options.failed ? 403 : 200, url, redirected:!!options.redirected,
      headers:new Headers(options.page ? {link:'next'} : {}), json:async()=>value };
  };
  return { send,calls };
}

test('solo Pages develop, aislamiento y SHA completo',()=>{
  assert.equal(validate(env),sha);
  assert.equal(validate({...env,CF_PAGES_URL:'https://studiamatch-certificacion-git.pages.dev'}),sha);
  for (const change of [{CF_PAGES_BRANCH:'main'},{CF_PAGES_COMMIT_SHA:'aabb'},
    {CF_PAGES_URL:'https://another.pages.dev'},{CF_PAGES_URL:'https://studiamatch-certificacion.pages.dev'},
    {CF_PAGES_URL:'https://alias.studiamatch-certificacion-git.pages.dev'},{CERT_PERIMETRO:''},{CERTIFICACION_MODO:'real'},
    {NEXT_PUBLIC_SUPABASE_URL:'https://example.invalid'},{NODE_OPTIONS:'--require=mock'},
    {CF_API_TOKEN:'ficticio'},{GITHUB_TOKEN:'ficticio'}]) assert.throws(()=>validate({...env,...change}));
});

test('push exacto y job del intento actual con HEAD reconfirmado',async()=>{
  const {send,calls}=github();
  assert.deepEqual(await verifyCI(env,send),{commit:sha,run:19,attempt:2,job:31});
  assert.equal(calls.length,4);
  assert.equal(calls[0],calls[3]);
});

test('rechazo de deriva, respuesta incompleta, revisión ajena y fallo',async()=>{
  for (const options of [{stale:true},{moved:true},{failed:true},{redirected:true},{page:true},{partial:true},
    {run:{event:'pull_request'}},{run:{head_branch:'main'}},{run:{conclusion:'failure'}},
    {run:{repository:{id:5}}},{run:{head_repository:{id:5}}},{run:{head_sha:'0'.repeat(40)}},
    {job:{run_attempt:1}},{job:{name:'otro'}},{job:{conclusion:'cancelled'}},{job:{run_id:18}}]) {
    await assert.rejects(verifyCI(env,github(options).send,async()=>{}));
  }
});

test('la espera por CI ausente o en curso termina',async()=>{
  for (const options of [{empty:true},{run:{status:'queued',conclusion:null}}]) {
    let waits=0;
    const {send,calls}=github(options);
    await assert.rejects(verifyCI(env,send,async()=>{waits++;}),/Plazo/);
    assert.equal(waits,11);
    assert.equal(calls.length,13);
    assert.equal(calls.filter(url=>url.endsWith('/branches/develop')).length,1);
  }
});

test('CI disponible tras cuatro esperas y reconfirmación de HEAD',async()=>{
  const {send,calls}=github();
  let waits=0;
  const pending=async (url, init)=>{
    const reply=await send(url,init);
    if (url.includes('/workflows/') && waits<4) reply.json=async()=>({total_count:0,workflow_runs:[]});
    return reply;
  };
  await verifyCI(env,pending,async()=>{waits++;});
  assert.equal(waits,4);
  assert.equal(calls.filter(url=>url.endsWith('/branches/develop')).length,2);
});

test('muestra fijada e identidad independiente de la versión real',async()=>{
  assert.equal(demo().routes.size,2);
  const saved=process.env;
  try {
    process.env={NODE_ENV:'production',STUDIAMATCH_BUILD_TARGET:'certificacion-ensayo',
      STUDIAMATCH_BUILD_COMMIT:sha,NEXT_PUBLIC_CERTIFICACION:'true',NEXT_PUBLIC_CATALOGO_ENSAYO:'{}'};
    assert.match(await nextConfig.generateBuildId(),new RegExp('^certificacion-ensayo-'+sha+'-'));
    process.env.NEXT_PUBLIC_SUPABASE_URL='https://example.invalid';
    await assert.rejects(nextConfig.generateBuildId());
    delete process.env.NEXT_PUBLIC_SUPABASE_URL;
    process.env.STUDIAMATCH_BUILD_TARGET='certificacion';
    await assert.rejects(nextConfig.generateBuildId());
    delete process.env.NEXT_PUBLIC_CATALOGO_ENSAYO;
    assert.match(await nextConfig.generateBuildId(),new RegExp('^certificacion-'+sha+'-'));
  } finally {
    process.env=saved;
  }
});

test('Pages limpia NODE_OPTIONS antes de npm y node y corta la cadena si falla npm', t => {
  const bin = mkdtempSync(join(tmpdir(), 'pages-'));
  t.after(() => rmSync(bin, { recursive: true, force: true }));
  for (const cmd of ['npm', 'node']) {
    const body = '#!/bin/sh\n' +
      'test -z "${NODE_OPTIONS+x}" || exit 91\n' +
      'printf "%s\\n" "' + cmd + ' $*"\n' +
      (cmd === 'npm' ? 'exit "$NPM_STATUS"\n' : '');
    writeFileSync(join(bin, cmd), body, { mode: 0o700 });
  }

  const execute = (change = {}) => {
    const result = spawnSync('/bin/sh', ['web/scripts/pages-certificacion.sh'], {
      cwd: new URL('../../', import.meta.url),
      env: { ...env, PATH: bin, NODE_OPTIONS: '--require=/marca-ficticia.cjs', NPM_STATUS: '0', ...change },
      encoding: 'utf8',
    });
    assert.ifError(result.error);
    assert.equal(result.stderr, '');
    return { status: result.status, stdout: result.stdout };
  };
  const install = 'npm ci --prefix web --ignore-scripts --no-audit --no-fund\n';
  const success = { status: 0, stdout: install + 'node web/scripts/certificacion.mjs\n' };
  assert.deepEqual(execute(), success);
  assert.deepEqual(execute({ CF_PAGES_URL: 'https://studiamatch-certificacion-git.pages.dev' }), success);
  assert.deepEqual(execute({ NPM_STATUS: '23' }), { status: 23, stdout: install });
  for (const change of [
    { CF_PAGES: '0' }, { CF_PAGES_BRANCH: 'main' }, { CERTIFICACION_MODO: 'real' }, { CERT_PERIMETRO: '' },
    { CF_PAGES_URL: 'https://studiamatch-certificacion.pages.dev' },
    { CF_PAGES_URL: 'https://alias.studiamatch-certificacion-git.pages.dev' },
    { CF_PAGES_URL: 'https://12345678.studiamatch-certificacion-git.pages.dev.invalid' },
  ]) {
    assert.deepEqual(execute(change), { status: 1, stdout: '' });
  }
});
