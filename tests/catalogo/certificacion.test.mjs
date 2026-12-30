import test from 'node:test';
import { runInNewContext } from 'node:vm';
import { expireCatalog, keepReferences } from '../../web/scripts/pages-detalle.mjs';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { cleanCheckout, validate, verifyCI, readFree as pinnedReadFree } from '../../web/scripts/certificacion.mjs';
import nextConfig from '../../web/next.config.js';

const sha = 'ab'.repeat(20);
const env = {
  CF_PAGES:'1', CF_PAGES_BRANCH:'develop', CF_PAGES_COMMIT_SHA:sha,
  CF_PAGES_URL:'https://a1b2c3d4.studiamatch-certificacion-git.pages.dev',
  CERT_PERIMETRO:'verificado', CERTIFICACION_MODO:'free',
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
      const jobs = [{...job,...options.job}];
      if (!options.missingGate) jobs.push({...job,id:32,name:'migraciones-free',...options.gate});
      value = { total_count:jobs.length, jobs };
    }
    return { status:options.failed ? 403 : 200, url, redirected:!!options.redirected,
      headers:new Headers(options.page ? {link:'next'} : {}), json:async()=>value };
  };
  return { send,calls };
}

test('solo Pages develop, aislamiento y SHA completo',()=>{
  assert.throws(()=>validate(env),/Huella Free/);
  assert.throws(()=>validate({...env,CF_PAGES_URL:'https://studiamatch-certificacion-git.pages.dev'}),/Huella Free/);
  assert.throws(()=>validate(freeEnv()),/Huella Free/);
  assert.throws(()=>validate({...env,CERT_NUEVA_KEY_SHA256:'b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06',
    CERT_NUEVA_URL:freeUrl,CERT_NUEVA_PUBLICABLE:publicKey}),/clave publicable Free/);
  for (const change of [{CF_PAGES_BRANCH:'main'},{CF_PAGES_COMMIT_SHA:'aabb'},
    {CF_PAGES_URL:'https://another.pages.dev'},{CF_PAGES_URL:'https://studiamatch-certificacion.pages.dev'},
    {CF_PAGES_URL:'https://alias.studiamatch-certificacion-git.pages.dev'},{CERT_PERIMETRO:''},{CERTIFICACION_MODO:'real'},
    {CERTIFICACION_MODO:'ensayo'}, {CERTIFICACION_MODO:'local'}, {NEXT_PUBLIC_CATALOGO_PRO:'{}'},
    {NEXT_PUBLIC_CATALOGO_FREE:'{}'}, {NEXT_PUBLIC_CATALOGO_ENSAYO:'{}'}, {MAIN_PRO_URL:'https://example.invalid'},
    {NEXT_PUBLIC_SUPABASE_URL:'https://example.invalid'},{NODE_OPTIONS:'--require=mock'},
    {CF_API_TOKEN:'ficticio'},{GITHUB_TOKEN:'ficticio'}]) assert.throws(()=>validate({...env,...change}));
});

test('push exacto y job del intento actual con HEAD reconfirmado',async()=>{
  const {send,calls}=github();
  assert.deepEqual(await verifyCI(env,send),{commit:sha,run:19,attempt:2,job:31,migration:32});
  assert.equal(calls.length,4);
  assert.equal(calls[0],calls[3]);
});

