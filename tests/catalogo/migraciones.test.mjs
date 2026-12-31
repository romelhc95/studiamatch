import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { source, confirm } from '../../web/scripts/version-certificacion.mjs';
import { certificationVersion } from '../../db/free-nueva.mjs';
import { targetPlan, fingerprint } from '../../db/ejecutor.mjs';
import { checkCI, classifyChanges, plan, verifyHistory } from '../../web/scripts/migraciones.mjs';

const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const base = 'db/h2/editorial.sql';
const history = 'db/migraciones.json';
const h2 = readFileSync(new URL('../../'+base, import.meta.url),'utf8');
const version = '20261226093000_lab';
const up = 'db/migrations/'+version+'.sql';
const down = 'db/migrations/'+version+'.down.sql';
const files = {
  [base]:h2, [up]:'CREATE TABLE public.programas(id int);', [down]:'DROP TABLE public.programas;',
};
const item = {version, up:digest(files[up]), down:digest(files[down])};
const manifest = migrations => JSON.stringify({format:1,migrations});
const list = content => plan(Object.keys(content), path => content[path]);
const data = {...files,[history]:manifest([item])};
const commit = 'a'.repeat(40);
const tree = 'b'.repeat(40);
const now = 1800000000000;
const schema = digest(JSON.stringify([digest(h2),[item]]));
const free = {
  repository:1510608913, branch:'develop', origin:digest('https://aqrldlmlszjtgpqiegaa.supabase.co'),
  commit, tree, schema, history:[item], compatible:true, approved:true, applied:true,
  baseline:targetPlan('develop',[item]).baseline, phase:'applied',
  issuedAt:now-1000, expiresAt:now+1000,
};
const pro = {...free,branch:'main',issuedAt:now-500,
  baseline:targetPlan('main',[item]).baseline, freeReceipt:digest(JSON.stringify(free)),
  origin:'de15fabd5061bc999401c2e91bd7c5a52573c0220732fbe6c45647a817dfda55'};
function evidence(a = free,b = pro) {
  const env = {};
  for (const [key,value] of [['MIGRACIONES_FREE',a],['MIGRACIONES_PRO',b]]) {
    env[key] = JSON.stringify(value);
    env[key+'_SHA256'] = digest(env[key]);
  }
  return env;
}
const check = (branch,env,time = now) => verifyHistory(branch,commit,tree,[],list(data),env,time);

