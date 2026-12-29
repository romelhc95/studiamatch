import assert from 'node:assert/strict';
import {httpsGuard} from '../../db/free-nueva/contrato.mjs';

// Solo en el clúster sin escucha del banco PG17. Nunca suministra claves.
export function transition({sql,inspect,snapshot,stable,applyNext,https,canonical,types,quality,denied,read}) {
  assert.equal(sql("SELECT current_database()='replay_lab' AND current_setting('listen_addresses')='' AND session_user='postgres'"),'t');
  const prior=snapshot(), pairs=stable();
  assert.deepEqual(inspect().pending,[https.version,canonical.version,types.version,quality.version]);
  const text=read('db/certificacion/supabase/migrations/'+https.version+'_'+https.name+'.sql');
  const names=['panel','site','flow','approve','enrol'];
  const members=()=>sql("SELECT md5(string_agg(m::text,'|' ORDER BY oid)) FROM pg_auth_members m");
  const start=members();
  // Instalación sin clientes hasta el último paso. Fallar antes del COMMIT.
  applyNext(https,true,true);
  assert.deepEqual(snapshot(),prior);
  assert.equal(members(),start);
  const blocked=names.map(s=>'CREATE ROLE sm_cert_'+s+'_client NOLOGIN NOINHERIT CONNECTION LIMIT 5;').join('\n');
  denied('BEGIN;'+blocked+'ALTER ROLE sm_cert_site_client LOGIN;'+text,'Se exige 007');
  denied('BEGIN;'+blocked+'GRANT sm_cert_site TO sm_cert_site_client WITH SET TRUE, INHERIT FALSE;'+text,'Se exige 007');
  denied('BEGIN; UPDATE supabase_migrations.schema_migrations SET statements=ARRAY[\'otro\'];'+text,'Se exige 007');
  sql(blocked);
  const closed=members();
  applyNext(https,false,true);
  assert.equal(members(),closed);
  assert.equal(stable(),pairs);
  const state=snapshot();
  assert.deepEqual(inspect(state),{state:'partial',count:8,pending:[canonical.version,types.version,quality.version]});
  const verify=changes=>sql('BEGIN; SET LOCAL search_path=pg_catalog; '+changes+' SELECT '+httpsGuard+'; ROLLBACK;');
  assert.equal(verify(''),'t');
  assert.equal(verify('ALTER ROLE sm_cert_flow_client LOGIN;'),'f');
  assert.equal(verify('GRANT sm_cert_panel TO postgres WITH SET TRUE, INHERIT FALSE; SET LOCAL ROLE sm_cert_panel; GRANT EXECUTE ON FUNCTION public.sm_panel(text,text) TO service_role; SET LOCAL ROLE NONE; REVOKE sm_cert_panel FROM postgres GRANTED BY postgres;'),'f');
  assert.equal(sql('SELECT (SELECT count(*) FROM admin_privado.https_keys),(SELECT count(*) FROM admin_privado.https_used);'),'0|0');
  for(const s of names){
    denied("SET ROLE anon; SELECT public.sm_"+s+"('{}','');",'42501');
    denied("SET ROLE service_role; SELECT public.sm_"+s+"('{}','');",'42501');
  }
  for(const table of ['https_keys','https_used'])for(const role of ['anon','authenticated','authenticator','service_role'])
    denied('SET ROLE '+role+'; SELECT * FROM admin_privado.'+table,'42501');
  assert.throws(()=>applyNext(https));
  checkClaims(sql);
  console.log("008 PG17 sin superusuario, rollback sin clientes, cinco NOLOGIN intactos, deriva de permisos e historial rechazada. Sin claves, API cerrada.");
  // Cinco entradas efímeras de ensayo, sin transmitir material al cliente ni abrir red.
  sql(`BEGIN;
    GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_admin_reader;
    INSERT INTO admin_privado.https_keys
      SELECT s,sha256(uuid_send(gen_random_uuid())),now(),now()+interval '1 hour'
      FROM unnest(ARRAY['enrol','panel','flow','site','approve']) s;
    SET LOCAL ROLE NONE;
    REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
    COMMIT;`);
  const slots=()=>sql('SELECT scope,xmin,ctid,starts,expires FROM admin_privado.https_keys ORDER BY scope');
  const original=slots();
  assert.equal(original.split('\n').length,5);
  const migration=read('db/certificacion/supabase/migrations/'+canonical.version+'_'+canonical.name+'.sql');
  denied('BEGIN; ALTER ROLE sm_cert_panel_client LOGIN;'+migration,'Se exige 008');
  denied("BEGIN; UPDATE supabase_migrations.schema_migrations SET statements[1]='otro';"+migration,'Se exige 008');
  applyNext(canonical,true,true);
  assert.deepEqual(snapshot(),state);
  assert.equal(slots(),original);
  assert.equal(members(),closed);
  applyNext(canonical,false,true);
  assert.deepEqual(inspect(),{state:'partial',count:9,pending:[types.version,quality.version]});
  assert.equal(slots(),original);
  assert.equal(members(),closed);
  assert.equal(stable(),pairs);
  assert.equal(verify(''),'t');
  assert.equal(verify('GRANT SELECT ON public.studiamatch_esquema_certificacion TO authenticated;'),'f');
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),canonical.version);
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
  assert.throws(()=>applyNext(canonical));
  checkClaims(sql);
  const baseline=snapshot();
  const delta=read('db/certificacion/supabase/migrations/'+types.version+'_'+types.name+'.sql');
  denied('BEGIN; ALTER ROLE sm_cert_panel_client LOGIN;'+delta,'Se exige 009');
  denied("BEGIN; UPDATE supabase_migrations.schema_migrations SET statements[1]='otro';"+delta,'Se exige 009');
  applyNext(types,true,true);
  assert.deepEqual(snapshot(),baseline);
  assert.equal(slots(),original);
  assert.equal(stable(),pairs);
  applyNext(types,false,true);
  assert.deepEqual(inspect(),{state:'partial',count:10,pending:[quality.version]});
  const q=read('db/certificacion/supabase/migrations/'+quality.version+'_'+quality.name+'.sql');
  denied("BEGIN; ALTER ROLE sm_cert_panel_client LOGIN;"+q,'Se exige 010');
  const original010=snapshot();
  applyNext(quality,true,true);
  assert.deepEqual(snapshot(),original010);
  applyNext(quality,false,true);
  assert.throws(()=>applyNext(quality));
  console.log('011 PG17 deriva, reversión y aplicación sobre 010');
  assert.equal(inspect().state,'exact');
  assert.equal(slots(),original);
  assert.equal(members(),closed);
  assert.equal(stable(),pairs);
  assert.equal(verify(''),'t');
  assert.equal(verify('GRANT SELECT ON public.studiamatch_esquema_certificacion TO authenticated;'),'f');
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),quality.version);
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
  assert.throws(()=>applyNext(types));
  checkClaims(sql);
  console.log('010 PG17 sobre 009. Reversión, historial, huellas, 28 pares, 5 clientes NOLOGIN y transporte 008 intactos.');
  console.log('009 PG17 sobre 008, rollback, inventario, historial, 28 pares idénticos y cinco NOLOGIN. Cinco filas HTTPS con xmin/ctid y plazos intactos.');
}