test('rechazo de deriva, respuesta incompleta, revisión ajena y fallo',async()=>{
  for (const options of [{stale:true},{moved:true},{failed:true},{redirected:true},{page:true},{partial:true},
    {run:{event:'pull_request'}},{run:{head_branch:'main'}},{run:{conclusion:'failure'}},
    {run:{repository:{id:5}}},{run:{head_repository:{id:5}}},{run:{head_sha:'0'.repeat(40)}},
    {missingGate:true},{gate:{name:'migraciones-pro'}},{gate:{id:31}},{gate:{head_sha:'cd'.repeat(20)}},
    {gate:{conclusion:'failure'}},{gate:{run_attempt:1}},{job:{run_attempt:1}},{job:{name:'otro'}},{job:{conclusion:'cancelled'}},{job:{run_id:18}}]) {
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

test('CI disponible tras nueve esperas de 40 s y reconfirmación de HEAD',async()=>{
  const {send,calls}=github();
  let waits=0;
  const pending=async (url, init)=>{
    const reply=await send(url,init);
    if (url.includes('/workflows/') && waits<9) reply.json=async()=>({total_count:0,workflow_runs:[]});
    return reply;
  };
  await verifyCI(env,pending,async()=>{waits++;});
  assert.equal(waits,9);
  assert.equal(calls.filter(url=>url.endsWith('/branches/develop')).length,2);
});

test('antes y después se verifica el mismo intento con siete lecturas y HEAD final',async()=>{
  const {send,calls}=github();
  const before=await verifyCI(env,send);
  const after=await verifyCI(env,send,undefined,{previous:before});
  assert.deepEqual(after,before);
  assert.equal(calls.length,7);
  assert.deepEqual(calls.slice(4),calls.slice(1,4));
  for (const change of [{empty:true},{run:{status:'queued',conclusion:null}},
    {run:{run_attempt:3}},{run:{id:999}},{job:{id:999}},{gate:{id:999}},{moved:true},{partial:true},{page:true}]) {
    const check=github(change);
    await assert.rejects(verifyCI(env,check.send,async()=>assert.fail('espera posterior'),{previous:before}));
    assert.ok(check.calls.length<=3);
  }
  await assert.rejects(verifyCI({...env,CF_PAGES_COMMIT_SHA:'cd'.repeat(20)},send,undefined,{previous:before}));
  assert.equal(calls.length,7);
});

test('solo una repetición de la lectura transitoria y presupuesto compartido entre fases',async()=>{
  for (const status of [502,503,504]) {
    const {send,calls}=github();
    let delays=0;
    const budget={retries:1,delay:async()=>{delays++;}};
    const transient=async(url,init)=>{
      const reply=await send(url,init);
      if (calls.length===2 || calls.length===6) reply.status=status;
      return reply;
    };
    const previous=await verifyCI(env,transient,undefined,{budget});
    assert.equal(calls.length,5);
    assert.equal(calls[1],calls[2]);
    await assert.rejects(verifyCI(env,transient,undefined,{previous,budget}));
    assert.equal(calls.length,6);
    assert.equal(delays,1);
    assert.equal(budget.retries,0);
  }
  const {send,calls}=github();
  await assert.rejects(verifyCI(env,async(url,init)=>({...await send(url,init),status:503}),undefined,
    {budget:{retries:1,delay:async()=>{}}}));
  assert.equal(calls.length,2);
});

test('diagnóstico agregado por etapa, sin valores de URL, cabeceras, cuerpo ni excepciones',async t=>{
  const info=t.mock.method(console,'info',()=>{});
  const secret='contenido-no-registrable';
  const {send,calls}=github();
  const withLink=async(url,init)=>{
    const response=await send(url,init);
    response.headers.set('x-ratelimit-remaining','7');
    response.headers.set('x-ratelimit-limit','60');
    if (calls.length===3) response.headers.set('link',secret);
    return response;
  };
  await assert.rejects(verifyCI(env,withLink),/incompleta/);
  const logs=info.mock.calls.map(({arguments:args})=>JSON.parse(args[1]));
  assert.deepEqual(logs.map(item=>item.stage),['pre.head','pre.runs','pre.jobs']);
  assert.deepEqual(logs.at(-1),{stage:'pre.jobs',attempt:1,http:200,link:true,remaining:7,limit:60,
    retryAfter:false,exact:true,retry:false});
  for (const change of [
    {status:403},{status:429},{status:404},{status:206},{status:301},{redirected:true},
    {url:'https://otro.invalid/'+secret},{status:503,headers:new Headers({link:secret})},
    {status:503,headers:new Headers({'retry-after':'20'})},
    {status:503,headers:new Headers({'x-ratelimit-remaining':'0'})},
    {headers:new Headers({'x-ratelimit-remaining':'0'})},
    {headers:new Headers({'x-ratelimit-limit':secret}),json:async()=>{throw new Error(secret);}},
    {json:async()=>null},{json:async()=>({name:'develop',protected:true})},
  ]) {
    const mock=github();
    const request=async(url,init)=>({...await mock.send(url,init),...change});
    await assert.rejects(verifyCI(env,request,undefined,{budget:{retries:1,delay:async()=>{}}}),
      err=>!err.message.includes(secret));
    assert.equal(mock.calls.length,1);
  }
  let failed=0;
  await assert.rejects(verifyCI(env,async()=>{failed++;throw new Error(secret);}),err=>!err.message.includes(secret));
  assert.equal(failed,1);
  const printed=info.mock.calls.map(call=>call.arguments[1]).join('\n');
  assert.ok(!printed.includes(secret) && !printed.includes(sha) && !printed.includes('https://'));
  assert.match(printed,/"http":null/);
  assert.match(printed,/"remaining":0/);
});

test('el último HEAD válido puede consumir la última unidad sin otra solicitud',async()=>{
  const {send,calls}=github();
  const limited=async(url,init)=>{
    const reply=await send(url,init);
    reply.headers.set('x-ratelimit-remaining',String(7-calls.length));
    return reply;
  };
  const previous=await verifyCI(env,limited);
  assert.deepEqual(await verifyCI(env,limited,undefined,{previous}),previous);
  assert.equal(calls.length,7);
});

test('la versión de certificación exige una selección Free generada por el constructor',async()=>{
  const saved=process.env;
  try {
    const snapshot=JSON.stringify({courses:[],institutions:[],categories:[]});
    process.env={NODE_ENV:'production',STUDIAMATCH_BUILD_TARGET:'certificacion',
      STUDIAMATCH_BUILD_COMMIT:sha,NEXT_PUBLIC_CERTIFICACION:'true',NEXT_PUBLIC_CATALOGO_FREE:snapshot,
      STUDIAMATCH_SNAPSHOT_SHA256:createHash('sha256').update(snapshot).digest('hex')};
    assert.match(await nextConfig.generateBuildId(),new RegExp('^certificacion-'+sha+'-'));
    for (const name of ['NEXT_PUBLIC_CATALOGO_PRO','NEXT_PUBLIC_CATALOGO_ENSAYO','NEXT_PUBLIC_SUPABASE_URL',
      'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY','NODE_OPTIONS']) {
      process.env[name]='ficticio';
      await assert.rejects(nextConfig.generateBuildId());
      delete process.env[name];
    }
    process.env.NEXT_PUBLIC_CATALOGO_FREE='{}';
    await assert.rejects(nextConfig.generateBuildId());
    process.env.STUDIAMATCH_BUILD_TARGET='certificacion-ensayo';
    await assert.rejects(nextConfig.generateBuildId());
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
    { CF_PAGES: '0' }, { CF_PAGES_BRANCH: 'main' }, { CERTIFICACION_MODO: 'real' },
    { CERTIFICACION_MODO: 'ensayo' }, { CERTIFICACION_MODO: 'local' }, { CERT_PERIMETRO: '' },
    { CF_PAGES_URL: 'https://studiamatch-certificacion.pages.dev' },
    { CF_PAGES_URL: 'https://alias.studiamatch-certificacion-git.pages.dev' },
    { CF_PAGES_URL: 'https://12345678.studiamatch-certificacion-git.pages.dev.invalid' },
  ]) {
    assert.deepEqual(execute(change), { status: 1, stdout: '' });
  }
});

const freeUrl = 'https://qulwlgpjoqkkwzinqsjh.supabase.co';
const cutoff = Date.parse('2026-12-25T12:00:00Z');
const validUntil = '2026-12-26T12:00:00Z';
const publicKey = 'sb_publishable_' + 'x'.repeat(24);
const hash = value => createHash('sha256').update(value).digest('hex');
const fields = readFileSync(new URL('../../web/src/lib/supabase.ts',import.meta.url),'utf8')
  .match(/COURSE_PUBLIC_FIELDS = '([^']+)'/)[1].split(',');
// El lector real conserva ambos pines. Solo este módulo de prueba usa una clave sintética.
const script = new URL('../../web/scripts/certificacion.mjs',import.meta.url);
const code = readFileSync(script,'utf8')
  .replaceAll('import.meta.url',JSON.stringify(script.href))
  .replace(/from '([.][^']+)'/g,(_,path)=>"from '"+new URL(path,script).href+"'")
  .replace('b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06',hash(publicKey));