test('sin DDL se conserva H2 y no se requieren variables de destino', () => {
  const entries = list({[base]:h2,[history]:manifest([]),'tests/pg17/test.sql':'test'});
  for (const branch of ['develop','main']) {
    assert.deepEqual(verifyHistory(branch,commit,tree,[],entries,{},now),
      {mode:'h2-sin-migraciones',schema:digest(h2)});
  }
  assert.throws(()=>verifyHistory('otro',commit,tree,[],entries,{},now));
  assert.throws(()=>list({[base]:h2}));
});
test('SQL sin historial, subida o retorno alterado, duplicados y reescritura detienen', () => {
  for (const patch of [
    {[history]:manifest([])}, {[history]:manifest([item,item])}, {[up]:'otro'}, {[down]:'otro'},
    {[base]:h2+' '}, {'db/otra.sql':'otro'}, {'migrations/suelto.sql':'otro'},
    {'supabase/config.toml':'otro'}, {'supabase/migrations/otro.sql':'otro'},
    {[history]:manifest([{...item,version:'../otro'}])},
    {[up]:'COMMIT;',[history]:manifest([{...item,up:digest('COMMIT;')}])},
    {[up]:'\\i a',[history]:manifest([{...item,up:digest('\\i a')}])},
  ]) assert.throws(()=>list({...data,...patch}));
  const partial = {...data};
  delete partial[down];
  assert.throws(()=>list(partial));
  assert.throws(()=>verifyHistory('develop',commit,tree,[item],[],{},now));
});
test('solo evidencia completa vigente por destino y secuencia Free antes de Pro', () => {
  assert.equal(check('develop',evidence()).mode,'FREE');
  assert.equal(check('main',evidence()).mode,'PRO');
  assert.throws(()=>check('develop',{}));
  assert.throws(()=>check('main',{...evidence(),MIGRACIONES_FREE:''}));
  assert.throws(()=>check('develop',{...evidence(),MIGRACIONES_FREE_SHA256:'0'.repeat(64)}));
  assert.throws(()=>check('develop',evidence(),free.expiresAt));
  for (const patch of [{approved:false},{applied:false},{compatible:false},{schema:'x'},
    {history:[]},{origin:pro.origin},{tree:commit},{commit:tree},{branch:'main'},{repository:1},
    {issuedAt:now+1}]) {
    assert.throws(()=>check('develop',evidence({...free,...patch})));
  }
  assert.throws(()=>check('main',evidence(free,{...pro,issuedAt:free.issuedAt-1})));
  assert.throws(()=>check('main',evidence(free,{...pro,origin:free.origin})));
});
test('rechaza ramas, eventos y repositorios ajenos antes de consultar git', () => {
  const env = {GITHUB_REPOSITORY:'romelhc95/studiamatch', GITHUB_REPOSITORY_ID:'1510608913',
    GITHUB_EVENT_NAME:'push', GITHUB_REF_PROTECTED:'true', GITHUB_REF:'refs/heads/develop',
    BASE_SHA:tree, GITHUB_SHA:commit, TARGET_BRANCH:'develop'};
  for (const patch of [{TARGET_BRANCH:'main'},{TARGET_BRANCH:'demo'},{GITHUB_REF_PROTECTED:'false'},
    {GITHUB_REPOSITORY_ID:'99'},{GITHUB_REPOSITORY:'otro/studiamatch'},{GITHUB_EVENT_NAME:'workflow_dispatch'},
    {BASE_SHA:''},{BASE_SHA:commit},{GITHUB_EVENT_NAME:'pull_request',GITHUB_BASE_REF:'main'}]) {
    assert.throws(()=>checkCI({...env,...patch}),/rama, repositorio o evento/);
  }
});

test('PR exige el historial anterior y permiso para el cambio, entrega exige constancia posterior', () => {
  const {approved,...proof} = free;
  const pending = evidence({...proof,phase:'review',reviewed:true,applied:false,history:[]});
  assert.equal(verifyHistory('develop',commit,tree,[],[item],pending,now,true).mode,'FREE');
  assert.throws(()=>check('develop',pending));
  assert.throws(()=>verifyHistory('develop',commit,tree,[],[item],evidence(),now,true));
  assert.throws(()=>verifyHistory('develop',commit,tree,[],[item],evidence({...free,applied:false}),now,true));
  assert.throws(()=>verifyHistory('main',commit,tree,[],[item],evidence(free,{...pro,applied:false,history:[]}),now));
});

test('un PR sin delta acepta el estado instalado sin permiso nuevo y push exige identidad exacta',()=>{
  const later = 'c'.repeat(40);
  assert.equal(verifyHistory('develop',later,tree,[item],[item],evidence(),now,true).mode,'FREE');
  assert.throws(()=>verifyHistory('develop',later,tree,[item],[item],evidence(),now));
  assert.throws(()=>verifyHistory('develop',later,tree,[item],[item],{},now,true));
  assert.throws(()=>check('develop',evidence({...free,baseline:pro.baseline})));
  assert.throws(()=>check('main',evidence(free,{...pro,freeReceipt:'0'.repeat(64)})));
});
test('el historial por destino solo publica compromisos agregados',()=>{
  assert.equal(targetPlan('develop',[]).count,85);
  assert.equal(targetPlan('main',[]).count,26);
  assert.notEqual(targetPlan('develop',[]).baseline,targetPlan('main',[]).baseline);
  assert.throws(()=>targetPlan('develop',[{version:'20261225020219_old'}]));
  assert.throws(()=>fingerprint([{v:'20261010000000',h:'a'.repeat(64)},{v:'20261010000000',h:'b'.repeat(64)}]));
});
test('solo admite una subida aditiva con retorno inequívoco del mismo objeto',()=>{
  for (const sql of ['DROP TABLE public.otro;', 'DROP TABLE public.programas CASCADE;']) {
    assert.throws(()=>list({...data,[down]:sql,[history]:manifest([{...item,down:digest(sql)}])}));
  }
});

