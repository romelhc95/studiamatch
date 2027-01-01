import {readFileSync} from 'node:fs';
import {servicePage} from "../../scripts/certificacion/routine-site.mjs";
import {project,version} from "../../scripts/certificacion/services/https.mjs";
import {createHash,createHmac,randomBytes,randomUUID} from 'node:crypto';
import {execFileSync,execFile} from 'node:child_process';
import assert from 'node:assert/strict';
import {perform} from '../../scripts/certificacion/acciones/routine.mjs';

export async function routineBank(fixture,switchTo,witness,query){
  execFileSync('/usr/lib/postgresql/17/bin/createdb',['-w','-U','supabase_admin','-T','weekly_lab','-O','postgres','routine_lab']);
  switchTo('routine_lab');
  const q=value=>"'"+value.replaceAll("'","''")+"'";
  const key=randomBytes(32),target=fixture(witness);
  assert.equal(fixture("SELECT current_database()='routine_lab' AND current_setting('listen_addresses')='' AND inet_server_addr() IS NULL"),'t');
  const boundary=readFileSync(new URL("./limit.sql",import.meta.url),"utf8");
  for(const n of [99,100,101]){
    assert.ok(fixture(boundary.replaceAll("@N",String(n))).includes("limit|"+n+"|2"));
    console.log("016 límite",n,"Admin y Actions cerrados, cobertura completa");
  }
  const capacity=readFileSync(new URL('./capacity.sql',import.meta.url),'utf8');
  for(const [n,quota] of [[3,2],[28,2],[3,1]]){
    const result=fixture(capacity.replaceAll('@N',String(n)).replaceAll('@Q',String(quota)));
    assert.ok(result.includes('rotation|'+n+'|'+quota+'|'));
    console.log('016 capacidad PG17',n,'cuota',quota,'dos vueltas tras cobertura y límites OK');
  }
  const channel=fixture("SELECT pg_get_functiondef('catalogo_privado.https_channel()'::regprocedure)");
  const socket=channel.replace("db='postgres' AND tls","db='routine_lab' AND inet_server_addr() IS NULL");
  assert.notEqual(socket,channel);
  const seed='https://dos.invalid/lista',url='https://dos.invalid/curso';
  fixture(`INSERT INTO admin_privado.https_keys VALUES ('routine',decode('${key.toString('hex')}','hex'),now(),now()+interval '1 hour');
  `);
  const prepare=sql=>query(`BEGIN;
    GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_catalog_owner; SET LOCAL search_path=catalogo_privado,pg_catalog;
    ${sql}
    SET LOCAL ROLE NONE; REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres; COMMIT;`);
  execFileSync('/usr/lib/postgresql/17/bin/createdb',['-w','-U','supabase_admin','-T','routine_lab','-O','postgres','sources_lab']);
  prepare(`
    INSERT INTO routine_source(origin,seed,directory,rules,enabled,until_at,daily,spacing)
      VALUES('https://directorio.invalid','https://directorio.invalid/lista',true,'[]',true,now()+interval '1 hour',10,2);
    INSERT INTO routine_source(origin,seed,directory,rules,enabled,until_at,daily,spacing,institution,publish_until,pair_hash)
      SELECT 'https://dos.invalid','${seed}',false,jsonb_build_array(jsonb_build_object('institution',i.id,'topic','Datos',
        'url','${url}','slug','curso-datos','course',gen_random_uuid(),'category_name','Datos','category',gen_random_uuid(),
        'edition','1','zone','America/Lima','authority','Ensayo')),true,now()+interval '1 hour',20,2,i.id,now()+interval '40 minutes',
        sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
        FROM institutions i JOIN institution_profiles p ON p.institution_id=i.id WHERE i.slug='ejemplo-2';`);
  const [institution,pair]=fixture("SELECT institution,encode(pair_hash,'hex') FROM catalogo_privado.routine_source WHERE NOT directory").split('|');
  const raw=JSON.stringify({mode:'service-016',project,origins:[{institution,pair,origin:'https://dos.invalid',since:Date.now()-1000,until:Date.now()+1800000}]});
  const site={project,version,async query(sql,[id,pin]){
    const value=JSON.parse(fixture('BEGIN; SET LOCAL ROLE sm_cert_site; '+sql.replace('$1',q(id)).replace('$2',q(pin))+';COMMIT;'));
    return {rows:[{value}]};
  }};
  const page=()=>servicePage(site,raw,createHash('sha256').update(raw).digest('hex'),0);
  let status=200,startDate='2099-01-01',seq=1,reads=0;
  const request=(op,a,db='routine_lab')=>{
    const body=JSON.stringify({version:'20261229032727',target:db==='routine_lab'?target:fixture(witness),scope:'routine',op,args:[{...a,seq:a.seq??seq,slot:a.slot??null}],
      nonce:randomUUID(),iat:Math.floor(Date.now()/1000)});
    const signature=createHmac('sha256',key).update('sm-https-008-v1\n'+body).digest('hex');
    const sql=`BEGIN; ${socket.replace("db='routine_lab'", "db='"+db+"'")}; SET LOCAL SESSION AUTHORIZATION authenticator; SET LOCAL ROLE anon;
      SET LOCAL request.method='POST';SET LOCAL request.path='/rpc/sm_routine';
      SET LOCAL request.headers='{}';SET LOCAL request.jwt.claims='{"role":"anon"}';
      SELECT public.sm_routine(${q(body)},${q(signature)});
      SET LOCAL SESSION AUTHORIZATION DEFAULT; SET LOCAL ROLE NONE; ${channel}; COMMIT;`;
    return sql;
  };
  const step=(op,a)=>{
    const sql=request(op,a);
    const result=JSON.parse(fixture(sql));
    assert.throws(()=>fixture(sql));
    return result.value;
  };
  switchTo('sources_lab');
  await (await import('./sources.mjs')).sourcesBank(fixture,prepare,(op,a)=>JSON.parse(fixture(request(op,a,'sources_lab'))).value);
  execFileSync('/usr/lib/postgresql/17/bin/createdb',['-w','-U','supabase_admin','-T','sources_lab','-O','postgres','automatic_lab']);
  switchTo('automatic_lab');
  let db021='automatic_lab';
  step.verifyEditorial=await (await import('./sources.mjs')).automaticBank(fixture,prepare,
    (op,a)=>JSON.parse(fixture(request(op,a,db021))).value,async scenario=>{
      execFileSync('/usr/lib/postgresql/17/bin/createdb',['-w','-U','supabase_admin','-T',db021,'-O','postgres','retire_lab']);
      switchTo(db021='retire_lab');
      await scenario();
      switchTo(db021='automatic_lab');
    });
  execFileSync('/usr/lib/postgresql/17/bin/createdb',['-w','-U','supabase_admin','-T','sources_lab','-O','postgres','publication_lab']);
  switchTo('publication_lab');
  await (await import('./sources.mjs')).publicationBank(fixture,prepare,(op,a)=>JSON.parse(fixture(request(op,a,'publication_lab'))).value);
  switchTo('routine_lab');
  const run=(station,id)=>perform({step},station,id,async address=>{
    reads++;
    const item=station==='FG1'?{'@type':'EducationalOrganization',name:'Academia de ensayo',url:'https://escuela.invalid/'}:
      {'@type':'Course',url,name:'Datos de prueba',about:'Datos',courseMode:'Virtual',timeRequired:'4 horas',startDate};
    const doc=JSON.stringify(address===url?item:{'@type':'ItemList',itemListElement:[item]});
    const stamp=station==='FG3'?'2027-01-02T00:00:00Z':'2027-01-01T00:00:00Z';
    const response=new Response(address===url?'<!doctype html><html><head><meta name="build-timestamp" content="'+stamp+'"></head><script type="application/ld+json">'+doc+'</script></html>'+(station==='FG3'?'\n':''):doc,{status});
    return Object.defineProperty(response,'url',{value:address});
  });
  const elapsed=()=>fixture("UPDATE catalogo_privado.routine_run SET began=began-interval '3 seconds'");
  const count=()=>fixture('SELECT count(*) FROM catalogo_privado.fg1_institution_candidate');
  const before=count();
  const condition=fixture("SELECT pg_get_functiondef('catalogo_privado.routine_step(text,jsonb)'::regprocedure)").match(/t>gone\+interval '72 hours'/)?.[0];
  assert.ok(condition);
  assert.equal(fixture("SELECT "+condition+" FROM (SELECT '2027-01-01'::timestamp gone, '2027-01-01'::timestamp+make_interval(secs=>sec) t FROM unnest(array[259199,259200,259201]) sec) v"),'f\nf\nt');
  console.log('016 condición de baja 259199 f, 259200 f, 259201 t');
  // FG1 de Admin permanece abierto entre transacciones distintas. Actions
  // se incorpora sin tomar el trabajo ni dejar pasar la fuente elegible.
  fixture("INSERT INTO catalogo_privado.flow_control(station,max_attempts,budget,requested_at) VALUES('FG1',1,1,now()) ON CONFLICT(station) DO UPDATE SET requested_at=now()");
  const scheduled=step('poll',{station:'FG1'});
  assert.equal(scheduled.slot,'admin');
  const held=step('take',{station:'FG1',...scheduled});
  assert.ok(held.job);
  assert.throws(()=>step('park',{station:'FG1',...scheduled,seq:2}));
  const action={station:'FG1',run:'1'};
  assert.deepEqual(step('take',action),{joined:true});
  assert.equal(step('watch',action),'joined');
  assert.throws(()=>step('watch',{...action,run:'2'}));
  assert.throws(()=>step('take',{station:'FG2',run:'1'}));
  assert.equal(fixture("SELECT count(*) FROM catalogo_privado.routine_execution WHERE station='FG2'"),'0');
  step('finish',{station:'FG1',...scheduled,job:held.job,data:{status:200,hash:'d'.repeat(64),
    institutions:[{name:'Academia de ensayo',slug:'academia-de-ensayo',origin:'https://escuela.invalid'}]}});
  assert.equal(step('watch',action),'joined');
  assert.throws(()=>step('take',{station:'FG2',run:'1'}));
  const handoff={station:'FG1',...scheduled,seq:2};
  assert.throws(()=>step('park',{...handoff,seq:3}));
  assert.equal(step('park',handoff).parked,true);
  assert.throws(()=>step('park',handoff));
  assert.throws(()=>step('take',handoff));
  fixture("UPDATE catalogo_privado.routine_execution SET handoff_at=now()-interval '1 second' WHERE station='FG1';"+socket);
  const resume=()=>new Promise((resolve,reject)=>{
    const input=request('poll',{station:'FG1'}).replace(socket,'').replace(channel,'SELECT pg_sleep(0.12)');
    execFile('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-d','routine_lab','-U','supabase_admin','-v','ON_ERROR_STOP=1'],
      {encoding:'utf8',timeout:15000},(err,out)=>err?reject(err):resolve(JSON.parse(out.trim()).value)).stdin.end(input);
  });
  const resumed=(await Promise.all([resume(),resume()])).filter(Boolean);
  fixture(channel);
  assert.deepEqual(resumed,[{...scheduled,seq:2,segment:1}]);
  assert.throws(()=>step('take',handoff));
  assert.equal(step('take',{station:'FG1',...resumed[0]}),null);
  console.log('016 Admin y Actions conservan ticket, dos sondeos PG17 y un solo cursor');
  assert.equal(step('watch',action),'closed');
  assert.equal(Number(count()),Number(before)+1);
  await assert.rejects(run('FG1','1'));
  assert.equal(reads,0);
  assert.equal((await run('FG2','1')).state,'recorded');
  assert.equal(reads,1);
  console.log('016 FG1 unido, FG2 elegible bloqueado hasta cierre y una sola captura');
  elapsed();seq=2;
  assert.equal((await run('FG2','1')).state,'qualified');
  assert.equal(step('take',{station:'FG2',run:'1',seq:3}),null);
  assert.equal((await page()).total,0);
  seq=1;elapsed();
  assert.equal((await run('FG3','1')).state,'current');
  assert.equal(step('take',{station:'FG3',run:'1',seq:2}),null);
  const catalog=await page();assert.equal(catalog.total,1);assert.equal(JSON.parse(catalog.rows[0]).proof,null);
  // El mismo curso, bytes distintos. Una incidencia material conserva la ausencia.
  assert.equal(fixture("SELECT count(distinct result->>'hash'),count(distinct result->>'document') FROM catalogo_privado.routine_run WHERE result?'document'"),'2|1');
  for(const [id,http,expected] of [['31',404,'hold'],['32',503,'hold'],['33',410,'hold'],['34',200,'current']]){
    elapsed();status=http;
    assert.equal((await run('FG3',id)).state,expected);
    assert.equal(step('take',{station:'FG3',run:id,seq:2}),null);
    assert.equal(fixture("SELECT result->>'since' IS NULL FROM catalogo_privado.routine_run WHERE station='FG3' AND execution='"+id+"'"),http===200?'t':'f');
  }
  elapsed();startDate='2099-02-01';
  assert.equal((await run('FG3','2')).state,'date_changed');
  assert.equal(step('take',{station:'FG3',run:'2',seq:2}),null);
  assert.equal((await page()).total,0);
  elapsed();status=404;
  assert.equal((await run('FG3','3')).state,'hold');
  assert.equal(step('take',{station:'FG3',run:'3',seq:2}),null);
  fixture("UPDATE catalogo_privado.routine_run SET result=jsonb_set(result,'{since}',to_jsonb(now()-interval '73 hours')) WHERE station='FG3' AND execution='3'");
  elapsed();status=503;
  assert.equal((await run('FG3','4')).state,'hold');
  assert.equal(step('take',{station:'FG3',run:'4',seq:2}),null);
  elapsed();status=410;
  assert.equal((await run('FG3','5')).state,'retired');
  assert.equal(step('take',{station:'FG3',run:'5',seq:2}),null);
  elapsed();status=200;
  assert.equal((await run('FG3','6')).state,'idle');
  // Segunda fuente autorizada. Entrada directa y modalidad ausente.
  prepare(`INSERT INTO routine_source(origin,seed,directory,rules,enabled,until_at,daily,spacing,institution,pair_hash)
    SELECT 'https://spa.invalid','https://spa.invalid/lista',false,jsonb_build_array(jsonb_build_object(
      'institution',i.id,'topic','Datos','url','https://spa.invalid/lista','slug','segunda',
      'course',gen_random_uuid(),'category_name','Datos','category',gen_random_uuid(),
      'edition','2','zone','America/Lima','authority','Ensayo')),true,now()+interval '1 hour',1,2,i.id,
      sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
      FROM institutions i JOIN institution_profiles p ON p.institution_id=i.id WHERE i.slug='ejemplo-4';`);
  elapsed();
  // DDL del doble de canal fuera de la carrera para no serializar por catálogo.
  fixture(socket);
  const contend=run=>new Promise(resolve=>{
    const input=request('take',{station:'FG2',run}).replace(socket,'').replace(channel,'SELECT pg_sleep(0.3)');
    execFile('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-d','routine_lab','-U','supabase_admin','-v','ON_ERROR_STOP=1'],
      {encoding:'utf8',timeout:15000},(err,out)=>resolve({run,ok:!err,task:err?null:JSON.parse(out.trim()).value})).stdin.end(input);
  });
  const race=await Promise.all(['8','81'].map(contend));
  fixture(channel);
  assert.equal(race.filter(x=>x.ok).length,1);
  const winner=race.find(x=>x.ok);
  assert.ok(winner.task.job);
  assert.equal(fixture("SELECT count(*) FROM catalogo_privado.routine_execution WHERE station='FG2' AND ended IS NULL"),'1');
  console.log('016 contención FG2, dos sesiones y dos orígenes, una sola reserva');
  const second=await perform({step:(op,a)=>op==='take'?winner.task:step(op,a)},'FG2',winner.run,async address=>{
    assert.equal(address,'https://spa.invalid/lista');
    return Object.defineProperty(Response.json({'@type':'Course',url:address,about:'Datos',name:'Datos de prueba',
      timeRequired:'4 horas',startDate}),'url',{value:address});
  });
  assert.equal(second.state,'review');
  assert.equal(fixture("SELECT result->'gaps' FROM catalogo_privado.routine_run WHERE execution IN ('8','81')"),'["mode"]');
  assert.equal(step('take',{station:'FG2',run:winner.run,seq:2}),null);
  elapsed();
  assert.equal((await run('FG2','9')).state,'recorded');
  assert.equal(step('take',{station:'FG2',run:'9',seq:2}),null);
  fixture("UPDATE catalogo_privado.flow_control SET maintenance=true WHERE station='FG2'");
  elapsed();assert.equal((await run('FG2','7')).state,'recorded');
  assert.equal(step('take',{station:'FG2',run:'7',seq:2}),null);
  assert.equal(fixture('SELECT count(*) FROM catalogo_privado.pilot_order'),'0');
  // Mismo perfil y presupuesto diario de una lectura. Se avanza únicamente
  // la historia de cuota del banco para no esperar entre días.
  const paths=['https://dos.invalid/a','https://dos.invalid/b'];
  prepare(`UPDATE routine_source SET daily=1,publish_until=NULL,rules=(SELECT jsonb_agg((rules->0)||jsonb_build_object(
    'url',u,'course',gen_random_uuid(),'slug',right(u,1))) FROM unnest(array['${paths[0]}','${paths[1]}']) u)
    WHERE origin='https://dos.invalid';`);
  const day=()=>fixture("UPDATE catalogo_privado.routine_run SET began=began-interval '1 day',finished=finished-interval '1 day' WHERE address LIKE 'https://dos.invalid/%'");
  const station='FG2',runId='40';
  day();
  const conflict=step('take',{station,run:runId,seq:1});
  assert.equal(conflict.url,seed);
  assert.throws(()=>step('take',{station,run:'41',seq:1}));
  step('finish',{station,run:runId,seq:1,job:conflict.job,data:{status:200,hash:'b'.repeat(64),links:paths}});
  const read=async address=>Object.defineProperty(Response.json({'@type':'Course',url:address,name:'Datos de prueba',about:'Datos',
    courseMode:'Virtual',timeRequired:'4 horas',startDate}),'url',{value:address});
  for(seq=2;seq<=3;seq++){
    day();
    assert.equal((await perform({step},station,runId,read)).state,'qualified');
  }
  assert.equal(step('take',{station,run:runId,seq:4}),null);
  seq=1;
  const watched=[];
  for(const id of ['42','43','44']){
    day();
    const result=await perform({step},'FG3',id,async address=>{watched.push(address);return read(address);});
    assert.equal(result.state,'current');
    assert.equal(step('take',{station:'FG3',run:id,seq:2}),null);
  }
  assert.deepEqual(watched,[...paths,paths[0]]);
  console.log('016 FG3 cuota diaria una, dos URL del mismo origen, rotación A B A');
  // El reloj reserva dos tickets distintos. Conciliar no equivale a finalizar.
  const reserveClock=(reverse=false)=>{
    day();
    fixture("UPDATE catalogo_privado.routine_run SET began=began-interval '1 day' WHERE station='FG1'; UPDATE catalogo_privado.flow_control SET requested_at=clock_timestamp() WHERE station IN ('FG1','FG2')");
    if(!reverse)fixture("UPDATE catalogo_privado.flow_control SET requested_at=NULL,maintenance=false,configured_at=now(),week_mask=127,last_sunday=false,last_slot=NULL,local_minute=floor(extract(epoch FROM (now() AT TIME ZONE 'America/Lima')::time)/60) WHERE station='FG2'");
    const earlier=reverse?step('poll',{station:'FG2'}):null;
    const first={station:'FG1',...step('poll',{station:'FG1'})};
    const second={station:'FG2',...(earlier??step('poll',{station:'FG2'}))};
    assert.equal(second.slot,reverse?'admin':'calendar');
    assert.notEqual(first.run,second.run);
    const task=step('take',first);
    assert.ok(task.job);
    assert.equal(step('watch',second),'joined');
    return {first,second,task};
  };
  const stuck=reserveClock();
  fixture("UPDATE catalogo_privado.routine_run SET began=began-interval '31 seconds' WHERE finished IS NULL AND station='FG1'");
  prepare("SELECT routine_reconcile('FG1',"+q(stuck.first.run)+",sha256('ensayo FG1'::bytea));");

  const verifyBlocked=()=>{
    assert.equal(step('watch',stuck.second),'blocked');
    assert.throws(()=>step('take',stuck.second));
    assert.equal(fixture("SELECT count(*) FROM catalogo_privado.routine_run WHERE station='FG2' AND execution="+q(stuck.second.run)),'0');
  };
  verifyBlocked();
  // Otro FG1 posterior con cierre normal no puede liberar el ticket anterior.
  fixture("UPDATE catalogo_privado.routine_run SET began=began-interval '1 day' WHERE station='FG1'");
  fixture("UPDATE catalogo_privado.routine_execution SET started=started-interval '2 minutes' WHERE station='FG1'");
  const other={station:'FG1',run:'997'};
  const pending=step('take',other);
  step('finish',{...other,job:pending.job,data:{status:503}});
  assert.equal(step('take',{...other,seq:2}),null);
  verifyBlocked();
  fixture("UPDATE catalogo_privado.routine_execution SET started=started-interval '46 minutes' WHERE station='FG2' AND ended IS NULL");
  prepare("SELECT routine_reconcile('FG2',"+q(stuck.second.run)+",sha256('ensayo FG2'::bytea));");
  const fresh=reserveClock(true);
  step('finish',{...fresh.first,job:fresh.task.job,data:{status:503}});
  assert.equal(step('watch',fresh.second),'joined');
  assert.equal(step('take',{...fresh.first,seq:2}),null);
  assert.equal(step('watch',fresh.second),'closed');
  const nextTask=step('take',fresh.second);
  assert.ok(nextTask.job);
  step('finish',{...fresh.second,job:nextTask.job,data:{status:503}});
  assert.equal(step('take',{...fresh.second,seq:2}),null);
  assert.throws(()=>step('take',stuck.second));
  console.log('016 reloj FG1 conciliado bloquea FG2 sin capturas y nueva reserva independiente');
  elapsed(); // Respetar el intervalo del directorio antes del banco de Admin.
  prepare("UPDATE routine_source SET enabled=false WHERE NOT directory;");
  assert.equal(fixture("SELECT min(revision) FROM catalogo_privado.routine_source WHERE NOT directory"),'2');
  assert.equal((await page()).total,0);
  fixture("UPDATE catalogo_privado.flow_control SET requested_at=NULL WHERE station='FG1'; UPDATE catalogo_privado.routine_execution SET started=started-interval '2 minutes' WHERE station='FG1'");
  switchTo('weekly_lab');
  console.log('016 servicio sin órdenes, descubrimiento, calidad, fecha, gracia, retirada y pausa');
  step.reconcile=(id)=>prepare("SELECT routine_reconcile('FG1',"+q(id)+",sha256(convert_to('constancia de prueba','UTF8')));");
  return step;
}