const {readFree,confirmFree,detailArtifacts}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const course = {
  ...Object.fromEntries(fields.map(field => [field, null])), id:'ad9a65da-8ab4-4f4c-b76b-2f6d56d3aabc',
  name:'Programa de prueba', slug:'programa-a', institution_id:'ab78fb85-6ed3-471a-ab33-8b5ff3884701', category_id:'ab78fb85-6ed3-471a-ab33-8b5ff3884702',
  start_date:'2027-01-15', url:'https://curso.invalid/a', price_pen:200,
};
const institution = {id:'ab78fb85-6ed3-471a-ab33-8b5ff3884701',name:'Centro',slug:'centro'};
const category = {id:'ab78fb85-6ed3-471a-ab33-8b5ff3884702',name:'Datos'};
const micros = value => Date.parse(value)*1000;
const round='dd313942-1dee-4566-99bd-ad3db10ab3b0';
const grant = {
  id:course.id, edition:'1', revision:4, start:course.start_date, url:course.url,
  sha256:hash(JSON.stringify([course,institution,category],(_, item)=>item && typeof item==='object' && !Array.isArray(item)
    ? Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b,'en'))) : item)),
  route:'courses/centro/programa-a/index.html', zone:'America/Lima', is_mock_data:false,
  initial:{round,capture:'9fef604d-c082-4fff-a78e-bc2090ad5c27',http:200,rawHash:hash('captura'),
    at:micros('2026-12-25T09:00:00Z'),until:micros(validUntil)},
  decision:{round,approval:'44a4236b-f44c-4f8c-9d45-839a0911c97a',digest:hash('revisión'),publication:'approved',
    at:micros('2026-12-25T10:00:00Z'),until:micros(validUntil)},
};
const monitor={round:'dd313942-1dee-4566-99bd-ad3db10ab3b1',http:200,matched:true,
  at:micros('2026-12-25T11:00:00Z'),until:micros(validUntil),course:course.id,
  edition:grant.edition,revision:grant.revision,url:grant.url,start:grant.start,digest:grant.decision.digest};
const reader = (entry=grant, latest=null) => async (sql,[ids])=>{
  assert.match(sql,/catalogo_privado.evidence_current/);
  assert.deepEqual(ids,[entry.decision.approval]);
  const {id,edition,revision,start,url,zone,initial,decision}=entry;
  return [{binding:{id,edition,revision,start,url,zone,initial,decision},projection:[course,institution,category],monitor:latest}];
};

function freeEnv(approved = []) {
  const permit=JSON.stringify({origin:freeUrl,version:5,since:'2026-12-25T11:00:00Z',until:validUntil,approved});
  return {
    ...env,CERTIFICACION_MODO:'free',CERT_NUEVA_URL:freeUrl,CERT_NUEVA_PUBLICABLE:publicKey,
    CERT_NUEVA_KEY_SHA256:hash(publicKey),CERT_NUEVA_PERMISO:permit,CERT_NUEVA_PERMISO_SHA256:hash(permit),CERT_NUEVA_VERSION:'5',
  };
}
function source(courses, change = {}) {
  const tables = {courses_public_effective:courses,institutions:[institution],categories:[category]};
  return async (url, options) => {
    const path = new URL(url);
    assert.equal(path.origin,freeUrl);
    assert.equal(options.method,'GET');
    assert.equal(options.redirect,'error');
    assert.equal(options.credentials,'omit');
    assert.equal(options.cache,'no-store');
    assert.deepEqual(options.headers,{apikey:publicKey,Prefer:'count=exact'});
    const table = path.pathname.split('/').at(-1);
    if (table==='courses_public_effective') assert.equal(path.searchParams.get('select'),fields.join(','));
    const list = tables[table];
    if (change.error) throw new Error('Fallo sintético');
    return { url, redirected:false, status:200, json:async()=>list,
      headers:new Headers({'content-range':list.length?'0-'+(list.length-1)+'/'+list.length:'*/0'}), ...change };
  };
}

test('Free sin autorización, origen ajeno o clave privilegiada falla antes de leer', async()=>{
  let calls=0;
  const former='https://aqrldlmlszjtgpqiegaa.supabase.co';
  const oldPermit=JSON.stringify({...JSON.parse(freeEnv().CERT_NUEVA_PERMISO),origin:former});
  await assert.rejects(pinnedReadFree(freeEnv(),async()=>{calls++;},cutoff),/Huella Free/);
  for (const config of [
    {CERT_NUEVA_URL:former}, {CERT_NUEVA_URL:'http://127.0.0.1:3210'},
    {CERT_NUEVA_PERMISO:oldPermit,CERT_NUEVA_PERMISO_SHA256:hash(oldPermit)},
    {CERT_NUEVA_URL:'https://otro.invalid'}, {CERT_NUEVA_PUBLICABLE:'sb_secret_'+'x'.repeat(25)},
    {CERT_NUEVA_PUBLICABLE:'jwt.ficticio.valor'}, {CERT_NUEVA_KEY_SHA256:'0'.repeat(64)},
    {CERT_NUEVA_VERSION:'4'},{CERT_NUEVA_PERMISO_SHA256:'0'.repeat(64)},{CERT_NUEVA_PERMISO:undefined}, {CERT_NUEVA_PERMISO:'{}'},
  ]) {
    await assert.rejects(readFree({...freeEnv(),...config},async()=>{calls++;},cutoff));
  }
  assert.equal(calls,0);
});