test('propuesta, controles y documentación no inventan versiones',()=>{
  assert.equal(classifyChanges(['db/free-nueva/propuesta/entrada.sql','db/free-nueva/manifiesto.json'],[],[]).kind,'propuesta');
  assert.equal(classifyChanges(['db/migraciones.json'],[item],[item]).kind,'controles');
  assert.equal(classifyChanges(['docs/uso.md'],[item],[item]).history,1);
  assert.throws(()=>classifyChanges(['web/app.js'],[item],[]));
});

test('Git aislado: PR y push distinguen antecedentes, código, documentación, BD y mixto sin omitir recibos',t=>{
  const cwd=mkdtempSync(join(tmpdir(),'sm-ci-'));
  t.after(()=>rmSync(cwd,{recursive:true,force:true}));
  const clean={HOME:cwd,PATH:process.env.PATH,GIT_CONFIG_NOSYSTEM:'1',GIT_TERMINAL_PROMPT:'0'};
  const run=(cmd,args,env={})=>spawnSync(cmd,args,{cwd,encoding:'utf8',env:{...clean,...env}});
  const git=(...args)=>{
    const result=run('git',args);
    assert.equal(result.status,0,result.stderr);
    return result.stdout.trim();
  };
  git('init','-q');
  const save=()=>{
    git('add','-f','.');
    git('-c','user.name=Ensayo','-c','user.email=ci@example.invalid','commit','-qm','simulación');
    return git('rev-parse','HEAD');
  };
  const script='web/scripts/migraciones.mjs';
  const copy=path=>cpSync(new URL('../../'+path,import.meta.url),join(cwd,path),{recursive:true});
  const write=(file,text)=>writeFileSync(join(cwd,file),text);
  for (const path of [script,base,'db/ejecutor.mjs']) copy(path);
  write(history,manifest([]));
  let previous=save();
  function validate(kind,branch='develop',native=false) {
    const head=save(), tree=git('rev-parse','HEAD^{tree}');
    const added=!native && (kind==='bd'||kind==='mixto');
    const hasHistory=added||previousWithDelta;
    for (const pr of [true,false]) {
      const env={GITHUB_REPOSITORY:'romelhc95/studiamatch',GITHUB_REPOSITORY_ID:'1510608913',
        TARGET_BRANCH:branch,BASE_SHA:previous,GITHUB_SHA:head,GITHUB_REF_PROTECTED:'true',
        GITHUB_EVENT_NAME:pr?'pull_request':'push',GITHUB_BASE_REF:branch,
        GITHUB_REF:pr?'refs/pull/1/merge':'refs/heads/'+branch};
      const cli=extra=>run(process.execPath,[script],{...env,...extra});
      let result=cli({});
      assert.match(result.stderr,new RegExp('"kind":"'+kind+'"'));
      if (hasHistory) {
        assert.notEqual(result.status,0);
        const time=Date.now();
        const receipt={...free,commit:head,tree,issuedAt:time-1000,expiresAt:time+60000};
        if (pr && added) {
          delete receipt.approved;
          Object.assign(receipt,{applied:false,reviewed:true,phase:'review',history:[]});
        }
        assert.notEqual(cli(evidence({...receipt,origin:digest('otro-proyecto')})).status,0);
        result=cli(evidence(receipt));
      }
      assert.equal(result.status,0,result.stderr);
      const out=JSON.parse(result.stdout);
      assert.equal(out.changes.kind,kind);
      assert.equal(out.added,Number(added));
      if (native) {
        assert.equal(out.changes.files.certificacion,13);
        assert.equal(out.changes.files.antecedentes,4);
        assert.equal(out.changes.files.propuesta,3);
      }
    }
    previous=head;
    previousWithDelta=hasHistory;
  }
  let previousWithDelta=false;
  copy('db/free-nueva');
  copy('db/free-nueva.mjs');
  copy('db/certificacion');
  copy('web/scripts/version-certificacion.mjs');
  validate('mixto','develop',true);
  const call=extra=>run(process.execPath,['--input-type=module','-e',
    "import {pushVersion} from './web/scripts/migraciones.mjs';console.log(pushVersion(process.env))"],{
      GITHUB_REPOSITORY:'romelhc95/studiamatch',GITHUB_REPOSITORY_ID:'1510608913',
      GITHUB_EVENT_NAME:'push',GITHUB_REF_PROTECTED:'true',GITHUB_REF:'refs/heads/develop',GITHUB_SHA:previous,...extra,
    });
  assert.equal(call({}).stdout.trim(),certificationVersion);
  for (const patch of [{GITHUB_EVENT_NAME:'pull_request'},{GITHUB_REF:'refs/heads/main'},
    {GITHUB_REF_PROTECTED:'false'},{GITHUB_REPOSITORY_ID:'1'},{GITHUB_SHA:commit}]) {
    assert.notEqual(call(patch).status,0);
  }
  const extraPath='db/certificacion/supabase/migrations/20990101000000_extra.sql';
  write(extraPath,'SELECT 1;');
  assert.notEqual(call({}).status,0);
  const current=previous;
  previous=save();
  assert.notEqual(call({}).status,0);
  git('update-ref','HEAD',current);
  previous=current;
  rmSync(join(cwd,extraPath));
  git('add','-A');
  assert.equal(call({}).stdout.trim(),certificationVersion);
  write('README.md','documentación');
  validate('documentacion','main');
  write('web/app.js','// ensayo');
  validate('codigo');
  mkdirSync(join(cwd,'db/migrations'));
  for (const path of [up,down,history]) write(path,data[path]);
  const prior=previous;
  validate('bd');
  previous=prior;
  previousWithDelta=false;
  write('web/app.js','// nueva revisión');
  // El push compara también un intervalo de varios commits. Para probar un PR con
  // ese mismo árbol, el commit de prueba debe tener la base como primer padre.
  git('update-ref','HEAD',prior);
  validate('mixto');
  write('web/app.js','// posterior');
  validate('codigo');
});

