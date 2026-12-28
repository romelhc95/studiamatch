import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { lstatSync, readdirSync, readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { classifyChanges, plan } from '../../web/scripts/migraciones.mjs';
import { change, contract, deltaFor, execute, fingerprint, forecast, histories, versionDelta } from '../../db/ejecutor.mjs';

const root = fileURLToPath(new URL('../../',import.meta.url));
const read = path => readFileSync(root+path,'utf8');
const hash = data => createHash('sha256').update(data).digest('hex');
const bin = '/usr/lib/postgresql/17/bin/';
const {PGHOST:host,PGUSER:owner,PGPORT:port} = process.env;
const mode = 'PG17-LAB';
const now = 1800000000000;
const branches = ['develop','main'];
const names = {develop:'lab_free',main:'lab_pro'};
const events = data => console.log(JSON.stringify(data));

assert.match(host,/^\/tmp\/h2\.[a-zA-Z0-9]{8}$/);
assert.equal(port,'55417');
assert.equal(process.env.PGDATABASE,'postgres');
assert.notEqual(process.getuid(),0);
const directory = lstatSync(host);
const socket = lstatSync(host+'/.s.PGSQL.55417');
assert.ok(directory.isDirectory() && directory.uid===process.getuid() &&
  (directory.mode & 0o777)===0o700 && socket.isSocket() && socket.uid===process.getuid());
function client(name,tool,args,input) {
  assert.ok(['postgres',...Object.values(names)].includes(name));
  return execFileSync(bin+tool,args,{
    input,encoding:'utf8',timeout:15000,stdio:[input?'pipe':'ignore','pipe','pipe'],
    env:{PATH:'/usr/bin:/bin',HOME:'/tmp',TZ:'UTC',LC_ALL:'C',PGHOST:host,PGPORT:port,PGUSER:owner,
      PGDATABASE:name,PGCONNECT_TIMEOUT:'3',PGOPTIONS:'-c statement_timeout=10000 -c lock_timeout=1500'},
  });
}
const sql = (db,query) => client(db,'psql',['-X','-qAt','-w','-v','ON_ERROR_STOP=1'],query).trim();
const schema = name => hash(client(name,'pg_dump',['--schema-only','--no-comments','--no-password'])
  .replace(/^\\(?:un)?restrict .+$/gm,''));

function load(files,readFile) {
  return plan(files,readFile).map(entry=>{
    const path = 'db/migrations/'+entry.version;
    return change(entry,readFile(path+'.sql'),readFile(path+'.down.sql'));
  });
}
const paths = ['db/h2/editorial.sql','db/migraciones.json'];
const baseline = hash(read(paths[0]));
const folder = root+'db/migrations';
const files = existsSync(folder) ? readdirSync(folder).map(name=>'db/migrations/'+name) : [];
const changes = load([...paths,...files],read);
const version = '20270101000000_simulacion';
const body = 'CREATE TABLE public.simulacion(id int);';
const inverse = 'DROP TABLE public.simulacion;';
const fixture = {
  [paths[0]]:read(paths[0]), [paths[1]]:JSON.stringify({format:1,migrations:[{version,up:hash(body),down:hash(inverse)}]}),
  ['db/migrations/'+version+'.sql']:body, ['db/migrations/'+version+'.down.sql']:inverse,
};
const simulation = load(Object.keys(fixture),path=>fixture[path]);

function identity(table) {
  return `(
    SELECT json_build_array(d.oid::int,n.oid::int,c.oid::int,c.relowner::int,c.relfilenode::int)
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    JOIN pg_database d ON d.datname=current_database()
    WHERE n.nspname='public' AND c.relname='${table}'
  )`;
}

function definition(table) {
  return `(
  SELECT json_build_object(
    'relation',json_build_array(n.nspname,c.relname,c.relkind,c.relpersistence,
      pg_get_userbyid(c.relowner),c.relispartition,c.relrowsecurity,c.relforcerowsecurity,
      c.relacl,c.reloptions,c.reltablespace::int,am.amname),
    'columns', (SELECT json_agg(json_build_array(a.attnum,a.attname,format_type(a.atttypid,a.atttypmod),
      a.attnotnull,a.atthasdef,a.attidentity,a.attgenerated,a.attisdropped,a.attcollation::int,
      pg_get_expr(ad.adbin,ad.adrelid)) ORDER BY a.attnum)
      FROM pg_attribute a LEFT JOIN pg_attrdef ad ON ad.adrelid=a.attrelid AND ad.adnum=a.attnum
      WHERE a.attrelid=c.oid AND a.attnum>0),
    'constraints',(SELECT coalesce(json_agg(json_build_array(conname,contype,convalidated,
      condeferrable,condeferred,pg_get_constraintdef(oid)) ORDER BY oid),'[]')
      FROM pg_constraint WHERE conrelid=c.oid),
    'indexes',(SELECT coalesce(json_agg(pg_get_indexdef(indexrelid) ORDER BY indexrelid),'[]')
      FROM pg_index WHERE indrelid=c.oid),
    'triggers',(SELECT coalesce(json_agg(pg_get_triggerdef(oid) ORDER BY oid),'[]')
      FROM pg_trigger WHERE tgrelid=c.oid AND NOT tgisinternal)
  )
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  LEFT JOIN pg_am am ON am.oid=c.relam
  WHERE n.nspname='public' AND c.relname='${table}'
)`;
}

function inspect(scope) {
  const objects = scope.changes.map(({table,entry})=>`json_build_object(
    'identity',${identity(table)}, 'contract',${definition(table)},
    'bound',(SELECT object_id FROM public.lab_events WHERE action='apply' AND version='${entry.version}')
  )`);
  return `SELECT json_build_object(
    'target',CASE current_database() WHEN 'lab_free' THEN 'Free' WHEN 'lab_pro' THEN 'Pro' END,
    'history',(SELECT json_agg(json_build_object('v',v,'h',h) ORDER BY v) FROM public.lab_history),
    'versions',(SELECT coalesce(json_agg(json_build_array(version,up_sha,down_sha) ORDER BY version),'[]') FROM public.lab_versions),
    'events',(SELECT coalesce(json_agg(json_build_array(action,version,delta,baseline) ORDER BY position),'[]') FROM public.lab_events),
    'objects',json_build_array(${objects.join(',')})
  )`;
}

function guard(scope, expected, created) {
  const bytes = Buffer.from(JSON.stringify(expected)).toString('hex');
  let value = `convert_from(decode('${bytes}','hex'),'UTF8')::jsonb`;
  if (created!==undefined) {
    const objectId = identity(scope.changes[created].table);
    value = `jsonb_set(jsonb_set(${value},'{objects,${created},identity}',${objectId}::jsonb),
      '{objects,${created},bound}',${objectId}::jsonb)`;
  }
  return `SELECT 1 / (((${inspect(scope)})::jsonb = ${value}) IS TRUE)::int;`;
}

const scopes = {};
const db = scope=>names[scope.branch];
const adapter = {
  read(scope) { return JSON.parse(sql(db(scope),inspect(scope)+';')); },
  other(scope) { return scopes[scope.branch==='develop'?'main':'develop']; },
  transact(scope,before,index,action) {
    const item = scope.changes[index];
    const {table,entry} = item;
    const apply = action==='apply';
    const after = structuredClone(before);
    const event = [action,entry.version,versionDelta(scope,index),scope.base.pairs];
    after.events.push(event);
    if (apply) {
      after.versions.push([entry.version,entry.up,entry.down]);
      after.objects[index].contract = contract(item,owner);
    } else {
      after.versions.pop();
      after.objects[index].contract = null;
      after.objects[index].identity = null;
    }
    const ledger = apply
      ? `INSERT INTO public.lab_versions VALUES ('${entry.version}','${entry.up}','${entry.down}');`
      : `DELETE FROM public.lab_versions WHERE version='${entry.version}';`;
    const lock = apply ? '' : `LOCK TABLE public.${table} IN ACCESS EXCLUSIVE MODE;
      SELECT 1 / (NOT EXISTS (SELECT FROM public.${table}))::int;`;
    sql(db(scope),`BEGIN;
      LOCK TABLE public.lab_history,public.lab_versions,public.lab_events IN EXCLUSIVE MODE;
      ${lock}
      ${guard(scope,before)}
      ${apply ? item.up : item.down}
      ${ledger}
      INSERT INTO public.lab_events VALUES (${after.events.length},'${event.join("','")}',${apply?identity(table):'NULL'});
      ${guard(scope,after,apply?index:undefined)}
      COMMIT;`);
  },
};

function setup(entries) {
  const delta = deltaFor(baseline,entries.map(item=>item.entry));
  const start = {};
  for (const branch of branches) {
    const {count,target} = histories[branch];
    const history = Array.from({length:count},(_,i)=>({
      v:String(20260501000000+i),h:hash(branch+'-'+i),
    }));
    const base = {target,...fingerprint(history)};
    const scope = scopes[branch] = {branch,base,delta,baseline,mode,owner,changes:entries};
    const rows = history.map(({v,h})=>"('"+v+"','"+h+"')").join(',');
    sql('postgres','CREATE DATABASE '+db(scope)+' TEMPLATE postgres;');
    sql(db(scope),`BEGIN;
      CREATE TABLE public.lab_history(v text PRIMARY KEY,h text NOT NULL);
      INSERT INTO public.lab_history VALUES ${rows};
      CREATE TABLE public.lab_events(position integer PRIMARY KEY, action text NOT NULL,version text NOT NULL,
        delta text NOT NULL, baseline text NOT NULL, object_id jsonb, UNIQUE(action,version),
        CHECK ((action='apply' AND object_id IS NOT NULL) OR (action='revert' AND object_id IS NULL)));
      COMMIT;`);
    start[branch] = snapshot(scope);
    assert.equal(forecast(scope,start[branch].state).status,entries.length?'pending':'omit');
  }
  return start;
}

function snapshot(scope) {
  return {state:adapter.read(scope),schema:schema(db(scope))};
}
function request(scope,action,index) {
  const {version} = scope.changes[index].entry;
  const authorization = {
    mode,phase:'write',approved:true,branch:scope.branch,target:scope.base.target,owner,action,version,
    delta:scope.delta,baseline:scope.base.pairs,issuedAt:now-1000,expiresAt:now+1000,
  };
  return {action,version,authorization};
}
const grant = spec => ({exclusive:true,mode,pin:hash(JSON.stringify(spec.authorization))});
function run(scope,action,index=0,port=adapter) {
  const spec = request(scope,action,index);
  return execute(scope,port,spec,grant(spec),now);
}

// Dos consumidores SQL del banco. El anterior sigue leyendo el histórico y
// el candidato exige el objeto nuevo. Ninguno genera constancias de proveedor.
function mixed(scope) {
  const entries=scope.changes.map(item=>item.entry);
  const paths=[...Object.keys(fixture),'web/cliente-de-ensayo.mjs'];
  assert.equal(classifyChanges(paths,[],entries).kind,'mixto');
  const previous=()=>sql(db(scope),'BEGIN READ ONLY; SELECT count(*) FROM public.lab_history; ROLLBACK;');
  assert.equal(previous(),String(scope.base.count));
  let releases=0;
  return {
    get releases() { return releases; },
    release(receipt) {
      // Conexión distinta de la escritura y de la relectura del ejecutor.
      const state=adapter.read(scope);
      assert.equal(forecast(scope,state).status,'omit','BD pendiente');
      assert.deepEqual(receipt,state.events[0],'sin constancia concordante');
      assert.equal(previous(),String(scope.base.count));
      const result=sql(db(scope),`BEGIN READ ONLY;
        SELECT count(*) FROM public.lab_versions v LEFT JOIN public.simulacion s ON s.id=1
        WHERE v.version='${version}' AND s.id IS NULL;
        ROLLBACK;`);
      assert.equal(result,'1');
      releases++;
    },
  };
}

function exercise(start) {
  const free = scopes.develop;
  const pro = scopes.main;
  const app=mixed(free);
  const live=mixed(pro);
  const spec = request(free,'apply',0);
  assert.throws(()=>app.release(),/BD pendiente/);
  assert.throws(()=>forecast({...free,mode:'protected'},start.develop.state),/plan alterado/);
  const altered = structuredClone(start.develop.state);
  altered.history[0].h = hash('otro');
  assert.throws(()=>forecast(free,altered),/deriva histórica/);
  assert.throws(()=>forecast(free,start.main.state),/deriva histórica/);
  const anchor = grant(spec);
  for (const invalid of [null, {...anchor,exclusive:false}, {...anchor,pin:hash('changed')}]) {
    assert.throws(()=>execute(free,adapter,spec,invalid,now),/autorización/);
  }
  const review = {...spec,authorization:{...spec.authorization,phase:'review'}};
  assert.throws(()=>execute(free,adapter,review,grant(review),now),/autorización/);
  assert.throws(()=>execute(free,adapter,spec,anchor,spec.authorization.expiresAt),/caducada/);
  assert.throws(()=>run(pro,'apply'),/falta Free/);
  assert.throws(()=>execute(free,adapter,spec,anchor,now-1001),/caducada/);
  assert.throws(()=>execute(free,adapter,{...spec,authorization:null},anchor,now),/autorización/);
  const noAck = {...adapter,transact(){throw Object.assign(new Error('fallo previo'),{code:'EPIPE'});}};
  assert.throws(()=>run(free,'apply',0,noAck),/inconcluso/);
  assert.deepEqual(snapshot(free),start.develop);
  assert.deepEqual(snapshot(pro),start.main);

  assert.throws(()=>app.release(),/BD pendiente/);
  assert.equal(app.releases,0);
  let commits=0, reads=0, receipt;
  const lost = {
    ...adapter,
    transact(...args) {
      adapter.transact(...args);
      commits++;
      throw Object.assign(new Error('acuse perdido'),{code:'EPIPE'});
    },
    read(scope) {
      const state=adapter.read(scope);
      if (commits) {
        reads++;
        receipt=state.events[0];
      }
      return state;
    },
  };
  assert.equal(run(free,'apply',0,lost).ack,'reconciled');
  assert.equal(commits,1);
  assert.equal(reads,1);
  events({test:'acuse-perdido',commits,reads,reenvios:0});
  assert.throws(()=>app.release(),/sin constancia/);
  assert.throws(()=>app.release([...receipt,'otro']),/sin constancia/);
  assert.equal(app.releases,0);
  app.release(receipt);
  assert.equal(app.releases,1);
  events({test:'mixto-local',commits,reconciliaciones:reads,contratoAnterior:true,
    sinRecibo:0,liberacionesTrasRelectura:app.releases});
  const applied = snapshot(free);
  const second = change({version:'20270101000001_siguiente',up:hash('CREATE TABLE public.siguiente(id uuid);'),
    down:hash('DROP TABLE public.siguiente;')},'CREATE TABLE public.siguiente(id uuid);','DROP TABLE public.siguiente;');
  const extended = {...free,changes:[...free.changes,second]};
  extended.delta = deltaFor(baseline,extended.changes.map(item=>item.entry));
  assert.equal(forecast(extended,adapter.read(extended)).pending,1);
  assert.equal(forecast(free,applied.state).status,'omit');
  assert.throws(()=>run(free,'apply'),/duplicada/);
  assert.deepEqual(snapshot(free),applied);

  const mutations = [
    ['NOT NULL','ALTER TABLE public.simulacion ALTER COLUMN id SET NOT NULL',
      'ALTER TABLE public.simulacion ALTER COLUMN id DROP NOT NULL'],
    ['DEFAULT','ALTER TABLE public.simulacion ALTER COLUMN id SET DEFAULT 1',
      'ALTER TABLE public.simulacion ALTER COLUMN id DROP DEFAULT'],
    ['CHECK','ALTER TABLE public.simulacion ADD CONSTRAINT positivo CHECK(id>0)',
      'ALTER TABLE public.simulacion DROP CONSTRAINT positivo'],
    ['CHECK NOT VALID','ALTER TABLE public.simulacion ADD CONSTRAINT positivo CHECK(id>0) NOT VALID',
      'ALTER TABLE public.simulacion DROP CONSTRAINT positivo'],
    ['UNIQUE','ALTER TABLE public.simulacion ADD CONSTRAINT unico UNIQUE(id)',
      'ALTER TABLE public.simulacion DROP CONSTRAINT unico'],
    ['IDENTIDAD','ALTER TABLE public.simulacion RENAME TO original; CREATE TABLE public.simulacion(id int)',
      'DROP TABLE public.simulacion; ALTER TABLE public.original RENAME TO simulacion'],
  ];
  for (const [kind,modify,restore] of mutations) {
    sql(db(free),'BEGIN;'+modify+';COMMIT;');
    const modified = snapshot(free);
    assert.deepEqual(modified.state.history,applied.state.history);
    assert.deepEqual(modified.state.versions,applied.state.versions);
    assert.deepEqual(modified.state.events,applied.state.events);
    if (kind==='IDENTIDAD') {
      assert.deepEqual(modified.state.objects[0].contract,applied.state.objects[0].contract);
      assert.notDeepEqual(modified.state.objects[0].identity,applied.state.objects[0].identity);
    }
    assert.throws(()=>app.release(receipt),/deriva/);
    assert.equal(app.releases,1);
    assert.throws(()=>run(pro,'apply'),/deriva/);
    assert.throws(()=>run(free,'revert'),/deriva/);
    assert.deepEqual(snapshot(pro),start.main);
    assert.deepEqual(snapshot(free),modified);
    sql(db(free),'BEGIN;'+restore+';COMMIT;');
    assert.deepEqual(snapshot(free),applied);
    events({test:'deriva',kind,escriturasPro:0});
  }
  sql(db(pro),"ALTER TABLE public.lab_events ADD CONSTRAINT failure CHECK(action <> 'apply');");
  const fault = snapshot(pro);
  assert.throws(()=>run(pro,'apply'),error=>error.stderr?.includes('failure'));
  assert.deepEqual(snapshot(pro),fault);
  assert.throws(()=>live.release(receipt),/BD pendiente/);
  assert.equal(live.releases,0);
  events({test:'mixto-fallo-transaccional',liberaciones:live.releases,rollback:true});
  sql(db(pro),'ALTER TABLE public.lab_events DROP CONSTRAINT failure;');
  assert.deepEqual(snapshot(pro),start.main);
  assert.equal(run(pro,'apply').status,'omit');
  assert.throws(()=>run(pro,'apply'),/duplicada/);
  assert.throws(()=>run(free,'revert'),/retorno previo/);
  sql(db(pro),'INSERT INTO public.simulacion VALUES (1);');
  assert.throws(()=>run(pro,'revert'),error=>error.stderr?.includes('division by zero'));
  assert.equal(sql(db(pro),'SELECT count(*) FROM public.simulacion;'),'1');
  sql(db(pro),'DELETE FROM public.simulacion;');
  sql(db(pro),'CREATE VIEW public.dependencia AS SELECT id FROM public.simulacion;');
  assert.throws(()=>run(pro,'revert'),error=>error.stderr?.includes('dependencia'));
  sql(db(pro),'DROP VIEW public.dependencia;');
  events({test:'orden-y-omision',free:1,pro:1,duplicados:2,falloRevertido:true,retornoConDatos:false});
}

function finish(start,entries) {
  for (const branch of ['main','develop']) {
    const scope = scopes[branch];
    for (let i=entries.length-1;i>=0;i--) run(scope,'revert',i);
    const end = snapshot(scope);
    assert.equal(end.schema,start[branch].schema);
    assert.deepEqual(end.state.history,start[branch].state.history);
    assert.deepEqual(end.state.versions,[]);
    assert.equal(end.state.events.length,2*entries.length);
    assert.equal(forecast(scope,end.state).status,entries.length?'reverted':'omit');
    if (entries.length) assert.throws(()=>run(scope,'apply'),/revertida/);
    events({test:'retorno',target:scope.base.target,versions:entries.length,active:0,
      history:end.state.history.length,identical:true});
  }
  for (const name of Object.values(names)) sql('postgres','DROP DATABASE '+name+';');
}

assert.equal(sql('postgres',"SELECT current_database()='postgres' AND inet_server_addr() IS NULL AND current_setting('listen_addresses')='' AND current_setting('server_version_num')::int/10000=17;"),'t');
sql('postgres','CREATE TABLE public.lab_versions(version text PRIMARY KEY,up_sha text NOT NULL,down_sha text NOT NULL);');
const start = setup(simulation);
exercise(start);
finish(start,simulation);
const actual = setup(changes);
for (const branch of branches) {
  const scope = scopes[branch];
  for (let i=0;i<changes.length;i++) run(scope,'apply',i);
  assert.equal(forecast(scope,adapter.read(scope)).status,'omit');
}
finish(actual,changes);
events({test:'manifiesto',versions:changes.length,simulacion:true});
