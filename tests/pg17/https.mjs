import assert from 'node:assert/strict';
import {httpsGuard} from '../../db/free-nueva/contrato.mjs';

// Solo en el clúster sin escucha del banco PG17. Nunca suministra claves.
export function transition({sql,copy011,inspect,snapshot,stable,applyNext,https,canonical,types,quality,weekly,orders,night,visibility,inspection,sources,catalog,monitor,enrichment,publication,denied,read}) {
  assert.equal(sql("SELECT current_database()='replay_lab' AND current_setting('listen_addresses')='' AND session_user='postgres'"),'t');
  const prior=snapshot(), pairs=stable();
  assert.deepEqual(inspect().pending,[https.version,canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]);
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
  assert.deepEqual(inspect(state),{state:'partial',count:8,pending:[canonical.version,types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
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
  assert.deepEqual(inspect(),{state:'partial',count:9,pending:[types.version,quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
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
  assert.deepEqual(inspect(),{state:'partial',count:10,pending:[quality.version,weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
  const q=read('db/certificacion/supabase/migrations/'+quality.version+'_'+quality.name+'.sql');
  denied("BEGIN; ALTER ROLE sm_cert_panel_client LOGIN;"+q,'Se exige 010');
  const original010=snapshot();
  applyNext(quality,true,true);
  assert.deepEqual(snapshot(),original010);
  applyNext(quality,false,true);
  assert.throws(()=>applyNext(quality));
  console.log('011 PG17 deriva, reversión y aplicación sobre 010');
  assert.deepEqual(inspect(),{state:'partial',count:11,pending:[weekly.version,orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
  assert.equal(slots(),original);
  assert.equal(members(),closed);
  assert.equal(stable(),pairs);
  assert.equal(verify(''),'t');
  assert.equal(verify('GRANT SELECT ON public.studiamatch_esquema_certificacion TO authenticated;'),'f');
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),quality.version);
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
  const schedule=read('db/certificacion/supabase/migrations/'+weekly.version+'_'+weekly.name+'.sql');
  const cut=snapshot();
  denied("BEGIN; UPDATE supabase_migrations.schema_migrations SET statements[1]='otro';"+schedule,'Se exige 011');
  denied("BEGIN; ALTER ROLE sm_cert_site_client LOGIN;"+schedule,'Se exige 011');
  // Ensayo poblado independiente. El horario diario de 011 y ambos sobres deben
  // quedar idénticos, incluso xmin y posición física. No se extrae material.
  const existing=`BEGIN;
    GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_catalog_owner;
    INSERT INTO catalogo_privado.flow_control(station,max_attempts,budget,local_minute,engine,configured_at)
    VALUES('FG2',1,1,0,jsonb_build_array(
      jsonb_build_object('provider','cloudflare','model','llama-3.1-8b-instruct'),
      jsonb_build_object('provider','openai','model','gpt-4.1-mini','tag',repeat('a',32),'iv',repeat('b',24),'cipher',repeat('c',64))),now());
    SET LOCAL ROLE NONE;
    REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;`;
  const stamp="SELECT encode(sha256(convert_to(ROW(xmin,ctid,station,engine,configured_at,local_minute,last_slot,maintenance)::text,'UTF8')),'hex') FROM catalogo_privado.flow_control;";
  copy011(()=>{
    sql(existing+'COMMIT;');
    const original=sql(stamp);
    applyNext(weekly,false,true);
    assert.deepEqual(inspect(),{state:'partial',count:12,pending:[orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
    assert.equal(sql(stamp),original);
    assert.equal(stable(),pairs);
    const converted=sql(`BEGIN;
      GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
      SET LOCAL ROLE sm_catalog_owner;
      SELECT f->'days',f->'minute',jsonb_array_length(f->'chain'),f->'paused',f->'chain'->1?'cipher'
        FROM jsonb_array_elements(catalogo_privado.schedule_status()) f WHERE f->>'station'='FG2';
      ROLLBACK;`);
    assert.equal(converted,'[1, 2, 3, 4, 5, 6, 7]|0|2|false|f');
    const before013=snapshot();
    const upgrade=read('db/certificacion/supabase/migrations/'+orders.version+'_'+orders.name+'.sql');
    denied("BEGIN; UPDATE supabase_migrations.schema_migrations SET name='otro';"+upgrade,'Se exige 012');
    applyNext(orders,true,true);
    assert.deepEqual(snapshot(),before013);
    applyNext(orders,false,true);
    assert.deepEqual(inspect(),{state:'partial',count:13,pending:[night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),orders.version);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
    assert.throws(()=>applyNext(orders));
    assert.equal(verify('GRANT SELECT ON public.studiamatch_esquema_certificacion TO authenticated;'),'f');
    assert.equal(members(),closed);
    const before014=snapshot();
    const move=read('db/certificacion/supabase/migrations/'+night.version+'_'+night.name+'.sql');
    denied("BEGIN; UPDATE supabase_migrations.schema_migrations SET name='otro';"+move,'Se exige 013');
    applyNext(night,true,true);
    assert.deepEqual(snapshot(),before014);
    applyNext(night,false,true);
    assert.deepEqual(inspect(),{state:'partial',count:14,pending:[visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),night.version);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
    assert.throws(()=>applyNext(night));
    assert.equal(verify(''),'t');
    assert.equal(verify('GRANT SELECT ON public.studiamatch_esquema_certificacion TO authenticated;'),'f');
    assert.equal(members(),closed);
    assert.equal(sql("SELECT count(*) FROM catalogo_privado.pilot_night"),'0');
    assert.equal(sql("SELECT count(*) FROM admin_privado.https_keys WHERE scope='night'"),'0');
    for(const role of ['anon','authenticated','service_role','sm_cert_flow','sm_cert_approve','sm_cert_panel']){
      denied("SET ROLE "+role+"; SELECT * FROM catalogo_privado.pilot_night;",'42501');
      denied("SET ROLE "+role+"; SELECT public.sm_night('{}','');",'42501');
    }
    const before015=snapshot();
    const release=read('db/certificacion/supabase/migrations/'+visibility.version+'_'+visibility.name+'.sql');
    denied("BEGIN; UPDATE supabase_migrations.schema_migrations SET name='otro';"+release,'Se exige 014');
    applyNext(visibility,true,true);
    assert.deepEqual(snapshot(),before015);
    applyNext(visibility,false,true);
    assert.deepEqual(inspect().pending,[inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),visibility.version);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
    assert.throws(()=>applyNext(visibility));
    assert.equal(verify(''),'t');
    assert.equal(members(),closed);
    assert.equal(sql('SELECT count(*) FROM catalogo_privado.pilot_release'),'0');
    for(const role of ['anon','authenticated','service_role','sm_cert_site','sm_cert_panel'])
      denied("SET ROLE "+role+"; SELECT * FROM catalogo_privado.pilot_release;",'42501');
    const base015=snapshot();
    applyNext(inspection,true,true);
    assert.deepEqual(snapshot(),base015);
    applyNext(inspection,false,true);
    assert.deepEqual(inspect(),{state:'partial',count:16,pending:[sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
    const base016=snapshot();
    applyNext(sources,true,true);
    assert.deepEqual(snapshot(),base016);
    applyNext(sources,false,true);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),sources.version);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
    assert.throws(()=>applyNext(sources));
    const base017=snapshot();
    applyNext(catalog,true,true);
    assert.deepEqual(snapshot(),base017);
    applyNext(catalog,false,true);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),catalog.version);
    denied('SET ROLE sm_cert_panel; SELECT * FROM catalogo_privado.routine_draft','42501');
    console.log('018 catálogo privado y retorno exacto');
    const base018=snapshot();
    applyNext(monitor,true,true);
    assert.deepEqual(snapshot(),base018);
    applyNext(monitor,false,true);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),monitor.version);
    console.log('019 desde 018 y retorno exacto');
    const base019=snapshot();
    applyNext(enrichment,true,true);
    assert.deepEqual(snapshot(),base019);
    applyNext(enrichment,false,true);
    assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),enrichment.version);
    console.log('020 desde 019 y retorno exacto');
    const base020=snapshot();applyNext(publication,true,true);assert.deepEqual(snapshot(),base020);
    applyNext(publication,false,true);assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),publication.version);
    console.log('021 desde 020 y retorno exacto');
    console.log('017 PG17 desde 016 sin altas y con retorno');
    assert.equal(inspect().state,'exact');
    assert.equal(members(),closed);
    console.log('016 PG17 transición exacta y rollback');
    console.log('015 PG17 transición exacta desde 014, transporte 008, reversión y permisos');
    console.log('014 PG17 inventario, historial y retorno desde 013');
    console.log('013 PG17 desde 012, inventario, deriva, reversión, permisos y motores intactos');
    assert.equal(sql(stamp),original);
    assert.equal(stable(),pairs);
  });
  applyNext(weekly,true,true);
  assert.deepEqual(snapshot(),cut);
  applyNext(weekly,false,true);
  assert.deepEqual(inspect(),{state:'partial',count:12,pending:[orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
  assert.throws(()=>applyNext(weekly));
  assert.equal(verify(''),'t');
  assert.equal(verify('GRANT SELECT ON public.studiamatch_esquema_certificacion TO authenticated;'),'f');
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion'),weekly.version);
  assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
  assert.equal(slots(),original);
  assert.equal(members(),closed);
  assert.equal(stable(),pairs);
  const runAsOwner=`BEGIN;
    GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_catalog_owner;`;
  assert.equal(sql(runAsOwner+`
    SELECT bool_and(catalogo_privado.next_slot(t,m,mask,used) IS NOT DISTINCT FROM expected)
    FROM (VALUES
      (timestamp '2030-03-22 08:09',490,17,NULL::date,timestamp '2030-03-22 08:10'),
      ('2030-03-22 08:10',490,17,NULL,'2030-03-25 08:10'),
      ('2030-03-22 10:10',490,16,NULL,'2030-03-29 08:10'),
      ('2030-03-22 07:00',490,127,'2030-03-22','2030-03-23 08:10'),
      (timestamptz '2030-03-25 04:59:59+00' AT TIME ZONE 'America/Lima',0,1,NULL,'2030-03-25 00:00'),
      ('2030-03-25 00:00',0,1,NULL,'2030-04-01 00:00'),
      ('2030-03-22 08:09',NULL,127,NULL,NULL)
    ) cases(t,m,mask,used,expected); ROLLBACK;`),'t');
  for(const role of ['anon','authenticated','sm_cert_flow','sm_cert_panel'])
    denied('SET ROLE '+role+'; SELECT catalogo_privado.next_slot(now()::timestamp,0,127,NULL);','42501');
  console.log('012 PG17 desde 011, dos proveedores intactos, hora diaria, domingo a lunes, medianoche y reversión');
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