test('el lector H2 separa el vacío confirmado de error, recorte y redirección', async()=>{
  const result = await readFree(freeEnv([]),source([]),cutoff);
  assert.equal(result.routes.size,0);
  assert.deepEqual(result.selected.courses,[]);
  for (const change of [{error:true},{status:503},{status:206},{redirected:true},
    {headers:new Headers({'content-range':'0-0/2'})},{url:'https://otro.invalid'}])
    await assert.rejects(readFree(freeEnv([]),source([],change),cutoff));
  await assert.rejects(readFree(freeEnv(),source([{...course,category_id:'desconocida'}]),cutoff));
});

test('las tres vistas cerradas requieren 28/3/2 y */0 por separado en Pages y Actions', async()=>{
  // Sin checkout ni token de repositorio en el job. Se contrasta aquí su programa embebido.
  const workflow=readFileSync(new URL('../../.github/workflows/evidencia-free.yml',import.meta.url),'utf8');
  const body=workflow.split("<<'NODE'\n")[1].split('\n          NODE')[0].replace(/^ +import .*$/gm,'');
  const pin='b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06';
  const columns={courses_public_effective:fields.join(','),institutions:'id,name,slug',categories:'id,name'};
  assert.equal(fields.length,28);
  assert.ok(fields.includes('updated_at'));
  const empty={courses_public_effective:[],institutions:[],categories:[]};
  const complete={courses_public_effective:[course],institutions:[institution],categories:[category]};
  const simulate=async(tables,accepted,{badRange,origin=freeUrl,expected=3,actualPin=false}={})=>{
    const config={...freeEnv(),CERT_NUEVA_URL:origin,CERT_FREE_URL:'https://anterior.invalid'};
    const calls=[];
    const send=async(url,init)=>{
      const uri=new URL(url);
      assert.equal(uri.origin,freeUrl);
      const view=uri.pathname.split('/').at(-1);
      assert.equal(uri.searchParams.get('select'),columns[view]);
      assert.equal(init.method,'GET');
      assert.equal(init.credentials,'omit');
      assert.equal(init.redirect,'error');
      assert.equal(init.headers.Prefer,'count=exact');
      assert.equal(init.headers.apikey,publicKey);
      calls.push(view);
      const list=tables[view];
      const range=badRange===view ? '*/1' : list.length ? '0-'+(list.length-1)+'/'+list.length : '*/0';
      const res=Response.json(list,{headers:{'content-range':range}});
      Object.defineProperty(res,'url',{value:url});
      return res;
    };
    const pages=(actualPin?pinnedReadFree:readFree)(config,send,cutoff);
    if (accepted) assert.equal((await pages).routes.size,0);
    else await assert.rejects(pages);
    assert.equal(calls.length,expected);
    calls.length=0;
    let summary='';
    const proc={env:{...config,GITHUB_SHA:sha}};
    await runInNewContext('(async()=>{'+(actualPin?body:body.replace(pin,hash(publicKey)))+'})()',{
      process:proc,appendFileSync:(_,data)=>{summary=data;},createHash,fetch:send,TextDecoder,Buffer,AbortSignal,
    });
    assert.equal(proc.exitCode,accepted?undefined:1);
    assert.match(summary,accepted?/Estado: Verificada/:/Estado: Rechazada/);
    assert.ok(!summary.includes(publicKey) && !summary.includes(course.id) && !summary.includes(course.name));
    if (accepted) assert.deepEqual(calls,Object.keys(columns));
    else if (!expected) assert.equal(calls.length,0);
  };
  await simulate(empty,true);
  await simulate(complete,true);
  await simulate({...complete,courses_public_effective:[{...course,category_id:null}],categories:[]},true);
  for (const badRange of Object.keys(columns)) await simulate(empty,false,{badRange});
  const partial={...course};
  delete partial.updated_at;
  await simulate({...complete,courses_public_effective:[partial]},false);
  for (const missing of ['categories','institutions']) await simulate({...complete,[missing]:[]},false);
  await simulate(empty,false,{origin:'https://aqrldlmlszjtgpqiegaa.supabase.co',expected:0});
  await simulate(empty,false,{actualPin:true,expected:0});
});

test('catálogo vacío autorizado excluye toda ficha y relación, incluso tras la segunda lectura', async()=>{
  const pending = {...course,id:'ab78fb85-6ed3-471a-ab33-8b5ff3884703',slug:'idat',start_date:null,start_date_text:'5 de enero'};
  const result = await readFree(freeEnv(),source([pending,course]),cutoff);
  assert.deepEqual(result.selected,{courses:[],institutions:[],categories:[]});
  assert.equal(result.routes.size,0);
  assert.equal((await readFree(freeEnv(),source([pending]),cutoff)).routes.size,0);
  for (const approved of [[{id:course.id}],[{id:pending.id,is_mock_data:false}],[null]]) {
    let calls=0;
    await assert.rejects(readFree(freeEnv(approved),async()=>{calls++;},cutoff));
    assert.equal(calls,0);
  }
  await assert.rejects(readFree(freeEnv(),source([course]),Date.parse(validUntil)));
  const permit=JSON.stringify({origin:freeUrl,version:5,since:'2026-12-25T00:00:00Z',until:'2099-12-31T00:00:00Z',approved:[]});
  const live = {...freeEnv(), CERT_NUEVA_PERMISO:permit, CERT_NUEVA_PERMISO_SHA256:hash(permit)};
  const current = await readFree(live,source([pending,course]));
  await confirmFree(live,source([pending,course]),current.snapshot);
  for (const rows of [[course],[pending,{...course,price_pen:201}],[],[course,course]]) {
    await assert.rejects(confirmFree(live,source(rows),current.snapshot));
  }
  await assert.rejects(confirmFree(live,source([pending,course],{status:206}),current.snapshot));
});

