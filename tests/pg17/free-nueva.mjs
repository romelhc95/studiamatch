import assert from 'node:assert/strict';
import { createHash, randomBytes, randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { lstatSync, readFileSync, readdirSync, mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { bundlePath, inspectBundle, inspectHistory, nativeRoot } from '../../db/free-nueva.mjs';
import {serviceScope,httpsScope} from '../../db/free-nueva/contrato.mjs';
import { privateSQL, receiptSQL, inventorySQL } from '../../db/free-nueva/perfiles.mjs';
import { displayCourse } from '../../web/src/lib/catalog-h2.cjs';
import { evidenceSQL } from '../../web/scripts/evidencia-certificacion.mjs';
import { plan } from '../../web/scripts/migraciones.mjs';

const host = process.env.PGHOST;
assert.match(host, /^\/tmp\/sm-nueva\.[a-zA-Z0-9]{8}$/);
assert.equal(process.env.PGPORT, '55391');
assert.equal(process.env.PGDATABASE, 'catalog_lab');
assert.notEqual(process.getuid(), 0);
const dir = lstatSync(host);
assert.ok(dir.isDirectory() && dir.uid === process.getuid() && (dir.mode & 0o777) === 0o700);
assert.ok(lstatSync(host + '/.s.PGSQL.55391').isSocket());
let database='catalog_lab';
const sql = input => execFileSync('/usr/lib/postgresql/17/bin/psql',
  ['-X','-w','-qAt','-d',database,'-U','postgres','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose'],
  { input, timeout:15000, encoding:'utf8', stdio:['pipe','pipe','pipe'] }).trim();
const denied = (input, code) => assert.throws(() => sql(input), err => err.stderr.includes(code));
assert.equal(sql("SELECT current_setting('listen_addresses')='' AND inet_server_addr() IS NULL AND current_database()='catalog_lab' AND current_user='postgres' AND NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)"),'t');
const sha = s => createHash('sha256').update(s).digest('hex');
const cluster = process.argv[2];
assert.match(cluster, /^sm_lab_[a-f0-9-]{36}$/);
const read = path => readFileSync('../../'+path, 'utf8');
const files = readdirSync('../../db',{recursive:true}).filter(p=>lstatSync('../../db/'+p).isFile()).map(p=>'db/'+p);
const base = 'db/free-nueva/';
const versions = inspectBundle(files,read);
assert.equal(versions.length,21);
const file = row => nativeRoot + 'migrations/' + row.version + '_' + row.name + '.sql';
assert.deepEqual(plan(files,read),JSON.parse(read('db/migraciones.json')).migrations);
for (const path of files.filter(bundlePath)) {
  assert.throws(()=>plan(files,p=>read(p)+(p===path?' ':'')));
  assert.throws(()=>plan(files.filter(p=>p!==path),read));
}
assert.throws(()=>plan([...files,base+'extra.sql'],read));
for (const path of ['migrations/20990101000000_extra.sql','functions/example/index.ts','seed.sql']) {
  assert.throws(()=>plan([...files,nativeRoot+path],read));
}
assert.throws(()=>plan([...files,'supabase/migrations/extra.sql'],read));
const observation = `
  WITH private_tables AS (
    SELECT * FROM pg_class WHERE relnamespace IN (to_regnamespace('catalogo_privado'),to_regnamespace('admin_privado'))
      AND relkind='r'
  ), routines AS (
    SELECT p.* FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='admin_privado' OR
      (n.nspname='public' AND p.proname IN ('admin_signed_rpc','admin_current_user_role'))
  ), admin AS (
    SELECT CASE WHEN to_regnamespace('admin_privado') IS NULL AND NOT EXISTS (SELECT FROM routines)
      AND to_regrole('sm_admin_reader') IS NULL THEN NULL ELSE json_build_object(
      'functions',(SELECT json_agg(json_build_array(p.oid::regprocedure::text,
        encode(sha256(convert_to(pg_get_functiondef(p.oid),'UTF8')),'hex'),pg_get_userbyid(p.proowner),
        (SELECT json_agg(json_build_array(pg_get_userbyid(a.grantor),
            CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,a.privilege_type,a.is_grantable)
            ORDER BY pg_get_userbyid(a.grantee) COLLATE "C",pg_get_userbyid(a.grantor) COLLATE "C")
          FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a),
        (SELECT json_agg(json_build_array(r.rolname,has_function_privilege(r.oid,p.oid,'EXECUTE WITH GRANT OPTION'))
            ORDER BY r.rolname COLLATE "C") FROM pg_roles r WHERE NOT r.rolsuper
            AND has_function_privilege(r.oid,p.oid,'EXECUTE,EXECUTE WITH GRANT OPTION')))
        ORDER BY p.oid::regprocedure::text COLLATE "C") FROM routines p),
      'policies',(SELECT json_agg(json_build_array(p.polrelid::regclass::text,p.polname,p.polcmd,p.polpermissive,
          (SELECT json_agg(CASE WHEN id=0 THEN 'PUBLIC' ELSE pg_get_userbyid(id) END
            ORDER BY pg_get_userbyid(id) COLLATE "C") FROM unnest(p.polroles) id),
          pg_get_expr(p.polqual,p.polrelid,false),pg_get_expr(p.polwithcheck,p.polrelid,false))
          ORDER BY p.polrelid::regclass::text COLLATE "C",p.polname COLLATE "C")
        FROM pg_policy p JOIN private_tables t ON t.oid=p.polrelid),
      'owner',(SELECT NOT (r.rolcanlogin OR r.rolsuper OR r.rolbypassrls OR r.rolcreaterole OR r.rolcreatedb
          OR r.rolinherit OR r.rolreplication) AND r.oid=n.nspowner
        AND NOT has_schema_privilege(r.oid,'public','CREATE')
        AND NOT has_schema_privilege(r.oid,'extensions','USAGE,CREATE')
        AND NOT has_database_privilege(r.oid,current_database(),'CREATE')
        AND NOT EXISTS (SELECT FROM pg_roles x WHERE x.oid<>r.oid AND NOT x.rolsuper
              AND pg_has_role(x.oid,r.oid,'USAGE,SET'))
        AND NOT EXISTS (SELECT FROM private_tables t WHERE t.relnamespace=n.oid AND t.relowner<>r.oid)
        AND NOT EXISTS (SELECT FROM private_tables t WHERE t.relnamespace=n.oid AND
          (NOT has_table_privilege(r.oid,t.oid,'SELECT') OR (t.relname='used_nonces' AND
            (NOT has_table_privilege(r.oid,t.oid,'INSERT') OR NOT has_table_privilege(r.oid,t.oid,'DELETE')))))
        AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
        FROM pg_roles r,pg_namespace n WHERE r.rolname='sm_admin_reader' AND n.nspname='admin_privado'),
      'dependency',EXISTS (SELECT FROM pg_depend d JOIN pg_depend e ON e.objid=d.refobjid
        JOIN pg_extension x ON x.oid=e.refobjid WHERE d.classid='pg_proc'::regclass AND d.refclassid='pg_proc'::regclass
        AND d.objid=to_regprocedure('admin_privado.hmac_sha256(bytea,bytea)') AND d.deptype='n'
        AND d.refobjid=to_regprocedure('extensions.hmac(bytea,bytea,text)') AND e.classid='pg_proc'::regclass
        AND e.refclassid='pg_extension'::regclass AND e.deptype='e' AND x.extname='pgcrypto'
        AND has_function_privilege(to_regrole('sm_admin_reader'),d.refobjid,'EXECUTE')
        AND NOT has_function_privilege(to_regrole('sm_admin_reader'),d.refobjid,'EXECUTE WITH GRANT OPTION')),
      'access',has_schema_privilege('authenticated','public','USAGE')
        AND pg_has_role('authenticator','authenticated','SET') AND NOT pg_has_role('authenticator','authenticated','USAGE')
        AND NOT EXISTS (SELECT FROM private_tables t WHERE t.relnamespace=to_regnamespace('admin_privado')
          AND (NOT has_table_privilege('postgres',t.oid,'SELECT') OR has_table_privilege('postgres',t.oid,
               'SELECT WITH GRANT OPTION,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')))
        AND NOT EXISTS (SELECT FROM private_tables t JOIN pg_attribute a ON a.attrelid=t.oid WHERE a.attacl IS NOT NULL)
        AND NOT EXISTS (SELECT FROM private_tables t,LATERAL aclexplode(t.relacl) a WHERE a.grantee<>t.relowner
          AND NOT (to_regclass('catalogo_privado.pair_event') IS NOT NULL AND t.oid=to_regclass('catalogo_privado.decision')
            AND a.grantee=to_regrole('sm_admin_reader') AND a.privilege_type='SELECT' AND NOT a.is_grantable))
        AND NOT EXISTS (SELECT FROM pg_namespace n,LATERAL aclexplode(n.nspacl) a
                        WHERE n.nspname='admin_privado' AND a.grantee<>n.nspowner)
    ) END AS data
  ), layout AS (
    SELECT json_build_object('names',coalesce(json_agg(oid::regclass::text ORDER BY oid::regclass::text COLLATE "C"),'[]'),
      'inventory',CASE WHEN count(*)>=7 THEN ${inventorySQL} END, 'serviceScope',CASE WHEN count(*) IN (28,30,31,32,35,36) THEN ${httpsScope} WHEN count(*)=26 THEN ${serviceScope} END,
      'tables',count(*),'forced',count(*) FILTER (WHERE relrowsecurity AND relforcerowsecurity),
      'admin',(SELECT data FROM admin),
      'anonSchemaMarker',EXISTS (SELECT FROM pg_class m WHERE m.oid=to_regclass('public.studiamatch_esquema_certificacion')
        AND has_table_privilege('anon',m.oid,'SELECT')
        AND NOT EXISTS (SELECT FROM aclexplode(m.relacl) a WHERE a.grantee<>m.relowner AND
          (a.grantee<>'anon'::regrole OR a.privilege_type<>'SELECT' OR a.is_grantable))),
      'anonMarker',EXISTS (SELECT FROM pg_class m WHERE m.oid=to_regclass('public.studiamatch_version_certificacion')
        AND has_table_privilege('anon',m.oid,'SELECT')
        AND NOT EXISTS (SELECT FROM aclexplode(m.relacl) a WHERE a.grantee<>m.relowner AND
          (a.grantee<>'anon'::regrole OR a.privilege_type<>'SELECT' OR a.is_grantable))),
      'adminRpc',to_regprocedure('public.admin_signed_rpc(text,jsonb,text)') IS NOT NULL,
      'privateAccess',EXISTS (SELECT FROM private_tables c CROSS JOIN pg_roles r
        WHERE r.rolname IN ('anon','authenticated','service_role','authenticator','supabase_storage_admin','supabase_realtime_admin')
          AND (has_schema_privilege(r.oid,c.relnamespace,'USAGE,CREATE')
          OR has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))),
      'views',(SELECT coalesce(json_object_agg(c.relname,json_build_object('columns',c.relnatts,
        'contract', (SELECT encode(sha256(convert_to('['||string_agg(
                   '['||to_json(a.attname)::text||','||to_json(format_type(a.atttypid,a.atttypmod))::text||']',
                   ',' ORDER BY a.attnum)||']','UTF8')),'hex') FROM pg_attribute a
                   WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped),
        'definition',encode(sha256(convert_to(pg_get_viewdef(c.oid,false),'UTF8')),'hex'),
        'barrier',c.reloptions @> ARRAY['security_barrier=true'],'invoker',c.reloptions @> ARRAY['security_invoker=true'])), '{}')
        FROM pg_class c WHERE c.relnamespace='public'::regnamespace AND c.relkind='v')
      ) AS data FROM private_tables
  )
  SELECT json_build_object('layout',(SELECT data FROM layout),'target','Free-nueva','project',encode(sha256(convert_to(current_setting('cluster_name'),'UTF8')),'hex'),
    'total',count(*),'history',coalesce(json_agg(json_build_object('version',version,'name',name,
    'statements',cardinality(statements),'bytes',octet_length(statements[1]),'sha256',encode(sha256(convert_to(statements[1],'UTF8')),'hex'))
    ORDER BY version),'[]')) FROM supabase_migrations.schema_migrations;`;
const snapshot = () => JSON.parse(sql(`BEGIN READ ONLY; SET LOCAL search_path=pg_catalog; ${observation} ROLLBACK;`));
const inspect = (obs=snapshot())=>inspectHistory(files,read,sha(cluster),obs);
const observe = () => sql(`BEGIN READ ONLY;
  SELECT jsonb_agg(jsonb_build_array(version,xmin,ctid) ORDER BY version) FROM supabase_migrations.schema_migrations;
  SELECT jsonb_agg(jsonb_build_array(oid,relname,relowner,relacl,xmin) ORDER BY oid) FROM pg_class
    WHERE relnamespace IN ('public'::regnamespace,'catalogo_privado'::regnamespace,'admin_privado'::regnamespace);
  SELECT jsonb_agg(m ORDER BY oid) FROM pg_auth_members m;
  SELECT jsonb_agg(p ORDER BY oid) FROM pg_policy p;
  ROLLBACK;`);
// Solo en el doble local: el proveedor simulado registra exactamente el original
// como única sentencia, dentro de la transacción y antes de su COMMIT.
function applyNext(row, fault=false, native004=false) {
  assert.equal(inspect().pending[0],row.version);
  const text=read(file(row));
  const native=versions.indexOf(row)>=3;
  assert.ok((native ? text.startsWith('DO $certificacion$') : text.endsWith('COMMIT;\n')) && !text.includes('$history$'));
  const recorded=native004 && native ? text.slice(0,-2) : text;
  const txn=(native ? 'BEGIN;\n'+text : text.slice(0,-8))+`
    INSERT INTO supabase_migrations.schema_migrations(version,name,statements)
      VALUES ('${row.version}','${row.name}',ARRAY[$history$${recorded}$history$]);
    ${fault?'SELECT 1/0;':''}
    COMMIT;`;
  if (fault) denied(txn,'22012');
  else sql(txn);
}
assert.equal(inspect().state,'initial');
for (const row of versions.slice(0,3)) {
  const before=snapshot();
  applyNext(row,true);
  assert.deepEqual(snapshot(),before);
  applyNext(row);
  assert.equal(inspect().state,'partial');
  assert.deepEqual(inspect().pending,versions.slice(versions.indexOf(row)+1).map(r=>r.version));
  assert.throws(()=>applyNext(row));
  console.log('OK rollback, prefijo, alta y rechazo de repetición',row.version);
}
const end=observe();
const exact=snapshot();
// Solo en el clúster efímero. Cada cambio se observa tras recuperar los permisos
// de instalación y se revierte en la misma conexión sin tocar el historial.
function modified(mutation, useOwner=true) {
  const change=useOwner ? `
    GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_admin_reader;
    ${mutation}
    SET LOCAL ROLE NONE;
    REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;` : mutation;
  return JSON.parse(sql(`BEGIN; SET LOCAL search_path=pg_catalog; ${change} ${observation} ROLLBACK;`));
}
function rejectDrift(label, mutation, useOwner) {
  const obs=modified(mutation,useOwner);
  assert.deepEqual(obs.history,exact.history);
  assert.equal(obs.layout.admin.functions.length,2);
  assert.equal(obs.layout.admin.policies.length,5);
  assert.notDeepEqual(obs.layout.admin,exact.layout.admin);
  // El contrato anterior solo veía la firma, las cantidades y el acceso de API.
  assert.deepEqual({...obs.layout,admin:exact.layout.admin},exact.layout);
  assert.throws(()=>inspect(obs),/incompatible/);
  assert.deepEqual(snapshot(),exact);
  console.log('OK 002 rechazo y rollback con recuentos 2/5:',label);
}
const rpc='public.admin_signed_rpc(text,jsonb,text)';
const helper='admin_privado.hmac_sha256(bytea,bytea)';
rejectDrift('definición RPC',`ALTER FUNCTION ${rpc} SECURITY INVOKER;`);
rejectDrift('cuerpo auxiliar',`CREATE OR REPLACE FUNCTION admin_privado.hmac_sha256(bytea,bytea)
  RETURNS bytea LANGUAGE SQL SECURITY INVOKER STRICT SET search_path=pg_catalog, pg_temp RETURN NULL::bytea;`);
rejectDrift('EXECUTE delegado',`GRANT EXECUTE ON FUNCTION ${rpc} TO authenticated WITH GRANT OPTION;`);
rejectDrift('receptor RPC',`REVOKE EXECUTE ON FUNCTION ${rpc} FROM authenticated;
  GRANT EXECUTE ON FUNCTION ${rpc} TO anon;`);
rejectDrift('EXECUTE auxiliar',`GRANT EXECUTE ON FUNCTION ${helper} TO authenticated;`);
rejectDrift('EXECUTE heredado','GRANT authenticated TO anon WITH INHERIT TRUE;',false);
rejectDrift('lectura del dueño','REVOKE SELECT ON admin_privado.memberships FROM sm_admin_reader;');
for (const [name,table,expr] of [
  ['role_read','memberships','USING (false)'],
  ['key_read','signing_keys','TO authenticated'],
  ['nonce_expire','used_nonces','USING (expires_at < clock_timestamp())'],
  ['nonce_read','used_nonces','USING (false)'],
  ['nonce_use','used_nonces','WITH CHECK (false)'],
]) rejectDrift(name,`ALTER POLICY ${name} ON admin_privado.${table} ${expr};`);
// La recreación equivalente cambia el OID de la política, no su contrato.
assert.deepEqual(modified(`
  DROP POLICY role_read ON admin_privado.memberships;
  CREATE POLICY role_read ON admin_privado.memberships FOR SELECT TO sm_admin_reader USING (true);
`),exact);
for (const i of [0,1]) {
  const obs=structuredClone(exact);
  obs.layout.admin.functions[i][1]=sha('definición distinta');
  assert.throws(()=>inspect(obs));
}
for (const key of Object.keys(exact.layout.admin)) {
  const obs=structuredClone(exact);
  delete obs.layout.admin[key];
  assert.throws(()=>inspect(obs));
}
assert.deepEqual(inspect().pending,versions.slice(3).map(x=>x.version));
assert.equal(observe(),end);
console.log('OK 002 conforme tras las reversiones, mismas ACL, políticas e historial');


assert.equal(observe(),end);
for (const patch of [{total:85},{total:26},{target:'Pro'},{project:sha('otro')},
    {history:exact.history.toReversed()},{history:[...exact.history,exact.history[0]],total:4}]) {
  assert.throws(()=>inspect({...exact,...patch}));
}
for (const change of [{names:[]},{forced:5},{adminRpc:false},{privateAccess:true},{views:{}}]) {
  assert.throws(()=>inspect({...exact,layout:{...exact.layout,...change}}));
}
for (const key of ['columns','definition','contract','invoker','barrier']) {
  const obs=structuredClone(exact);
  obs.layout.views.categories[key]=null;
  assert.throws(()=>inspect(obs));
}
assert.throws(()=>inspect({...exact,history:[],total:0}));
for (const key of ['version','name','statements','sha256']) {
  const obs=structuredClone(exact);
  obs.history[2][key]=null;
  assert.throws(()=>inspect(obs));
}
sql("UPDATE supabase_migrations.schema_migrations SET statements[1]=statements[1]||' ' WHERE version='20261227190040'");
const drift=snapshot();
denied(read(base+'propuesta/003_procedencia.sql'),'Historial previo incompatible');
denied(read(file(versions[3])),'Historial previo incompatible');
assert.throws(()=>inspect());
assert.deepEqual(snapshot(),drift);
// Restitución solo del defecto sintético, nunca desde el plan.
sql("UPDATE supabase_migrations.schema_migrations SET statements[1]=left(statements[1],-1) WHERE version='20261227190040'");
assert.deepEqual(snapshot(),exact);
console.log('OK segunda lectura sin DDL ni registro, rechazo de deriva sin reparación y separación de 85/26');

function closed(tables) {
  const state=sql(`BEGIN READ ONLY;
    SET LOCAL search_path=pg_catalog;
    SELECT count(*),count(*) FILTER (WHERE relrowsecurity AND relforcerowsecurity)
    FROM pg_class WHERE relkind='r' AND relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace);
    SELECT count(*) FROM pg_class c CROSS JOIN pg_roles r
    WHERE c.relkind='r' AND c.relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace)
      AND r.rolname IN ('anon','authenticated','service_role','authenticator','supabase_storage_admin','supabase_realtime_admin')
      AND (has_schema_privilege(r.oid,c.relnamespace,'USAGE,CREATE')
      OR has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'));
    SELECT count(*) FROM pg_policy WHERE polrelid IN
       (SELECT oid FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace);
    SELECT count(*) FROM pg_policy WHERE polrelid IN
       (SELECT oid FROM pg_class WHERE relnamespace='admin_privado'::regnamespace);
    SELECT count(*) FROM pg_roles WHERE rolname IN ('sm_catalog_owner','sm_admin_reader')
      AND NOT rolcanlogin AND NOT rolbypassrls AND NOT pg_has_role(oid,'SET') AND NOT pg_has_role(oid,'USAGE');
    SELECT (SELECT count(*) FROM admin_privado.memberships),(SELECT count(*) FROM admin_privado.signing_keys),
      (SELECT count(*) FROM admin_privado.used_nonces),(SELECT count(*) FROM auth.users);
    SELECT relname,relnatts,encode(sha256(convert_to(pg_get_viewdef(oid,false),'UTF8')),'hex') FROM pg_class
      WHERE relnamespace='public'::regnamespace AND relkind='v' AND relowner='sm_catalog_owner'::regrole
        AND reloptions @> ARRAY['security_invoker=true','security_barrier=true'] ORDER BY relname;
    SET LOCAL ROLE anon;
    SELECT (SELECT count(*) FROM public.courses_public_effective),(SELECT count(*) FROM public.institutions),
      (SELECT count(*) FROM public.categories);
    ROLLBACK;`);
  // Definiciones de 001b cotejadas por el verificador de catálogo, independientes del historial.
  assert.deepEqual(state.split('\n'),[`${tables}|${tables}`,'0','0','5','2','0|0|0|0',
    'categories|2|60596c16559977e31c26096b7f8a6105f0d8436e75b5be3ff90e8da3257f25f0',
    'courses_public_effective|28|e3791a350459452cf763f5d50f6a5698fe38166934df4fdcdc31c58eef3b7ec6',
    'institutions|3|e3fa417180ceded93731c572de3a0fb72d67d8b16d5edb991941c754b8c702b9','0|0|0']);
  const current=snapshot();
  assert.deepEqual(current.history,exact.history);
  assert.deepEqual(current.layout.admin,exact.layout.admin);
}
closed(6);
console.log('OK 6/6 RLS forzada, 5 políticas Admin, ninguna cuenta, vistas 28/3/2 exactas, anon vacío');
// Copia independiente desde 002 para mantener el ensayo de la propuesta en su prefijo original.
const beforeClone=observe();
function copy002(name) {
  execFileSync('/usr/lib/postgresql/17/bin/createdb',
    ['-w','-U','supabase_admin','-T','catalog_lab','-O','postgres',name],{timeout:15000});
  database=name;
  assert.deepEqual(snapshot(),exact);
}
copy002('version_lab');
const [marker,privateVersion,flow,pilot,https,canonical,types,quality,weekly,orders,night,visibility,inspection,sources,catalog,monitor,enrichment,publication]=versions.slice(3);
const initial=observe();
applyNext(marker,true);
assert.equal(observe(),initial);
assert.deepEqual(snapshot(),exact);
denied(`BEGIN;
  GRANT sm_catalog_owner TO postgres WITH INHERIT FALSE, SET TRUE;
  SET LOCAL ROLE sm_catalog_owner;
  ALTER VIEW public.categories SET (security_invoker=false);
  SET LOCAL ROLE NONE;
  ${read(file(marker))}`,'Esquema de certificación incompatible');
assert.deepEqual(snapshot(),exact);
applyNext(marker);
const ready=snapshot();
assert.deepEqual(ready.history.slice(0,3),exact.history);
assert.deepEqual(inspect(ready),{state:'partial',count:4,pending:[privateVersion.version,flow.version,pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
assert.deepEqual(ready.layout.admin,exact.layout.admin);
assert.equal(sql(`BEGIN READ ONLY; SET LOCAL ROLE anon;
  SELECT version FROM public.studiamatch_version_certificacion;
  SELECT (SELECT count(*) FROM public.institutions),(SELECT count(*) FROM public.categories),
    (SELECT count(*) FROM public.courses_public_effective);
  ROLLBACK;`),marker.version+'\n0|0|0');
assert.equal(sql(`SELECT count(*) FROM pg_depend d JOIN pg_rewrite r ON d.objid=r.oid
  WHERE d.classid='pg_rewrite'::regclass AND d.refclassid='pg_class'::regclass AND d.refobjid<>r.ev_class
    AND r.ev_class='public.studiamatch_version_certificacion'::regclass;`),'0');
assert.equal(sql(`SELECT has_table_privilege('anon','public.studiamatch_version_certificacion',
  'SELECT WITH GRANT OPTION,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN');`),'f');
denied('SET ROLE authenticated; SELECT * FROM public.studiamatch_version_certificacion;','42501');
const committed=observe();
assert.throws(()=>applyNext(marker));
assert.deepEqual(inspect().pending,[privateVersion.version,flow.version,pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]);
assert.equal(observe(),committed);
assert.throws(()=>inspect(modified('REVOKE SELECT ON public.studiamatch_version_certificacion FROM anon;',false)));
assert.throws(()=>inspect(modified(`CREATE OR REPLACE VIEW public.studiamatch_version_certificacion
  WITH (security_invoker=true,security_barrier=true) AS SELECT 'anterior'::text AS version;`,false)));
assert.deepEqual(snapshot(),ready);
// 004 original y representación nativa acreditada. No recortar otras sentencias.
applyNext(privateVersion,true);
assert.deepEqual(snapshot(),ready);
applyNext(privateVersion);
const template005=snapshot();
assert.deepEqual(inspect(),{state:'partial',count:5,pending:[flow.version,pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
applyNext(flow);
const template006=snapshot();
assert.deepEqual(inspect().pending,[pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]);
copy002('replay_lab');
applyNext(marker,false,true);
const registered=snapshot();
assert.equal(registered.history[3].bytes,3838);
assert.deepEqual(inspect(registered).pending,[privateVersion.version,flow.version,pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]);
for (const patch of [{bytes:3839},{sha256:sha(read(file(marker)).slice(0,-1))},{statements:2}]) {
  const obs=structuredClone(registered);
  Object.assign(obs.history[3],patch);
  assert.throws(()=>inspect(obs));
}
const frozen004=observe();
denied(`BEGIN; UPDATE supabase_migrations.schema_migrations SET statements[1]=statements[1]||' ' WHERE version='${marker.version}';
 ${read(file(privateVersion))}`,'Historial previo incompatible');
assert.equal(observe(),frozen004);
applyNext(privateVersion,false,true);
const frozen005=observe();
const counters=()=>sql(`SELECT count(*) FROM pg_attribute WHERE attrelid='catalogo_privado.courses'::regclass
  AND attname IN ('view_count','comparison_count') AND NOT attisdropped`);
assert.equal(counters(),'2');
function ownerChange(sqlText) {
  return `GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_catalog_owner; ${sqlText}
    SET LOCAL ROLE NONE; REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;`;
}
for (const [change,why] of [
  [ownerChange(`CREATE POLICY temporal ON catalogo_privado.categories FOR INSERT TO sm_catalog_owner WITH CHECK (true);
    INSERT INTO catalogo_privado.categories VALUES(gen_random_uuid(),'Sintética');
    DROP POLICY temporal ON catalogo_privado.categories;`),'las siete tablas vacías'],
  ['CREATE TEMP VIEW dependiente AS SELECT view_count,comparison_count FROM catalogo_privado.courses;',
    'Contadores con dependencias'],
  [ownerChange('ALTER TABLE catalogo_privado.courses ALTER COLUMN view_count SET DEFAULT 101;'),
    'Inventario privado incompatible'],
  [ownerChange('GRANT SELECT ON catalogo_privado.institutions TO anon;'),'Inventario privado incompatible'],
  [`UPDATE supabase_migrations.schema_migrations SET statements[1]=statements[1]||' ' WHERE version='${privateVersion.version}';`,
    'Historial previo incompatible'],
]) {
  denied(`BEGIN; ${change} ${read(file(flow))}`,why);
  assert.equal(observe(),frozen005);
}

assert.deepEqual(snapshot().layout,template005.layout);
denied(`BEGIN; ${read(file(flow)).replace('  CREATE TABLE admin_privado.access_audit',
  "  RAISE EXCEPTION 'Fallo tras retiro de columnas'; CREATE TABLE admin_privado.access_audit")}`,'Fallo tras retiro de columnas');
assert.equal(counters(),'2');
assert.equal(observe(),frozen005);
applyNext(flow,true);
assert.equal(counters(),'2');
assert.equal(observe(),frozen005);
assert.deepEqual(inspect().pending,[flow.version,pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]);
const early=profileCut();
denied(privateSQL(early,sha(early)),'Carga privada rechazada');
assert.equal(JSON.parse(sql(receiptSQL(sha(early)))).verified,false);
assert.equal(sql('SELECT version FROM public.studiamatch_version_certificacion'),privateVersion.version);
console.log('OK 005 guardas de vacío, privilegios e historial, 006 fallida conserva 005 y bloquea carga y recibo');
assert.equal(observe(),frozen005);
applyNext(flow,false,true);
const installed=snapshot();
assert.equal(counters(),'0');
assert.deepEqual(template005.layout.admin,exact.layout.admin);
for(const [base,other] of [[template005,installed],[installed,template005]]) {
  const swapped=structuredClone(base);
  swapped.layout.admin=other.layout.admin;
  assert.throws(()=>inspect(swapped));
}
for (const mutation of [
  "ALTER POLICY audit_emit ON admin_privado.access_audit WITH CHECK(true);",
  "ALTER TABLE admin_privado.memberships DISABLE TRIGGER verify_parent;",
  "ALTER TABLE admin_privado.memberships DISABLE TRIGGER z_record_parent;",
  "GRANT EXECUTE ON FUNCTION admin_privado.record_cascade() TO authenticated;",
]) {
  const drift=modified(mutation);
  assert.notEqual(drift.layout.inventory,installed.layout.inventory);
  assert.throws(()=>inspect(drift));
}
assert.deepEqual(snapshot(),installed);
console.log('CA4 contratos 002–005 y 006 separados, rechazadas deriva de política, concesión y ambos disparadores');
function fields(expected) {
  const columns=sql(`SELECT n.nspname,c.relname,a.attnum,a.attname,format_type(a.atttypid,a.atttypmod),NOT a.attnotnull
    FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
    JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
    WHERE n.nspname IN ('catalogo_privado','admin_privado') AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
    ORDER BY n.nspname COLLATE "C",c.relname COLLATE "C",a.attnum`).split('\n');
  assert.equal(columns.length,expected);
  for(const field of ['roi_months','expected_monthly_salary']) {
    assert.ok(columns.some(row=>row.includes('|courses|') && row.includes('|'+field+'|')));
  }
  console.log('Inventario PG17',JSON.stringify(columns));
}
fields(241);
console.log('OK contadores privados, deriva y dependencia rechazadas, rollback conserva ambos y 006 deja 241 campos');
assert.deepEqual(installed.history.slice(0,4),registered.history);
assert.deepEqual(installed.layout,template006.layout);
assert.deepEqual(inspect(),{state:'partial',count:6,pending:[pilot.version,https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
assert.throws(()=>applyNext(privateVersion));
assert.throws(()=>applyNext(flow));
assert.equal(sql(`SELECT count(*) FROM pg_proc p CROSS JOIN pg_roles r
  WHERE pronamespace='catalogo_privado'::regnamespace AND r.rolname IN
    ('anon','authenticated','service_role','authenticator','supabase_storage_admin','supabase_realtime_admin')
    AND (p.prosecdef OR has_function_privilege(r.oid,p.oid,'EXECUTE'))`),'0');
assert.equal(installed.layout.names.length,24);
const inventory=sql(`SELECT c.relnamespace::regnamespace::text,c.relname,c.relowner::regrole::text,
    c.relrowsecurity AND c.relforcerowsecurity
    FROM pg_class c WHERE c.relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace)
    AND relkind='r' ORDER BY c.relnamespace::regnamespace::text COLLATE "C",c.relname COLLATE "C";`);
assert.deepEqual(inventory.split('\n'),installed.layout.names.map(name=>
  name.replace('.','|')+'|'+(name.startsWith('admin_privado.')?'sm_admin_reader':'sm_catalog_owner')+'|t'));
assert.equal(sql(`SELECT count(*) FROM pg_proc WHERE pronamespace='catalogo_privado'::regnamespace
  AND NOT prosecdef AND NOT has_function_privilege('sm_admin_reader',oid,'EXECUTE')`),'14');
assert.equal(sql(`SELECT has_schema_privilege('sm_admin_reader','catalogo_privado','USAGE')
  OR has_table_privilege('sm_admin_reader','catalogo_privado.decision','REFERENCES')
  OR has_schema_privilege('sm_catalog_owner','admin_privado','USAGE')`),'f');
console.log('Inventario 006, SHA-256',installed.layout.inventory,'\n'+inventory);
for (const name of installed.layout.names) {
  assert.equal(sql('SELECT count(*) FROM '+name),'0',name);
}
assert.equal(sql('BEGIN READ ONLY; SET LOCAL ROLE anon; SELECT version FROM public.studiamatch_version_certificacion; ROLLBACK;'),flow.version);
console.log('OK 004 archivo y sentencia de 3838 bytes, deriva bloqueada, 005 y 006, rollback, bloqueo previo y versión anon',flow.version);

// Probar el operador sin poblar la instalación que recibe los 28 pares.
execFileSync('/usr/lib/postgresql/17/bin/createdb',
  ['-w','-U','supabase_admin','-T',database,'-O','postgres','access_lab'],{timeout:15000});
await import('./ca4.mjs');
assert.deepEqual(snapshot(),installed);

// El corte se genera exclusivamente en PG17 con material ficticio y UUID estables.
function profileCut(label='Perfil',dmc=false) {
  return sql(`WITH src AS (SELECT n,md5('laboratorio'||n)::uuid id FROM generate_series(1,28) n)
    SELECT jsonb_build_object(
      'institutions',jsonb_agg(jsonb_build_object('id',id,'name','${label} '||n,'slug',CASE WHEN ${dmc} AND n=3 THEN 'dmc' ELSE 'ejemplo-'||n END,
        'website_url',CASE WHEN ${dmc} AND n=3 THEN 'https://dmc.pe/' WHEN ${dmc} AND n=12 THEN 'https://posgrado.utec.edu.pe/'
        WHEN ${dmc} AND n=5 THEN 'https://www.datapath.ai/'
        WHEN ${dmc} AND n=2 THEN 'https://dos.invalid/' WHEN ${dmc} AND n=4 THEN 'https://spa.invalid/' ELSE 'https://ejemplo.invalid/'||n END) ORDER BY id),
      'profiles',jsonb_agg(jsonb_build_object(
        'institution_id',id,'site_type',CASE WHEN NOT ${dmc} THEN 'ensayo' WHEN n=3 THEN 'ecommerce'
          WHEN n BETWEEN 4 AND 11 OR n BETWEEN 20 AND 22 THEN 'spa_js_heavy' ELSE 'traditional_ssr' END,'discovery_mode','manual',
        'seed_urls',CASE WHEN ${dmc} AND n=3 THEN
          '["https://dmc.pe/uno","https://dmc.pe/categoria-producto/cursos/","https://dmc.pe/dos","https://dmc.pe/tres"]'::jsonb
          WHEN ${dmc} AND n=2 THEN '["https://dos.invalid/lista"]'::jsonb
          WHEN ${dmc} AND n=4 THEN '["https://spa.invalid/lista"]'::jsonb
          WHEN ${dmc} AND n=12 THEN '["https://posgrado.utec.edu.pe/cursos"]'::jsonb
          WHEN ${dmc} AND n=5 THEN '["https://www.datapath.ai/rutas/bootcamp-data-engineer"]'::jsonb
          WHEN n<=19 THEN (SELECT jsonb_agg('https://ejemplo.invalid/'||n||'/'||k ORDER BY k)
          FROM generate_series(1,50) k) ELSE '[]'::jsonb END,
        'exclusion_patterns',CASE WHEN n%2=0 THEN '[]'::jsonb ELSE '{"ruta":[]}'::jsonb END,
        'catalog_url_patterns','[]'::jsonb,'catalog_link_selector',CASE WHEN n>24 THEN '.ejemplo' END,
        'catalog_max_pages',10,'catalog_scroll_iterations',0,'popup_close_selectors','[]'::jsonb,
        'detail_wait_ms',1500,'section_keywords','{}'::jsonb,'field_defaults','{}'::jsonb,
        'section_mode_map','{}'::jsonb,'section_course_type_map','{}'::jsonb,
        'title_prefix_removals','[]'::jsonb,'title_split_separators','[]'::jsonb,
        'price_regex',CASE WHEN n>24 THEN '[0-9]+' END,'duration_regex',CASE WHEN n>24 THEN 'horas' END,
        'max_courses_per_run',100,'allowed_url_patterns','[]'::jsonb,
        'noise_patterns','[]'::jsonb,'field_selectors','{"description_long":".texto","description":".principal","price":{"selector":".precio","transform":"price_to_float","confidence":"alta"}}'::jsonb,
        'label_selectors','{"description_label":".etiqueta","Costo":{"container":".importe","field":"price","transform":"price_to_float","confidence":"media"}}'::jsonb,
        'url_type_rules','[]'::jsonb) ORDER BY id)) FROM src;`);
}
// Corte canónico exclusivamente sintético, independiente del lote de destino.
const raw=profileCut('Perfil',true);
assert.equal(Buffer.byteLength(early),61520);
assert.equal(sha(early),'283045ddb91ba66d2451350aa662adc80de3d903bc1b924bd6db55ade85e0c16');
const synthetic=JSON.parse(raw);
assert.ok(synthetic.institutions.every(i=>Object.keys(i).length===4));
assert.ok(synthetic.profiles.every(p=>Object.keys(p).length===25));
const pin=sha(raw);
const invalid=[
  d=>{d.staging=[];}, d=>{d.courses=[];}, d=>{d.categories=[];}, d=>{d.users=[];},
  (_,i)=>{i.slug='h3req1-test-fixture-20261026';}, (_,i)=>{i.official_website='https://ejemplo.invalid';},
  (_,i)=>{i.contact_email=null;}, (_,i)=>{i.status='active';}, (_,i)=>{i.is_active=false;},
  (_,i,p)=>{p.institution_id='00000000-0000-0000-0000-000000000000';},
  (_,i,p)=>{p.detail_wait_ms=2**31;}, (_,i,p)=>{p.catalog_max_pages=1.5;},
  (_,i,p)=>{p.notes='ensayo';}, (_,i,p)=>{p.seed_urls=null;}, (_,i,p)=>{delete p.price_regex;},
  (_,i,p)=>{p.exclusion_patterns='valor';}, (_,i,p)=>{p.field_defaults={contact_email:null};},
  (_,i)=>{i.type='Otro';}, (_,i)=>{i.region=null;}, (_,i,p)=>{p.max_consecutive_errors=5;},
  (_,i,p)=>{p.extraction_confidence={};}, (_,i,p)=>{p.extraction_transforms={};},
  (d,i,p)=>{Object.assign(i,{official_website:null,type:'Otro',region:null});
    Object.assign(p,{max_consecutive_errors:5,extraction_transforms:{},extraction_confidence:{}});},
  (_,i,p)=>{p.field_selectors.price.contact_email=null;}, (_,i,p)=>{p.label_selectors.Costo.captcha=true;},
  (_,i,p)=>{p.field_selectors.price.transform='javascript:';}, (_,i,p)=>{p.label_selectors.Costo.confidence='x@ejemplo.invalid';},
  (_,i,p)=>{p.extraction_transforms={script:'texto'};}, (_,i,p)=>{p.url_type_rules=[{proxy:true}];},
  (_,i,p)=>{p.field_selectors={campo:'<script></script>'};}, d=>{d.profiles.pop();},
  d=>{d.institutions.reverse();}, d=>{d.profiles.reverse();}, d=>{d.profiles.forEach(p=>p.seed_urls=[]);},
];
for (const [field,name] of [['field_selectors','description'],['label_selectors','description_label']]) {
  invalid.push((_,i,p)=>{p[field][name]='<script>texto</script>';},
    (_,i,p)=>{p[field][name]={script:'texto'};},(_,i,p)=>{p[field].script='texto';});
}
for (const change of invalid) {
  const data=JSON.parse(raw);
  change(data,data.institutions[0],data.profiles[0]);
  const bad=JSON.stringify(data);
  assert.throws(()=>privateSQL(bad,sha(bad)));
}
assert.throws(()=>privateSQL(raw,sha('distinto')));
assert.throws(()=>receiptSQL(''));
const proof=hash=>JSON.parse(sql(`BEGIN READ ONLY; ${receiptSQL(hash)}; ROLLBACK;`));
const untouched=observe();
assert.equal(sql(`SELECT count(*), count(*) FILTER(WHERE atttypid='jsonb'::regtype),
    count(*) FILTER(WHERE atttypid='int4'::regtype),
    count(*) FILTER(WHERE atttypid='text'::regtype),
    count(*) FILTER(WHERE atttypid='jsonb'::regtype AND NOT attnotnull)
  FROM pg_attribute WHERE attrelid='catalogo_privado.institution_profiles'::regclass AND attnum>0 AND NOT attisdropped;`),
  '26|15|4|5|14');
const physical=()=>sql(['institutions','institution_profiles'].map(t=>
  `SELECT md5(coalesce(jsonb_agg(jsonb_build_array(x,xmin,ctid) ORDER BY ctid)::text,'')) FROM catalogo_privado.${t} x;`).join('\n'));
const before=physical();
const loadOnce=privateSQL(raw,pin);
assert.ok(Buffer.byteLength(loadOnce)<=98304);
const rollback=bad=>{
  assert.notEqual(raw,bad);
  denied(privateSQL(bad,sha(bad)),'Carga privada rechazada');
  assert.equal(physical(),before);
  assert.equal(observe(),untouched);
};
// Clave duplicada, slug repetido y error tras el segundo INSERT. Ni siquiera quedan las instituciones.
rollback(raw.replace('"profiles":','"profiles": [], "profiles":'));
rollback(raw.replaceAll('"slug": "ejemplo-2"','"slug": "ejemplo-1"'));
denied(loadOnce.replace('DROP POLICY carga ON catalogo_privado.institution_profiles;', 'RAISE EXCEPTION \'corte de prueba\';'),'Carga privada rechazada');
denied(loadOnce.replaceAll('{"is_active":false}','{"is_active":true}'),'Carga privada rechazada');
assert.equal(physical(),before);
assert.equal(observe(),untouched);
assert.equal(proof(pin).verified,false);
const nullable=raw.replaceAll('"catalog_url_patterns": []','"catalog_url_patterns": null')
  .replaceAll('"field_defaults": {}','"field_defaults": null');
assert.notEqual(nullable,raw);
assert.equal(JSON.parse(sql(`BEGIN; ${privateSQL(nullable,sha(nullable))} ${receiptSQL(sha(nullable))}; ROLLBACK;`)).verified,true);
assert.equal(physical(),before);
sql(loadOnce);
const expected={institutions:28,profiles:28,seeded:19,unseeded:9,pairs:28,courses:0,categories:0,sha256:pin,verified:true};
assert.deepEqual(proof(pin),expected);
assert.equal(proof(sha('otro')).verified,false);
assert.equal(sql(`SELECT count(*) FILTER(WHERE field_selectors#>>'{price,transform}'='price_to_float'),
  count(*) FILTER(WHERE label_selectors#>>'{Costo,confidence}'='media'),
  count(*) FILTER(WHERE catalog_link_selector IS NULL AND price_regex IS NULL AND duration_regex IS NULL),
  count(*) FILTER(WHERE i.is_active OR p.is_active) FROM catalogo_privado.institutions i
  JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id;`),'28|28|24|0');
const unchanged=physical();
sql(loadOnce);
assert.equal(physical(),unchanged);
const conflict=profileCut('Diferente',true);
assert.equal(proof(sha(conflict)).verified,false);
denied(privateSQL(conflict,sha(conflict)),'Carga privada rechazada');
assert.equal(physical(),unchanged);
assert.deepEqual(proof(pin),expected);
assert.equal(observe(),untouched);
assert.deepEqual(snapshot(),installed);
assert.equal(sql(`BEGIN READ ONLY; SET LOCAL ROLE anon;
  SELECT (SELECT count(*) FROM public.institutions),(SELECT count(*) FROM public.categories),
         (SELECT count(*) FROM public.courses_public_effective); ROLLBACK;`),'0|0|0');
for (const role of ['anon','authenticated','service_role']) {
  for(const table of ['catalogo_privado.institution_profiles','admin_privado.information_requests','admin_privado.notification_outbox']){
    denied(`SET ROLE ${role}; SELECT count(*) FROM ${table};`,'42501');
  }
}
console.log('OK validación de entrada, casos rechazados',invalid.length,'JSONB nulos, exclusiones array/objeto, duplicado y rollback');
console.log('OK carga única, 28 pares inactivos 19+9, sin cursos ni categorías, 24/24 RLS, anon 0/0/0, sin reescritura, conflicto rechazado, bytes JSON/SQL',Buffer.byteLength(raw),Buffer.byteLength(loadOnce));
// Alteraciones reversibles con el contenido de los 28 pares idéntico.
// Exigir el mismo cierre en inspección, conciliación y entrada de escritura.
const adminChange=stmt=>ownerChange(stmt).replaceAll('sm_catalog_owner','sm_admin_reader');
const schemaDrift=[
  adminChange('GRANT SELECT(contact_email) ON admin_privado.information_requests TO authenticated;'),
  adminChange('ALTER TABLE admin_privado.notification_outbox DISABLE TRIGGER delivery;'),
  ownerChange('GRANT EXECUTE ON FUNCTION catalogo_privado.request_information(uuid,uuid,bigint,bigint,bytea,text,text,timestamptz) TO anon;'),
  ownerChange('CREATE TABLE catalogo_privado.otra (id int);'),
  ownerChange('GRANT SELECT(name) ON catalogo_privado.institutions TO anon;'),
  ownerChange('GRANT EXECUTE ON FUNCTION catalogo_privado.agreed(bigint) TO authenticated;'),
  ownerChange('CREATE POLICY otra ON catalogo_privado.edition FOR SELECT USING (true);'),
  ownerChange('ALTER TABLE catalogo_privado.edition NO FORCE ROW LEVEL SECURITY;'),
  ownerChange('ALTER TABLE catalogo_privado.observation DISABLE TRIGGER terminal;'),
  ownerChange('CREATE TRIGGER extra BEFORE INSERT ON catalogo_privado.institutions FOR EACH ROW EXECUTE FUNCTION catalogo_privado.immutable();'),
  ownerChange('CREATE FUNCTION catalogo_privado.otra() RETURNS integer LANGUAGE sql RETURN 1;'),
  ownerChange('CREATE OR REPLACE FUNCTION catalogo_privado.agreed(eid bigint) RETURNS uuid LANGUAGE sql RETURN NULL::uuid;'),
  'GRANT sm_catalog_owner TO postgres WITH INHERIT FALSE, SET TRUE GRANTED BY postgres;',
  `CREATE OR REPLACE VIEW public.studiamatch_version_certificacion WITH (security_invoker=true,security_barrier=true)
    AS SELECT '${privateVersion.version}'::text AS version;`,
  `INSERT INTO supabase_migrations.schema_migrations VALUES ('20990101000000','extra',ARRAY['extra']);`,
  `UPDATE supabase_migrations.schema_migrations SET statements[1]=statements[1]||' ' WHERE version='${flow.version}';`,
];
for (const change of schemaDrift) {
  const altered=modified(change,false);
  assert.throws(()=>inspect(altered));
  assert.equal(JSON.parse(sql(`BEGIN; ${change} ${receiptSQL(pin)}; ROLLBACK;`)).verified,false);
  denied(`BEGIN; ${change} ${loadOnce}`,'Carga privada rechazada');
  assert.equal(physical(),unchanged);
}
console.log('OK derivas rechazadas en inspección, comprobante y carga',schemaDrift.length);
// El recibo de perfiles no acredita el contenido de las demás tablas.
function checkEmptyRemainder(){
  const rest=installed.layout.names.filter(n=>!['catalogo_privado.institutions','catalogo_privado.institution_profiles'].includes(n));
  assert.equal(rest.length,22);
  const measure=rest.map(n=>'SELECT count(*) FROM '+n+';').join('\n');
  assert.deepEqual(sql('BEGIN READ ONLY; '+measure+' ROLLBACK;').split('\n'),rest.map(()=>'0'));
}
checkEmptyRemainder();
// Una fila fuera de los directorios no varía el recibo. El control de datos es independiente.
const outside=sql(`BEGIN; ${ownerChange(`
  CREATE POLICY prueba ON catalogo_privado.flow_control FOR INSERT TO sm_catalog_owner WITH CHECK (true);
  INSERT INTO catalogo_privado.flow_control(station,max_attempts,budget) VALUES('FG1',1,1);
  DROP POLICY prueba ON catalogo_privado.flow_control;`)}
  SELECT count(*) FROM catalogo_privado.flow_control;
  ${receiptSQL(pin)}; ROLLBACK;`).split('\n');
assert.equal(outside[0],'1');
assert.deepEqual(JSON.parse(outside[1]),expected);
console.log('OK recibo de pares idéntico con fila ajena en control, revertida. Se exigen conteos independientes');
// El banco simula transporte, permiso y archivos Next. Las filas se leyeron dentro
// de la transacción de flujo.sql, antes de revertirla, con la consulta parametrizada real.
async function checkExport(cuts) {
  const {course,institution,category,approval,round,capture,rawHash,revisionHash,draftHash}=cuts.referencia;
  const [first]=cuts.inicial;
  assert.equal(first.monitor,null);
  assert.equal(first.binding.decision.approval,approval);
  assert.equal(first.binding.decision.round,round);
  assert.equal(first.binding.initial.round,round);
  assert.equal(first.binding.initial.capture,capture);
  assert.equal(first.binding.initial.rawHash,rawHash);
  assert.equal(first.binding.decision.digest,revisionHash);
  assert.notEqual(draftHash,revisionHash);
  assert.deepEqual(first.projection,[course,institution,category]);
  assert.equal(Object.keys(course).length,28);
  assert.equal(course.name,'Revisión del editor');
  assert.equal(course.view_count,null);
  assert.equal(course.comparison_count,null);
  const key='sb_publishable_'+'x'.repeat(24);
  const script=new URL('../../web/scripts/certificacion.mjs',import.meta.url);
  const code=readFileSync(script,'utf8').replaceAll('import.meta.url',JSON.stringify(script.href))
    .replace(/from '([.][^']+)'/g,(_,path)=>"from '"+new URL(path,script).href+"'")
    .replace('b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06',sha(key));
  const {readFree,confirmFree,prepareExport,detailArtifacts,headers}=await import(
    'data:text/javascript;base64,'+Buffer.from(code+'\nexport {headers};').toString('base64'));
  const origin='https://qulwlgpjoqkkwzinqsjh.supabase.co';
  const route='courses/'+institution.slug+'/'+course.slug+'/index.html';
  const sha256=sha(JSON.stringify([course,institution,category],(_,item)=>item&&typeof item==='object'&&!Array.isArray(item)
    ? Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b,'en'))) : item));
  assert.equal(new Set([sha256,revisionHash,rawHash]).size,3);
  // Permiso sintético independiente de la respuesta del lector, fijado para la primera revisión.
  const grant={id:course.id,edition:'1',revision:1,start:course.start_date,zone:'America/Lima',
    url:course.url,is_mock_data:false,route,sha256,
    initial:{capture,round,rawHash,http:200,at:cuts.referencia.captured,until:cuts.referencia.expires},
    decision:{approval,round,digest:revisionHash,publication:'approved',at:cuts.referencia.decided,until:cuts.referencia.until}};
  const commit='a'.repeat(40);
  const iso=t=>new Date(t).toISOString().slice(0,19)+'Z';
  function config(entry) {
    const permit=JSON.stringify({origin,version:1,since:iso(Date.now()-60000),until:iso(Date.now()+172800000),approved:[entry]});
    return {CERT_NUEVA_URL:origin,CERT_NUEVA_PUBLICABLE:key,CERT_NUEVA_KEY_SHA256:sha(key),
      CERT_NUEVA_VERSION:'1',CERT_NUEVA_PERMISO:permit,CERT_NUEVA_PERMISO_SHA256:sha(permit),
      CF_PAGES:'1',CF_PAGES_BRANCH:'develop',CF_PAGES_COMMIT_SHA:commit,CF_PAGES_URL:'https://studiamatch-certificacion-git.pages.dev',
      CERTIFICACION_MODO:'free',CERT_PERIMETRO:'verificado'};
  }
  const env=config(grant);
  const send=async url=>{
    const target=new URL(url);
    assert.equal(target.origin,origin);
    const row={courses_public_effective:course,institutions:institution,categories:category}[target.pathname.split('/').at(-1)];
    return {url,status:200,redirected:false,json:async()=>[row],headers:new Headers({'content-range':'0-0/1'})};
  };
  const query=rows=>async (statement,params)=>{
    assert.equal(statement,evidenceSQL);
    assert.deepEqual(params,[[approval]]);
    return rows;
  };
  const initial=await readFree(env,send,Date.now(),query(cuts.inicial));
  assert.deepEqual(initial.selected.courses,[course]);
  await confirmFree(env,send,initial.snapshot,query(cuts.inicial));
  const monitored=await readFree(env,send,Date.now(),query(cuts.vigente));
  await assert.rejects(confirmFree(env,send,initial.snapshot,query(cuts.vigente)),/Catálogo modificado/);
  const files=new Map(['index.html','index.txt','__next._full.txt','__next._tree.txt',
    '__next.courses.$d$institution.$d$slug.__PAGE__.txt'].map(n=>[route.replace('index.html',n),Buffer.from('ficha')]));
  const id='certificacion-'+commit+'-'+randomUUID();
  for(const catalog of [initial,monitored]){
    const dir=mkdtempSync(join(host,'export-'));
    const put=(file,text)=>{
      mkdirSync(dirname(join(dir,file)),{recursive:true});
      writeFileSync(join(dir,file),text);
    };
    put('_headers',headers);
    for(const [name,bytes] of files) put(name,bytes);
    const html='<head><meta name="robots" content="noindex,nofollow"></head>';
    for(const name of ['compare','courses','terminos','privacidad','404','_not-found']) put(name+'/index.html',html);
    put('404.html',html);
    put('index.html',html+'Certificación · Free '+id+' '+course.id);
    const display={...displayCourse(course),institution_slug:institution.slug,institution_name:institution.name,category:category.name};
    put('index.txt','1:'+JSON.stringify([0,0,0,{children:[0,0,0,{initialCourses:[display]}]}]));
    const ld={'@type':'Course',name:course.name,provider:{name:institution.name},url:course.url,offers:{price:course.price_pen}};
    put(route,html+'<script type="application/ld+json">'+JSON.stringify(ld)+'</script>');
    // La aprobación sigue cubriendo los 28 campos. La portada solo lleva la proyección pública.
    assert.equal(Object.keys(course).length,28);
    const page=readFileSync(join(dir,'index.txt'),'utf8');
    for(const altered of [{...display,roi_months:null},{...display,name:'Otra ficha'}]){
      put('index.txt',page.replace(JSON.stringify(display),JSON.stringify(altered)));
      assert.throws(()=>prepareExport(dir,catalog,id,env),/Datos de portada discordantes/);
    }
    put('index.txt',page);
    const prepared=prepareExport(dir,catalog,id,env);
    const worker=prepared.artifacts['_worker.js'];
    assert.ok(prepared.files.get(route).toString().includes('sm-info-'+course.id));
    for(const secret of [approval,round,capture,rawHash,revisionHash,draftHash]){
      assert.ok(!worker.includes(secret) && !Array.from(prepared.files.values()).some(bytes=>bytes.includes(secret)));
    }
  }
  const end=Math.floor(cuts.vigente[0].monitor.until/1000);
  assert.throws(()=>detailArtifacts(files,monitored,id,env,end),/Evidencia de ficha vencida/);
  for(const point of ['404','410','503','vencida','retirada','sin_reaparicion','baja']){
    assert.deepEqual(cuts[point],[]);
    await assert.rejects(readFree(env,send,Date.now(),query(cuts[point])),/Evidencia privada/);
    await assert.rejects(confirmFree(env,send,monitored.snapshot,query(cuts[point])),/Evidencia privada/);
  }
  for(const change of [{revision:2,decision:{...grant.decision,digest:draftHash}},
    {initial:{...grant.initial,rawHash:revisionHash}},{decision:{...grant.decision,digest:sha256}},
    {initial:{...grant.initial,round:approval}},{initial:undefined,fg3:cuts.vigente[0].monitor}])
    await assert.rejects(readFree(config({...grant,...change}),send,Date.now(),query(cuts.inicial)));
  console.log('OK export 006: 28 campos, tres huellas, revisión 1 antes de FG3 y con 200 posterior, plazo de monitor en Worker');
  console.log('OK rechazo de borrador 2, incoherencia, retirada, 404/410/503, caducidad, baja y 200 sin republicación');
}

const queryCut=`PREPARE consulta(uuid[],text) AS
  SELECT jsonb_build_object('point',$2,'data',coalesce(jsonb_agg(q),'[]'::jsonb)) FROM (${evidenceSQL}) q;`;
const lines=sql(read('tests/pg17/flujo.sql').replace('-- CONSULTA_PRIVADA_006',queryCut)).split('\n');
const outcomes=lines.pop();
await checkExport(Object.fromEntries(lines.map(line=>{const {point,data}=JSON.parse(line);return [point,data];})));
assert.equal(outcomes,'1|3|2|3|1|2|1|1');
console.log('Dentro del ROLLBACK, perfiles activos, ediciones, 200 FG2, aprobaciones, solicitudes, avisos, bajas, acuses',outcomes);
checkEmptyRemainder();
console.log('OK 005 rechaza ambas activaciones, un par sintético en ROLLBACK, 28 pares intactos y otras 22 relaciones vacías');
console.log('OK reanudación por manifiesto y recibo sin repetir ni reiniciar cuota, último 200 vencido y vigencia de la decisión');
console.log('OK solo running, permiso vigente y segundo actor, cierre, pausa, circuito, primera admisión, captura 200 anterior a dos revisiones');
console.log('OK solicitud + dos avisos, fallo del segundo, dedupe, reserva única, acuse incierto y conciliación, retiro y FG3 bloquean');
assert.deepEqual(snapshot(),installed);
assert.equal(physical(),unchanged);
assert.deepEqual(proof(pin),expected);
console.log('OK FG1 sin alta, FG2 inicial, fecha/huella/actor/URL/caducidad rechazados, borrador y retiro, FG3 503, 404/410, 259199 y 259200 activos, 259201 baja, auditoría y recibo atómicos, otra URL intacta y sin reaparición');
database='catalog_lab';
assert.equal(observe(),beforeClone);
const draft=name=>read(base+'propuesta/'+name+'.sql');
const schema=draft('003_procedencia');
const prior=observe();
sql(schema.replace(/COMMIT;\s*$/, 'ROLLBACK;'));
assert.equal(observe(),prior);
sql(schema);
closed(8);
const fixture=read('tests/pg17/corte-sintetico.sql');
const stage=draft('entrada')+fixture;
const load=draft('importar');
// Simula la referencia de un productor independiente antes de cargar el corte.
const cut=patch=>sql(stage+patch+`
  SELECT encode(sha256(convert_to(jsonb_build_array(
    (SELECT jsonb_agg(i ORDER BY id) FROM sm_institutions i),
    (SELECT jsonb_agg(k ORDER BY id) FROM sm_categories k),
    (SELECT jsonb_agg(c ORDER BY id) FROM sm_courses c),
    (SELECT jsonb_agg(e ORDER BY edition_id) FROM sm_editions e))::text,'UTF8')),'hex');
  ROLLBACK;`);
const delivery=(patch='',pin=cut(patch))=>{
  assert.match(pin,/^[a-f0-9]{64}$/);
  return stage+patch+"\nINSERT INTO sm_cut VALUES ('"+pin+"');\n"+load;
};
const counts=()=>sql(`SELECT (SELECT count(*) FROM catalogo_privado.institutions),
 (SELECT count(*) FROM catalogo_privado.categories),(SELECT count(*) FROM catalogo_privado.courses),
 (SELECT count(*) FROM catalogo_privado.course_origin),(SELECT count(*) FROM catalogo_privado.course_editions);`);
const clean=observe();
denied(stage+"UPDATE sm_courses SET url=NULL WHERE slug='programa-1';",'23514');
denied(stage+"UPDATE sm_courses SET url='https://catalogo.invalid/2' WHERE slug='programa-1';",'23505');
for (const [patch,code] of [
  ["DELETE FROM sm_categories WHERE id=md5('k2')::uuid;",'23503'],
  ["UPDATE sm_institutions SET is_mock_data=true WHERE slug='institucion-2';",'23503'],
  ["UPDATE sm_courses SET editorial_status='published' WHERE slug='programa-1';",'42501'],
  ["UPDATE sm_courses SET slug='programa-1' WHERE slug='programa-13';",'23505'],
  ["INSERT INTO sm_editions VALUES (md5('e')::uuid,md5('c352')::uuid,'2030-05-01',true,'pending_review',NULL,1,false);",'23503'],
]) {
  denied(delivery(patch),code);
  assert.equal(counts(),'0|0|0|0|0');
  assert.equal(observe(),clean);
}
denied(delivery("DELETE FROM sm_courses WHERE slug='programa-1';",cut('')),'Corte incompleto');
assert.equal(counts(),'0|0|0|0|0');
console.log('OK rollback atómico de relaciones huérfanas, simulación, publicación, rutas duplicadas, edición ajena y recorte');
// Ediciones solo si tienen identidad y fecha propias. No se mantienen en el caso de 104 sin edición.
const editions=`INSERT INTO sm_editions VALUES
  (md5('e1')::uuid,md5('c1')::uuid,'2030-04-01',false,'withdrawn','2029-01-01Z',2,false),
  (md5('e2')::uuid,md5('c1')::uuid,'2030-05-01',true,'pending_review',NULL,1,false),
  (md5('e3')::uuid,md5('c1')::uuid,'2030-06-01',true,'pending_review',NULL,1,true);`;
denied(delivery(editions.replace('pending_review','published')),'42501');
denied(delivery(editions+"UPDATE sm_courses SET is_active=false WHERE slug='programa-1';"),'Edición activa');
assert.equal(counts(),'0|0|0|0|0');
sql(delivery(editions).replace(/COMMIT;\s*$/, `
  SELECT count(DISTINCT course_id),count(*),count(*) FILTER (WHERE editorial_status='withdrawn'),
    count(*) FILTER (WHERE is_active AND editorial_status='pending_review') FROM catalogo_privado.course_editions;
  ROLLBACK;`)).split('\n').forEach(row=>assert.equal(row,'1|2|1|1'));
assert.equal(counts(),'0|0|0|0|0');
console.log('OK dos ediciones del mismo UUID, retirada independiente y pendiente, simulada excluida');
const batch=delivery();
const rows=()=>sql(['institutions','categories','courses','course_origin','course_editions'].map(table=>
  `SELECT md5(coalesce(jsonb_agg(jsonb_build_array(t,xmin,ctid) ORDER BY ctid)::text,'')) FROM catalogo_privado.${table} t;`).join('\n'));
sql(batch);
assert.equal(counts(),'29|21|104|104|0');
assert.equal(sql(`SELECT count(*) FILTER (WHERE is_active AND c.start_date IS NULL),
  count(*) FILTER (WHERE NOT is_active),count(*) FILTER (WHERE o.editorial_status='pending_review'),
  count(*) FILTER (WHERE c.id IN (SELECT md5('c'||n)::uuid FROM generate_series(105,352)n))
  FROM catalogo_privado.courses c JOIN catalogo_privado.course_origin o ON o.course_id=c.id;`),'54|50|104|0');
// Contraste independiente contra la fila completa, sin usar la lista del INSERT.
assert.equal(sql(stage+`
  SELECT count(*) FROM sm_courses s JOIN catalogo_privado.courses d USING(id)
    WHERE NOT s.is_mock_data AND to_jsonb(d)=
      to_jsonb(s)-ARRAY['is_mock_data','is_active','editorial_status','withdrawn_at'];
  SELECT count(DISTINCT institution_id),count(DISTINCT category_id),count(DISTINCT url),
    count(start_date),count(*) FILTER(WHERE price_pen IS NULL),count(*) FILTER(WHERE price_pen=0),
    count(*) FILTER(WHERE mode='Virtual' AND description_long LIKE E'%\\nLínea %')
    FROM catalogo_privado.courses;
  SELECT url,price_pen,roi_months,view_count,comparison_count FROM catalogo_privado.courses WHERE slug='programa-1';
  ROLLBACK;`),'104\n12|13|104|3|34|35|104\nhttps://catalogo.invalid/1|120.50|3.25|1|2');
console.log('OK 104 x 28 campos, URL, 12 instituciones y 13 categorías vinculadas, texto multilinea, 3 fechas, 34 null, 35 ceros');
const after=rows();
sql(batch);
assert.equal(rows(),after);
for (const edit of ["name='Cambió'","url='https://otra.invalid/'","mode=NULL","description_long='Otro'",
    "price_pen=NULL","start_date='2026-01-01'","roi_months=0"]) {
  denied(delivery("UPDATE sm_courses SET "+edit+" WHERE slug='programa-1';"),'Conflicto');
}
// Alteración solo en destino, preservando ambas huellas de origen. Se revierte al fallar el cotejo.
const tamper=`
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  CREATE POLICY solo_prueba ON catalogo_privado.courses TO sm_catalog_owner USING(true);
  UPDATE catalogo_privado.courses SET duration=NULL WHERE slug='programa-1';
  DROP POLICY solo_prueba ON catalogo_privado.courses;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
`;
denied(batch.replace(load,tamper+load),'Conflicto');
assert.equal(rows(),after);
assert.equal(observe(),clean);
closed(8);
console.log('OK 29 instituciones, 21 categorías, 352 entradas, 248 simuladas excluidas, 54 activas sin fecha + 50 inactivas pendientes');
console.log('OK dos pasadas, mismas filas/xmin/ctid, conflicto bloqueado, 0 ediciones inferidas, anon vacío, 8/8 RLS');

// 007 añade cinco grupos NOLOGIN al clúster. Ejecutar después de comprobar la inmutabilidad de la base hermana.
database='replay_lab';
// Partir dos veces del mismo 011. Solo el arranque de este clúster efímero puede copiarlo.
function copy011(run) {
  assert.equal(database,'replay_lab');
  assert.equal(inspect().count,11);
  execFileSync('/usr/lib/postgresql/17/bin/createdb',
    ['-w','-U','supabase_admin','-T',database,'-O','postgres','weekly_lab'],{timeout:15000});
  database='weekly_lab';
  try {run();} finally {database='replay_lab';}
}
await (await import('./operacion.mjs')).testPilot({sql,copy011,sha,denied,read,applyNext,inspect,snapshot,modified,pin,pilot,https,canonical,types,quality,weekly,orders,night,visibility,inspection,sources,catalog,monitor,enrichment,publication,receiptSQL,physical,unchanged});