// El CI sin TCP ejercita el mismo predicado privado de 008 sin sustituir el control TLS.
function checkClaims(sql) {
  const fn='catalogo_privado.https_claims';
  assert.equal(sql("SELECT has_function_privilege('sm_cert_panel','"+fn+"(text,jsonb,text,text)','EXECUTE')"),'f');
  const cases=sql(`BEGIN;
    GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_admin_reader;
    WITH stamp AS (SELECT floor(extract(epoch FROM clock_timestamp()))::bigint AS t),
    profiles AS (SELECT t,jsonb_build_object('role','anon','iat',t,'exp',t+60) AS a FROM stamp)
    SELECT ${fn}('anon','{"role":"anon"}','flow',NULL),
      ${fn}('anon',a,'flow',NULL),
      NOT EXISTS(SELECT FROM (VALUES
        ('{"role":"authenticated"}'::jsonb),('{"role":"service_role"}'),('{"sub":null}'),
        ('{"session_id":"extra"}'),('{"roles":["admin"]}'),('{"aal":"aal2"}'),
        ('{"iss":"https://otro.invalid"}'),('{"ref":"otro"}'),('{"aud":"otro"}'),
        ('{"exp":null}'),('{"iat":"1234567890"}'),(jsonb_build_object('iat',t+60)),
        (jsonb_build_object('nbf',t+60)),(jsonb_build_object('exp',t-1))
      ) AS bad(fields) WHERE ${fn}('anon',a||fields,'flow',NULL) IS NOT FALSE)
    FROM profiles;
    WITH cases AS (SELECT age, floor(extract(epoch FROM clock_timestamp()))::bigint-age AS t
      FROM unnest(ARRAY[290,301,600,-60]) AS age),
    proofs AS (SELECT age,t,jsonb_build_object('role','authenticated','aud','authenticated',
      'iss','https://qulwlgpjoqkkwzinqsjh.supabase.co/auth/v1','aal','aal2','sub',user_id,
      'exp',t+1200,'amr',jsonb_build_array(jsonb_build_object('method','totp','timestamp',t))) AS c
      FROM cases CROSS JOIN admin_privado.memberships WHERE active)
    SELECT count(*),bool_and(${fn}('authenticated',c,'panel',NULL)=(age>0)),
      bool_and(${fn}('authenticated',c,'enrol',t::text)=(age=290))
      FROM proofs;
    ROLLBACK;`);
  assert.equal(cases,'t|t|t\n4|t|t');
  console.log('008 SQL. Anónimo directo y temporal, 14 variantes rechazadas. Panel 290/301/600 s, alta reciente y factor futuro.');
}