test('decisión con captura FG2 exacta antes del primer monitor',async()=>{
  const pending={...course,id:'ab78fb85-6ed3-471a-ab33-8b5ff3884703',slug:'idat',start_date:null,start_date_text:'5 de enero'};
  const result=await readFree(freeEnv([grant]),source([pending,course]),cutoff,reader());
  assert.deepEqual(result.selected,{courses:[course],institutions:[institution],categories:[category]});
  assert.deepEqual([...result.routes.keys()],[grant.route]);
  for (const change of [
    {is_mock_data:true},{is_mock_data:undefined},{edition:'otra'},{revision:5},{zone:''},
    {initial:undefined,fg3:monitor},{fg3:monitor},{initial:{...grant.initial,http:404}},
    {initial:{...grant.initial,at:cutoff*1000}},{initial:{...grant.initial,until:cutoff*1000}},
    {initial:{...grant.initial,rawHash:grant.sha256}},{decision:{...grant.decision,digest:grant.initial.rawHash}},{decision:{...grant.decision,publication:'draft'}},
    {decision:{...grant.decision,round:'otra'}},{route:'courses/centro/otra/index.html'},
  ]) await assert.rejects(readFree(freeEnv([{...grant,...change}]),source([course]),cutoff,reader()));
  for (const rows of [[],[pending],[{...course,start_date:null}],[{...course,price_pen:201}],
    [{...course,category_id:'otra'}],[course,course],[{...course,is_mock_data:true}]]) {
    await assert.rejects(readFree(freeEnv([grant]),source(rows),cutoff,reader()));
  }
  await assert.rejects(readFree(freeEnv([grant,grant]),source([course]),cutoff,reader()));
  await assert.rejects(readFree(freeEnv([grant]),source([course]),Date.parse(validUntil),reader()));
});

test('la fecha institucional vence al cambiar el día y el vacío conserva su plazo',async()=>{
  const midnight=Date.parse('2027-01-16T05:00:00Z');
  const until='2027-01-17T05:00:00Z';
  const live={...grant,initial:{...grant.initial,until:micros(until)},decision:{...grant.decision,until:micros(until)}};
  const options=approved=>{
    const value=JSON.stringify({...JSON.parse(freeEnv().CERT_NUEVA_PERMISO),until,approved});
    return {...freeEnv(),CERT_NUEVA_PERMISO:value,CERT_NUEVA_PERMISO_SHA256:hash(value)};
  };
  const before=await readFree(options([live]),source([course]),midnight-1,reader(live));
  assert.equal(before.routes.size,1);
  let queries=0;
  await assert.rejects(readFree(options([live]),async()=>{queries++;},midnight),/Ficha sin acreditación/);
  assert.equal(queries,0);
  const western=await readFree(options([{...live,zone:'America/Los_Angeles'}]),source([course]),midnight,reader({...live,zone:'America/Los_Angeles'}));
  assert.equal(western.routes.size,1);
  await assert.rejects(readFree(options([{...live,zone:'Etc/Invalida'}]),source([course]),midnight-1,reader(live)));
  const empty=await readFree(options([]),source([course]),midnight);
  assert.equal(empty.routes.size,0);
  await assert.rejects(readFree(options([]),source([]),Date.parse(until)),/vencido/);
});

test('vigilancia posterior exige lector, corte completo y la misma revisión vigente',async()=>{
  const check=query=>readFree(freeEnv([grant]),source([course]),cutoff,query);
  const first=await check(reader());
  const next=await check(reader(grant,monitor));
  assert.notEqual(first.snapshot,next.snapshot);
  for(const query of [undefined,async()=>[],async()=>{throw Error('privado')},async()=>[{},{}],
    async()=>{const [row]=await reader()('catalogo_privado.evidence_current',[[grant.decision.approval]]);
      delete row.monitor;return [row];}]) await assert.rejects(check(query),/privad/);
  for(const change of [{http:404},{http:410},{http:503},{matched:false},{digest:grant.initial.rawHash},
    {at:grant.decision.at},{at:cutoff*1000+1},{until:cutoff*1000},{edition:'2'},{revision:5},{round},
    {url:grant.url+'/'},{start:'2027-01-16'},{course:category.id}])
    await assert.rejects(check(reader(grant,{...monitor,...change})),/Evidencia privada/);
});

const detailPath = '/courses/centro/programa-a/';
const resourceNames = ['index.html', 'index.txt', '__next._full.txt', '__next._tree.txt',
  '__next.courses.$d$institution.$d$slug.__PAGE__.txt'];
const hosts = ['https://certificacion.studiamatch.com','https://studiamatch-certificacion-git.pages.dev',
  env.CF_PAGES_URL];
const detailId = 'certificacion-' + sha + '-00000000-0000-4000-8000-000000000000';