test('certificación: pines independientes y forma exacta antes del transporte',async()=>{
  const env={CERT_NUEVA_URL:'https://'+'z'.repeat(20)+'.supabase.co',CERT_NUEVA_PUBLICABLE:'sb_publishable_'+'a'.repeat(32)};
  assert.throws(()=>source({}));
  assert.throws(()=>source(env));
  // Solo esta copia de prueba en memoria sustituye las dos referencias por huellas sintéticas.
  const script=new URL('../../web/scripts/version-certificacion.mjs',import.meta.url);
  const text=readFileSync(script,'utf8').replace('./migraciones.mjs',new URL('./migraciones.mjs',script).href)
    .replace('../../db/free-nueva.mjs',new URL('../../db/free-nueva.mjs',script).href)
    .replace('68d17ce5c633860eddc2808ab10a5f6892252ea196b4093012211906a7087700',digest(env.CERT_NUEVA_URL))
    .replace('b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06',digest(env.CERT_NUEVA_PUBLICABLE));
  const lab=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64'));
  assert.deepEqual(lab.source(env),{url:env.CERT_NUEVA_URL+'/rest/v1/studiamatch_esquema_certificacion?select=version&limit=2',key:env.CERT_NUEVA_PUBLICABLE});
  for (const patch of [{CERT_NUEVA_URL:env.CERT_NUEVA_URL.replace('z','b')},{CERT_NUEVA_URL:env.CERT_NUEVA_URL+'/'},
    {CERT_NUEVA_PUBLICABLE:env.CERT_NUEVA_PUBLICABLE+'x'},{CERT_NUEVA_PUBLICABLE:''}]) {
    assert.throws(()=>lab.source({...env,...patch}));
  }
});

