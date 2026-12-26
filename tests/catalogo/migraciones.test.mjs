import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { checkCI, plan, verifyHistory } from '../../web/scripts/migraciones.mjs';

const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const base = 'db/h2/editorial.sql';
const history = 'db/migraciones.json';
const h2 = readFileSync(new URL('../../'+base, import.meta.url),'utf8');
const version = '20261226093000_lab';
const up = 'db/migrations/'+version+'.sql';
const down = 'db/migrations/'+version+'.down.sql';
const files = {
  [base]:h2, [up]:'CREATE TABLE lab(id int);', [down]:'DROP TABLE lab;',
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
  issuedAt:now-1000, expiresAt:now+1000,
};
const pro = {...free,branch:'main',issuedAt:now-500,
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
  const pending = evidence({...free,applied:false,history:[]});
  assert.equal(verifyHistory('develop',commit,tree,[],[item],pending,now,true).mode,'FREE');
  assert.throws(()=>check('develop',pending));
  assert.throws(()=>verifyHistory('develop',commit,tree,[],[item],evidence(),now,true));
  assert.throws(()=>verifyHistory('develop',commit,tree,[],[item],evidence({...free,applied:false}),now,true));
  assert.throws(()=>verifyHistory('main',commit,tree,[],[item],evidence(free,{...pro,applied:false,history:[]}),now));
});