async function detailBank(active, overrides = {}) {
  const until = '2027-01-17T05:00:00Z';
  const entry = { ...grant, initial:{...grant.initial,until:micros(until)},
    decision:{...grant.decision,until:micros(overrides.decision || until)} };
  const permit = JSON.stringify({ ...JSON.parse(freeEnv().CERT_NUEVA_PERMISO), until:overrides.permit || until, approved:active?[entry]:[] });
  const config = { ...freeEnv(), CERT_NUEVA_PERMISO:permit, CERT_NUEVA_PERMISO_SHA256:hash(permit) };
  const catalog = await readFree(config,source([course]),cutoff,
    reader(entry,overrides.fg3 ? {...monitor,until:micros(overrides.fg3)} : null));
  const files = new Map([
    ['index.html',Buffer.from('portada')], ['index.txt',Buffer.from('hidratación')],
    ['__next._full.txt',Buffer.from('datos')], ['__next.__PAGE__.txt',Buffer.from('página')],
    ['_next/static/chunks/comun.js', Buffer.from('común')], ['_next/static/chunks/app/page.js', Buffer.from('js')],
    ['courses/index.html',Buffer.from('listado')], ['compare/index.html',Buffer.from('comparador')],
    ['terminos/index.html',Buffer.from('términos')], ['privacidad/index.html',Buffer.from('privacidad')],
  ]);
  for (const name of resourceNames) {
    if (active) files.set(detailPath.slice(1)+name,Buffer.from('recurso '+name));
  }
  const artifacts = detailArtifacts(files,catalog,detailId,config,cutoff);
  const code = artifacts['_worker.js'];
  const module = await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
  const [manifest,pin] = JSON.parse('['+code.split('export default createDetailWorker(')[1]
    .trim().slice(0,-2).replace(/'([a-f0-9]{64})'$/, '"$1"')+']');
  const state = { now:cutoff, calls:0 };
  const handler = module.createDetailWorker(manifest,pin,()=>state.now);
  const runtime = {
    CERT_PERIMETRO:config.CERT_PERIMETRO, CERTIFICACION_MODO:config.CERTIFICACION_MODO,
    CERT_NUEVA_PERMISO_SHA256:config.CERT_NUEVA_PERMISO_SHA256, CERT_NUEVA_VERSION:config.CERT_NUEVA_VERSION,
    ASSETS:{async fetch(request) {
      state.calls++;
      assert.equal(request.headers.get('cookie'),null);
      assert.equal(request.headers.get('authorization'),null);
      assert.equal(request.headers.get('if-none-match'),null);
      assert.equal(request.headers.get('range'),null);
      assert.equal(request.method,'GET');
      const url = new URL(request.url);
      assert.equal(url.search,'');
      const file = url.pathname.slice(1)+(url.pathname.endsWith('/')?'index.html':'');
      return new Response(files.get(file),{headers:{'Cache-Control':'public, max-age=3600'}});
    }},
  };
  assert.equal(code.includes(config.CERT_NUEVA_PUBLICABLE),false);
  assert.equal(code.includes(course.name),false);
  assert.equal(code.includes(course.id),false);
  assert.equal(code.includes(course.url),false);
  return { handler, runtime, manifest, pin, module, state, artifacts, files, catalog, config };
}

test('fichas y cuatro recursos se autorizan por bytes en los tres hosts, sin fallback 0→1→0',async()=>{
  for (const active of [false,true,false]) {
    const { handler,runtime,state,artifacts } = await detailBank(active);
    const routing=JSON.parse(artifacts['_routes.json']);
    assert.deepEqual(routing,{version:1,include:['/*'],exclude:[]});
    for (const host of hosts) {
      for (const name of resourceNames) {
        const path=detailPath+(name==='index.html'?'':name);
        for (const query of ['','?_rsc=1']) {
          const response=await handler.fetch(new Request(host+path+query,{headers:{
            Cookie:'vieja',Authorization:'ficticia','If-None-Match':'anterior',Range:'bytes=0-9',
          }}),runtime);
          assert.equal(response.status,active?200:404);
          assert.equal(response.headers.get('Cache-Control'),'private, no-store');
          assert.equal(response.headers.get('X-Robots-Tag'),'noindex, nofollow');
          assert.equal(response.headers.has('Set-Cookie'),false);
          const body=await response.text();
          if (active) assert.equal(body,'recurso '+name);
          else {
            assert.ok(!body.includes('recurso') && !body.includes('programa-a'));
            if (name==='index.html') assert.match(body,/StudIAMatch_compare_list/);
          }
        }
      }
      const bad = await handler.fetch(new Request(host+'/courses/centro/otra/'),runtime);
      assert.equal(bad.status,404);
      if (active) assert.ok(!(await bad.text()).includes('localStorage'));
    }
    assert.equal(state.calls,active?30:0);
  }
});

test('activo antiguo, error o cuerpo incompleto no se presentan como ficha vigente',async()=>{
  const {handler,runtime,state}=await detailBank(true);
  const req=new Request(hosts[0]+detailPath);
  for (const reply of [
    ()=>new Response('recurso index.htmz'),
    ()=>new Response('recurso index.html',{status:206}),
    ()=>new Response('recurso index.html',{status:302}),
    ()=>new Response('recurso index.html',{headers:{'Set-Cookie':'ficticia'}}),
    ()=>new Response('recurso index.html',{headers:{'Content-Range':'0-3/5'}}),
    ()=>{throw new Error('activo no disponible');},
  ]) {
    const response=await handler.fetch(req,{...runtime,ASSETS:{fetch:reply}});
    assert.equal(response.status,503);
    assert.equal(await response.text(),'No disponible');
  }
  const midnight=Date.parse('2027-01-16T05:00:00Z');
  state.now=midnight-1;
  const late=await handler.fetch(req,{...runtime,ASSETS:{async fetch(request) {
    const result=await runtime.ASSETS.fetch(request);
    state.now=midnight;
    return result;
  }}});
  assert.equal(late.status,503);
  assert.equal((await handler.fetch(req,runtime)).status,404);
  assert.equal(state.calls,1);
});