test('versión: GET limitado, dos coincidencias consecutivas, espera y cierre sin datos',async()=>{
  const url='https://ensayo.invalid/rest/v1/studiamatch_esquema_certificacion?select=version&limit=2';
  const ok=JSON.stringify([{version:certificationVersion}]);
  let calls,clock;
  const run=responses=>{
    clock=0;
    calls=0;
    return confirm(certificationVersion,{url,key:'ficticio'},async(target,init)=>{
      assert.equal(target,url);
      assert.equal(init.method,'GET');
      assert.equal(init.credentials,'omit');
      assert.equal(init.redirect,'error');
      assert.equal(init.cache,'no-store');
      assert.deepEqual(init.headers,{apikey:'ficticio',Prefer:'count=exact',Accept:'application/json','Cache-Control':'no-cache'});
      const change=responses[calls++]??{};
      if (change.error) throw new Error('interrupción');
      clock+=change.time??0;
      return {url,redirected:false,status:200,headers:new Headers({'content-type':'application/json; charset=utf-8',
        'content-range':'0-0/1','set-cookie':'omitida',...change.meta}),
        body:new Response(change.text??ok).body,...change};
    },async ms=>{clock+=ms;},()=>clock);
  };
  assert.equal(await run([]),2);
  const old={text:'[{"version":"20261228023127"}]'};
  const profiles={text:'[{"version":"20261228031406"}]'};
  const pilot={text:'[{"version":"20261228144341"}]'};
  await assert.rejects(run([{text:'[{"version":"20261229200357"}]'}]));
  await assert.rejects(run([{text:'[{"version":"20261229214053"}]'}]));
  await assert.rejects(run([{text:'[{"version":"20261230023941"}]'}]));
  await assert.rejects(run([{text:'[{"version":"20261230033611"}]'}]));
  const seed={text:'[{"version":"20261230150016"}]'};
  assert.equal(await run([seed,seed]),4);
  await assert.rejects(run([{},seed]));
  await assert.rejects(run([{},{status:503},seed]));
  await assert.rejects(run(Array(6).fill(seed)));
  const transport={text:'[{"version":"20261229032727"}]'};
  await assert.rejects(run([pilot,pilot]));
  await assert.rejects(run([transport,transport]));
  assert.equal(await run([{status:404},{status:503}]),4);
  await assert.rejects(run([{},pilot]));
  await assert.rejects(run(Array(6).fill(pilot)));
  await assert.rejects(run([old,old]));
  await assert.rejects(run([old,profiles]));
  const flow={text:'[{"version":"20261228045454"}]'};
  await assert.rejects(run([old,profiles,flow]));
  await assert.rejects(run([flow,profiles]));
  await assert.rejects(run(Array(6).fill(flow)));
  await assert.rejects(run([profiles,old]));
  await assert.rejects(run([{},profiles]));
  await assert.rejects(run(Array(6).fill(profiles)));
  await assert.rejects(confirm('20261228031406',{},()=>assert.fail()));
  await assert.rejects(run(Array(6).fill(pilot)));
  assert.equal(calls,1);
  await assert.rejects(run([{},old]));
  assert.equal(calls,2);
  await assert.rejects(run([{},{status:503},old]));
  assert.equal(calls,3);
  assert.equal(await run([{status:404},{},{status:503}]),5);
  await assert.rejects(run(Array(6).fill({status:404})));
  assert.equal(calls,6);
  for (const change of [{text:'[]'},{text:'[{"version":"20261227190040"}]'},{text:'[{"version":"'+certificationVersion+'","otro":0}]'},
    {text:ok+ok},{text:ok+' '.repeat(257)},{text:'['},{url:url+'x'},{redirected:true},{time:50000},{error:true},
    {meta:{'content-range':'0-0/2'}},{meta:{'content-type':'text/html'}},{meta:{location:'/otra'}},
    {status:401},{status:403},{status:429},{status:206}]) {
    await assert.rejects(run([{},change]));
    assert.equal(calls,2);
  }
});
