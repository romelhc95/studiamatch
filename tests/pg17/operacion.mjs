import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {adminBank} from './pilot-admin.mjs';
import {pilotSQL} from '../../db/free-nueva/conciliar.mjs';
import {pairSQL,guard012,orderGuard,firstReservationSQL,identifyOwnerSQL} from '../../db/free-nueva/contrato.mjs';
import {inventorySQL} from '../../db/free-nueva/perfiles.mjs';
export async function testPilot({sql,copy011,sha,denied,read,applyNext,inspect,snapshot,pin,pilot,https,canonical,types,quality,weekly,orders,night,visibility,inspection,sources,catalog,monitor,enrichment,publication,receiptSQL}) {
// La regresión histórica sobre 012 conserva su inventario exacto.
const act=pairSQL.replaceAll(orderGuard,()=>guard012);
const bench=(body,ts=['institutions','institution_profiles','flow_control','flow_batch'])=>`BEGIN;
 GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_catalog_owner;
 SET LOCAL search_path=pg_catalog,catalogo_privado;
 ${ts.map(t=>'CREATE POLICY banco ON '+t+' TO sm_catalog_owner USING(true) WITH CHECK(true);').join('\n')}
 ${body}
 ROLLBACK;`;
const id=sql("SELECT md5('laboratorio1')::uuid");
const other=sql("SELECT md5('laboratorio2')::uuid");
const operator=sha('operador de ensayo');
const run=(who=id,batch=randomUUID())=>`INSERT INTO flow_batch VALUES ('${batch}','FG1','${who}',NULL,
 sha256('corte'::bytea),decode('${operator}','hex'),'running',clock_timestamp(),clock_timestamp()+interval '2 minutes');`;
const fg="INSERT INTO flow_control VALUES('FG1',false,false,2,3);";
const changeI=`UPDATE institutions SET is_active=true WHERE id='${id}';`;
const changeP=`UPDATE institution_profiles SET is_active=true WHERE institution_id='${id}';`;
denied(bench(changeI),'institutions_is_active_check');
denied(bench(changeP),'institution_profiles_is_active_check');
denied(bench(fg+run()),'Estación inactiva');
console.log('R5 sin ajustes: 005 rechaza ambos cambios (23514), 006 rechaza FG1 incluso con estación disponible');
const receipt006=sql(receiptSQL(pin));
console.log('Recibo de 006 íntegro antes de 007');
// Primera identidad en un esquema aún vacío, sin conservar la reserva.
const ddl=read('db/certificacion/supabase/migrations/'+pilot.version+'_'+pilot.name+'.sql');
const witness="SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',current_setting('cluster_name'),current_database(),'admin_privado.signing_keys'::regclass::oid::text),'UTF8')),'hex')";
const first={recipient:sha('titular@example.invalid'),owner:sha('titular@example.invalid'),
  workName:'Alba Norte',authority:sha('plazo'),expires:Math.floor(Date.now()/1000)+240};
const initial='BEGIN;'+ddl+`
 INSERT INTO supabase_migrations.schema_migrations(version,name,statements)
 VALUES ('${pilot.version}','${pilot.name}',ARRAY[$first_sql$${ddl}$first_sql$]);
 SET LOCAL sm.expected_target='${sql(witness)}';
 SET LOCAL sm.owner_request='${JSON.stringify(first)}';
 ${firstReservationSQL}`;
assert.equal(sql(initial+"SELECT count(*),max(granted),(SELECT count(*) FROM admin_privado.memberships) FROM admin_privado.invitations;ROLLBACK;"),'1|admin|0');
denied(initial+firstReservationSQL,'Primera reserva cerrada');
const owner=randomUUID();
const baseRequest=JSON.stringify({...first,subject:owner});
const enrolled=execFileSync('/usr/lib/postgresql/17/bin/psql',
 ['-X','-w','-qAt','-d','replay_lab','-U','supabase_admin','-v','ON_ERROR_STOP=1'],{
   input:`BEGIN; INSERT INTO auth.users VALUES ('${owner}');SET LOCAL SESSION AUTHORIZATION postgres;
     ${initial.slice(6)}
     RESET SESSION AUTHORIZATION; SET LOCAL ROLE sm_cert_enrol;
     DO $test$ DECLARE req jsonb:='${baseRequest}'::jsonb||jsonb_build_object('ticket',current_setting('sm.reservation'));
     BEGIN
       PERFORM catalogo_privado.enrol('claim',req);
       PERFORM catalogo_privado.enrol('sent',req);
       PERFORM catalogo_privado.enrol('complete',req||jsonb_build_object('confirmed',true,'method','totp',
         'aal','aal2','verified',floor(extract(epoch FROM clock_timestamp()))));
     END $test$;
     RESET ROLE; SELECT count(*),max(role),bool_and(active),(SELECT phase FROM admin_privado.invitations)
       FROM admin_privado.memberships; ROLLBACK;`,timeout:20000,encoding:'utf8',stdio:['pipe','pipe','pipe']});
assert.equal(enrolled.trim(),'1|admin|t|used');
assert.equal(sql('SELECT count(*) FROM admin_privado.memberships'),'0');
console.log('007 primera reserva, segunda rechazada, cero altas antes de MFA, una tras atestación y rollback');
const {cycle,actor}=adminBank(sql,sha,denied);
cycle('006 previa',false);
assert.equal(sql(receiptSQL(pin)),receipt006);
const inventory=()=>sql('SET search_path=pg_catalog; SELECT '+inventorySQL);
const baseInventory=inventory();
const target=sql("SELECT encode(sha256(convert_to(concat_ws('|','sm-pair-v1',current_setting('cluster_name'),current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),'UTF8')),'hex')");
const stable=(include=true)=>sql(`SELECT encode(sha256(convert_to(jsonb_agg(jsonb_build_array(i,p,i.xmin,i.ctid,p.xmin,p.ctid) ORDER BY i.id)::text,'UTF8')),'hex')
 FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
 WHERE ${include?'true':"i.id<>'"+id+"'"};`);
const pair=who=>sql(`SELECT encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex')
 FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id WHERE i.id='${who}'`);
const old=stable(),rest=stable(false),digest=pair(id);
const check=expected=>{
  assert.equal(sql(`SELECT count(*),count(*) FILTER(WHERE i.is_active),count(*) FILTER(WHERE p.is_active),
    count(*) FILTER(WHERE i.is_active<>p.is_active), (SELECT count(*) FROM catalogo_privado.pair_event)
    FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id;`),expected);
  assert.equal(rest,stable(false));
  assert.equal(digest,pair(id));
  assert.equal(sql(`SELECT count(*),bool_and(relrowsecurity AND relforcerowsecurity) FROM pg_class WHERE relkind='r'
    AND relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace);`),'28|t');
  assert.equal(snapshot().layout.privateAccess,false);
  assert.equal(sql("SELECT count(*) FROM pg_policy WHERE polrelid IN ('catalogo_privado.institutions'::regclass,'catalogo_privado.institution_profiles'::regclass,'catalogo_privado.pair_event'::regclass) AND polcmd<>'r' AND polname<>'cert_lock'"),'0');
  assert.equal(sql("SELECT count(*) FROM catalogo_privado.flow_control UNION ALL SELECT count(*) FROM catalogo_privado.flow_batch UNION ALL SELECT count(*) FROM catalogo_privado.courses;"),'0\n0\n0');
  assert.equal(sql("SET ROLE anon;SELECT count(*) FROM (SELECT 1 FROM public.institutions UNION ALL SELECT 1 FROM public.categories UNION ALL SELECT 1 FROM public.courses_public_effective) v;"),'0');
};
applyNext(pilot,true,true);
assert.equal(inventory(),baseInventory);
assert.equal(stable(),old);
assert.equal(sql(receiptSQL(pin)),receipt006);
applyNext(pilot,false,true);
await (await import('./clientes.mjs')).clients(sql,inspect,sql(witness));
await (await import('./https.mjs')).transition({sql,copy011,inspect,snapshot,stable,applyNext,https,canonical,types,quality,weekly,orders,night,visibility,inspection,sources,catalog,monitor,enrichment,publication,denied,read});
await (await import('./first-race.mjs')).firstRace('replay_lab',witness,first);
const identify=subject=>`BEGIN; SET LOCAL sm.expected_target='${sql(witness)}';
 SET LOCAL sm.owner_request='${JSON.stringify({subject,workName:first.workName})}';
 ${identifyOwnerSQL} COMMIT;`;
denied(identify(randomUUID()),'Titular anterior');
sql(identify(actor));
denied(identify(actor),'Titular anterior');
const extended=inventory();
const changed=snapshot();
changed.layout.serviceScope=false;
assert.throws(()=>inspect(changed));
assert.deepEqual(inspect(),{state:'partial',count:12,pending:[orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
assert.equal(sql('SET ROLE anon; SELECT version FROM public.studiamatch_version_certificacion'),https.version);
assert.equal(JSON.parse(sql(receiptSQL(pin))).verified,false);
assert.throws(()=>applyNext(pilot));
denied(act,'Orden no acreditada');
const testTables=['institutions','institution_profiles','pair_event'];
const cutProof=(orders,hash=pin)=>JSON.parse(sql('BEGIN READ ONLY; SET LOCAL search_path=pg_catalog; '+pilotSQL(hash,orders)+'; ROLLBACK;'));
const proof=(...events)=>{
  const expected=events.map(o=>({raw:JSON.stringify(o),approval:sha(JSON.stringify(o))}));
  const active=events.reduce((n,e)=>n+(e.action==='enable'?1:-1),0);
  assert.deepEqual(cutProof(expected),{pairs:28,active,events:events.length,verified:true});
  assert.equal(cutProof(expected,sha('corte ajeno')).verified,false);
  if(events.length){
    assert.equal(cutProof(expected.slice(1)).verified,false);
    const raw=JSON.stringify({...events[0],origin:'https://falsa.invalid'});
    assert.equal(cutProof([{raw,approval:sha(raw)},...expected.slice(1)]).verified,false);
    assert.throws(()=>pilotSQL(pin,[{raw,approval:expected[0].approval}]));
  }
  for(const edit of ["UPDATE institutions SET name='cambio' WHERE NOT is_active;",
                    "UPDATE institution_profiles SET site_type='cambio' WHERE NOT is_active;"]){
    denied(bench(edit,testTables),'Transición no permitida');
  }
  for(const table of ['institutions','institution_profiles']) {
    for(const stmt of ['INSERT INTO '+table+' DEFAULT VALUES;', 'DELETE FROM '+table+';'])
      denied(bench(stmt,testTables),'Evento cerrado');
    denied(bench('TRUNCATE '+table+' CASCADE;',testTables),'42501');
  }
  if(events.length<2)assert.equal(rest,stable(false));
  console.log('Corte comprobado, decisiones',events.length,'pares activos',active,'contenido inactivo protegido');
};
proof();
cycle('Piloto sin habilitar',true);
denied(bench(changeI,testTables),'Falta aprobación de par');
denied(bench(changeP,testTables),'Falta aprobación de par');
denied(bench(fg+run()),'Estación inactiva');
const start=Number(sql("SELECT floor(extract(epoch FROM clock_timestamp()))"))-1;
const approver=sha('aprobador de ensayo');
const order={id:randomUUID(),action:'enable',site_type:'traditional_ssr',target,operator,approver,institution:id,pair:digest,
             origin:'https://ejemplo.invalid',since:String(start),until:String(start+220)};
const command=(o,approval=sha(JSON.stringify(o)),statement=act,destination=target)=>`BEGIN;
 SET LOCAL sm.pair_order='${JSON.stringify(o)}';
 SET LOCAL sm.approval='${approval}';
 SET LOCAL sm.expected_target='${destination}';
 SET LOCAL sm.operator='${operator}';
 SET LOCAL sm.approver='${approver}';
 ${statement} COMMIT;`;
await (await import('./tipos.mjs')).testTypes({sql,pair,order,command,sha,pin,member:actor});
await (await import('./semilla.mjs')).seedTrial({sql,sha,denied,pair,order,command,stable});
for(const patch of [{operator:approver},{target:sha('otro')},{until:String(start)},{extra:'campo'}]){
  denied(command({...order,...patch}),'Orden no acreditada');
}
denied(command(order,sha('distinta')),'Orden no acreditada');
for(const patch of [{institution:other},{pair:sha('otro perfil')},{origin:'https://ejemplo.invalid.ajeno'},{institution:sql("SELECT md5('laboratorio23')::uuid"),pair:pair(sql("SELECT md5('laboratorio23')::uuid"))}]){
  denied(command({...order,...patch}),'Par, origen o estado incompatible');
}
denied(command(order,undefined,act.replace('UPDATE institution_profiles SET',"RAISE EXCEPTION 'corte parcial'; UPDATE institution_profiles SET")),'corte parcial');
check('28|0|0|0|0');
assert.equal(stable(),old);
console.log('Bloqueados cambios directos, falta de aprobación, operador, destino, plazo, pareja, huella, semillas y origen ajenos. Fallo intermedio revierte evento y filas');
sql(command(order));
proof(order);
cycle('Piloto activo',true);
check('28|1|1|0|1');
assert.equal(inventory(),extended);
console.log('Orden acreditada, 1+1 activas, 27 pares idénticos hasta xmin/ctid y 1 evento. Sin abrir estación');
denied(command(order),'Par, origen o estado incompatible');
denied(command({...order,id:randomUUID(),institution:other,pair:pair(other)}),'Par, origen o estado incompatible');
denied(bench("UPDATE institutions SET is_active=false WHERE is_active;",testTables),'Falta aprobación de par');
denied(bench("UPDATE institution_profiles SET site_type='distinto' WHERE is_active;",testTables),'Transición no permitida');
denied(bench("DELETE FROM pair_event;",testTables),'Evento cerrado');
denied(bench("TRUNCATE pair_event;",testTables),'Evento cerrado');
const cuts=sql(readFileSync(new URL('./gracia007.sql',import.meta.url),'utf8')).split('\n').map(x=>JSON.parse(x));
assert.equal(sql('SELECT count(*) FROM catalogo_privado.courses'),'0');
console.log('007 histórico virtual 503, 404, 259199 y 259200 sin baja, admit_station y run_station a 259201 con baja, auditoría y recibo, rollback');
const {journey}=await import('./journey.mjs');
const institution=sql("SELECT md5('laboratorio4')::uuid");
const secondPair={...order,id:randomUUID(),institution,pair:pair(institution),site_type:'spa_js_heavy',origin:'https://spa.invalid'};
const others=()=>sql(`SELECT md5(string_agg(ROW(i.xmin,i.ctid,p.xmin,p.ctid)::text,',' ORDER BY i.id))
 FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
 WHERE i.id NOT IN ('${id}','${institution}')`);
const original=others();
sql(command(secondPair));
await journey({id,secondPair,actor,digest,operator,approver,sql,sha,cuts});
const off={...order,id:randomUUID(),previous:order.id,action:'disable'};
denied(command({...off,previous:randomUUID()}),'Par, origen o estado incompatible');
sql(command(off));
proof(order,secondPair,off);
assert.equal(sql("SELECT id FROM catalogo_privado.institutions WHERE is_active"),institution);
const stop={...secondPair,id:randomUUID(),previous:secondPair.id,action:'disable'};
sql(command(stop));
proof(order,secondPair,off,stop);
cycle('Desactivado',true);
denied(command(off),'Par, origen o estado incompatible');
denied(command({...order,id:randomUUID()}),'Par, origen o estado incompatible');
assert.equal(inventory(),extended);
assert.deepEqual(inspect(),{state:'partial',count:12,pending:[orders.version,night.version,visibility.version,inspection.version,sources.version,catalog.version,monitor.version,enrichment.version,publication.version]});
  assert.equal(original,others());
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.institutions WHERE is_active'),'0');
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.institution_profiles WHERE is_active'),'0');
  assert.equal(sql("SET ROLE anon;SELECT count(*) FROM (SELECT 1 FROM public.institutions UNION ALL SELECT 1 FROM public.categories UNION ALL SELECT 1 FROM public.courses_public_effective) v;"),'0');
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.pair_event'),'4');
console.log('010 cerrada con 26 intactos, 28 inactivos y 4 decisiones');
await (await import('./orders.mjs')).testOrders(sha,actor,witness);
}