test('la revisión del export, los bindings, la vigencia y el perímetro bloquean incertidumbre',async()=>{
  const {handler,runtime,manifest,pin,module,state,files,catalog,config}=await detailBank(true);
  const req=new Request(hosts[1]+detailPath);
  for (const patch of [{CERT_NUEVA_VERSION:undefined,CERT_FREE_VERSION:runtime.CERT_NUEVA_VERSION},
    {CERT_NUEVA_PERMISO_SHA256:undefined,CERT_FREE_PERMISO_SHA256:runtime.CERT_NUEVA_PERMISO_SHA256},
    {CERT_PERIMETRO:undefined},{CERT_NUEVA_VERSION:'6'},{CERT_NUEVA_PERMISO_SHA256:'otro'},
    {CERTIFICACION_MODO:'ensayo'},{ASSETS:undefined}]) {
    assert.equal((await handler.fetch(req,{...runtime,...patch})).status,503);
  }
  assert.equal((await module.createDetailWorker({...manifest,id:'otro'},pin).fetch(req,runtime)).status,503);
  assert.equal((await handler.fetch(new Request('https://otro.invalid'+detailPath),runtime)).status,403);
  assert.equal((await handler.fetch(new Request(req,{method:'POST'}),runtime)).status,403);
  state.now=manifest.lease.until;
  assert.equal((await handler.fetch(req,runtime)).status,503);
  assert.equal(state.calls,0);
  const empty=await detailBank(false);
  empty.state.now=empty.manifest.lease.until;
  assert.equal((await empty.handler.fetch(req,empty.runtime)).status,503);
  assert.throws(()=>detailArtifacts(new Map(),catalog,detailId,config,cutoff));
  assert.throws(()=>detailArtifacts(new Map([...files,['courses/centro/otra/index.txt',Buffer.from('extra')]]),
    catalog,detailId,config,cutoff));
  assert.throws(()=>detailArtifacts(files,catalog,'otro',config,cutoff));
  assert.throws(()=>detailArtifacts(files,catalog,detailId,{...config,CF_PAGES_URL:'https://otro.invalid'},cutoff));
});

test('solo tolera el directorio creado por esta compilación vacía', () => {
  const tmp = 'web/.certificacion-tARXVk';
  const status = '?? ' + tmp + '/\0';
  assert.equal(cleanCheckout('', ''), true);
  assert.equal(cleanCheckout(status, tmp), true);
  assert.equal(cleanCheckout(status, ''), false);
  assert.equal(cleanCheckout(status, 'web/.certificacion-abcdef'), false);
  for (const other of ['?? otro\0',' M web/next.config.js\0','?? web/.certificacion-abcdef/\0']) {
    assert.equal(cleanCheckout(status+other,tmp), false);
    assert.equal(cleanCheckout(other+status,tmp), false);
    assert.equal(cleanCheckout(other,''), false);
  }
});

test('el alias se fija al build, sin aceptar otras ramas, versiones ni protocolos',async()=>{
  const {handler,runtime,state}=await detailBank(true);
  for (const host of ['https://a1b2c3d5.studiamatch-certificacion-git.pages.dev',
    'https://preview.studiamatch-certificacion-git.pages.dev', 'http://certificacion.studiamatch.com',
    'https://a1b2c3d4.studiamatch-certificacion-git.pages.dev.invalid']) {
    for (const path of ['/', detailPath, '/index.txt','/_next/static/chunks/comun.js']) {
      assert.equal((await handler.fetch(new Request(host+path),runtime)).status,403);
    }
  }
  assert.equal(state.calls,0);
});

test('portada, hidratación, paquetes y navegación usan el inventario exacto en 0→1→0',async()=>{
  for (const active of [false,true,false]) {
    const {handler,runtime,manifest,files,state}=await detailBank(active);
    for (const host of hosts) {
      for (const [path,asset] of Object.entries(manifest.assets)) {
        const response=await handler.fetch(new Request(host+path),runtime);
        assert.equal(response.status,200);
        assert.equal(response.headers.get('Cache-Control'),'private, no-store');
        assert.ok(response.headers.get('Content-Type').startsWith(asset.type));
        assert.equal(hash(Buffer.from(await response.arrayBuffer())),asset.sha256);
      }
      for (const path of ['/compare','/courses','/privacidad','/terminos','/index.html']) {
        assert.equal((await handler.fetch(new Request(host+path),runtime)).status,200);
      }
    }
    assert.equal(Object.keys(manifest.assets).length,files.size);
    const before=state.calls;
    const unknown=await handler.fetch(new Request(hosts[2]+'/_next/static/chunks/retirado.js'),runtime);
    assert.equal(unknown.status,404);
    assert.equal(state.calls,before);
    const stale={...runtime,ASSETS:{fetch:async()=>new Response('contenido ajeno')}};
    for (const path of ['/', '/index.txt','/_next/static/chunks/comun.js']) {
      const response=await handler.fetch(new Request(hosts[2]+path),stale);
      assert.equal(response.status,503);
      assert.ok(!(await response.text()).includes('contenido ajeno'));
    }
  }
});

test('el vencimiento más próximo corta todo el inventario, sin consulta a ASSETS',async()=>{
  const date='2026-12-26T05:00:00Z';
  for (const overrides of [{permit:date},{decision:date},{fg3:date},{}]) {
    const {handler,runtime,manifest,state}=await detailBank(true,overrides);
    const deadline=Date.parse(Object.keys(overrides).length ? date : '2027-01-16T05:00:00Z');
    assert.equal(manifest.lease.deadline,deadline);
    state.now=deadline-1;
    const req=new Request(hosts[2]+'/index.txt');
    assert.equal((await handler.fetch(req,runtime)).status,200);
    state.now=deadline;
    for (const path of Object.keys(manifest.assets)) {
      const res=await handler.fetch(new Request(hosts[2]+path),runtime);
      assert.equal(res.status,!Object.keys(overrides).length && path.startsWith(detailPath)?404:503);
      assert.equal(res.headers.get('Cache-Control'),'private, no-store');
      if (path==='/') assert.match(await res.text(),/StudIAMatch_courses_cache/);
    }
    assert.equal(state.calls,1);
  }
});

function browser(now, selected, session = new Map()) {
  const handlers = {};
  const nodes = [];
  const storage = new Map([['StudIAMatch_compare_list',JSON.stringify(selected)],
    ['StudIAMatch_courses_cache','contenido antiguo']]);
  const localStorage = {
    getItem:key=>storage.get(key), removeItem:key=>storage.delete(key),
    setItem:(key,value)=>storage.set(key,value),
  };
  const state = {now, elapsed:0, reloads:0, hidden:false};
  const addEventListener = (event,fn)=>{handlers[event]=fn;};
  const document = {
    hidden:false, addEventListener,
    createElement:tag=>({tag,addEventListener,append(...children){nodes.push(...children);}}),
    documentElement:{style:{setProperty(_,value){state.hidden=value==='none';}},replaceChildren(){}},
  };
  const world = { Date:{now:()=>state.now}, performance:{now:()=>state.elapsed}, document, addEventListener,
    localStorage, sessionStorage:{getItem:k=>session.get(k),setItem:(k,v)=>session.set(k,v)},
    location:{reload(){state.reloads++;}}, setTimeout(fn){state.timer=fn;} };
  return {state,document,handlers,nodes,storage,world};
}

const runGuard = (page,ids) => runInNewContext('('+expireCatalog.toString()+')(2000,'+
  JSON.stringify(ids)+','+keepReferences.toString()+')',page.world);
const selection = page => JSON.parse(page.storage.get('StudIAMatch_compare_list'));

test('primera carga vencida cierra sin recargar y ofrece reintento manual',()=>{
  const page=browser(2001,[{id:'a',name:'vencido'},{id:'b',name:'válido'}]);
  runGuard(page,['b']);
  assert.equal(page.state.reloads,0);
  assert.equal(page.state.hidden,false);
  assert.match(page.nodes[0].textContent,/vigencia/);
  assert.equal(page.nodes[1].textContent,'Volver a intentar');
  assert.deepEqual(selection(page),[{id:'a'},{id:'b'}]);
  assert.equal(page.storage.has('StudIAMatch_courses_cache'),false);
  page.handlers.click();
  assert.equal(page.state.reloads,1);
});

test('un vencimiento durante la sesión solo reintenta una vez para ese plazo',()=>{
  const session=new Map();
  const live=browser(1000,[{id:'a'},{id:'b'}],session);
  runGuard(live,['a','b']);
  live.state.now=2000;
  live.state.timer();
  live.state.timer();
  assert.equal(live.state.reloads,1);
  assert.deepEqual(selection(live),[{id:'a'},{id:'b'}]);
  const repeated=browser(1999,selection(live),session);
  runGuard(repeated,['a','b']);
  repeated.state.now=2000;
  repeated.state.timer();
  assert.equal(repeated.state.reloads,0);
  assert.equal(repeated.state.hidden,false);
  assert.equal(repeated.nodes[1].tag,'button');
  const paused=browser(1000,selection(live));
  runGuard(paused,['a','b']);
  paused.document.hidden=true;
  paused.handlers.visibilitychange();
  assert.equal(paused.state.hidden,true);
  paused.document.hidden=false;
  paused.state.now=500;
  paused.state.elapsed=1000;
  paused.handlers.visibilitychange();
  assert.equal(paused.state.reloads,1);
  assert.deepEqual(selection(paused),[{id:'a'},{id:'b'}]);
  const restored=browser(1000,selection(live));
  runGuard(restored,['a','b']);
  restored.handlers.pagehide();
  restored.handlers.pageshow({persisted:true});
  assert.equal(restored.state.hidden,true);
  assert.equal(restored.state.reloads,1);
});

test('un 503 conserva IDs y solo un catálogo confirmado retira A o vacía la selección',async()=>{
  const page=browser(1000,[{id:'a',name:'retirado',url:'https://a.invalid'},{id:'b',name:'vigente'}]);
  const active=await detailBank(true);
  active.state.now=active.manifest.lease.deadline;
  const expired=await active.handler.fetch(new Request(hosts[2]+'/'),active.runtime);
  assert.equal(expired.status,503);
  const html=await expired.text();
  runInNewContext(html.match(/<script>([\s\S]+?)<\/script>/)[1],page.world);
  assert.deepEqual(selection(page),[{id:'a'},{id:'b'}]);
  assert.equal(page.storage.has('StudIAMatch_courses_cache'),false);
  runGuard(page,['b']);
  assert.deepEqual(selection(page),[{id:'b'}]);
  const empty=await detailBank(false);
  const missing=await empty.handler.fetch(new Request(hosts[2]+detailPath),empty.runtime);
  runInNewContext((await missing.text()).match(/<script>([\s\S]+?)<\/script>/)[1],page.world);
  assert.equal(page.storage.has('StudIAMatch_compare_list'),false);
});

test('Worker generado vincula la referencia al permiso, cierra sin puerto y al vencer',async()=>{
  const {handler,runtime,state,manifest}=await detailBank(true);
  const origin='https://certificacion.studiamatch.com';
  const [tag]=Object.keys(manifest.offers);
  const call=(reference=tag,site=origin)=>handler.fetch(new Request(site+'/api/informacion',{
    method:'POST',headers:{origin,'Content-Type':'application/json','CF-Connecting-IP':'127.0.0.1'},
    body:JSON.stringify({email:'consulta@example.invalid',consent:'informacion-v1',reference})}),runtime);
  assert.equal((await call()).status,503);
  let records=0;
  Object.assign(runtime,{RESEND_API_KEY:'ejemplo-local',INFORMATION_FROM:'aviso@example.invalid',
    INFORMATION_ADMIN:'admin@example.invalid',INFORMATION:{quota:()=>true,
      record:({offer,id})=>{records++;assert.equal(offer.reference,tag);return id;},claim:()=>null,finish:()=>{}}});
  assert.equal((await call(tag,'https://otro.invalid')).status,403);
  assert.equal((await call('e'.repeat(64))).status,409);
  assert.equal((await call()).status,201);
  runtime.INFORMATION.quota=()=>{state.now=manifest.lease.deadline;return true;};
  assert.equal((await call()).status,409);
  assert.equal((await call()).status,409);
  assert.equal(records,1);
  assert.equal(state.calls,0);
});
