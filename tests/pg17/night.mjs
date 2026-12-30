import assert from 'node:assert/strict';
import {randomUUID,randomBytes} from 'node:crypto';
import {execFileSync,spawn} from 'node:child_process';
import {Night,StationStep,OriginStep} from '../../scripts/certificacion/services/night.mjs';
import {nextCommand,nightIssuer} from '../../scripts/certificacion/night.mjs';
import {nightPort,prepareNight} from '../../scripts/certificacion/night-port.mjs';
import {orderDestinationSQL,orderObservationSQL} from '../../db/free-nueva/contrato.mjs';
import {settingsPage,controlPage} from '../../admin/cloudflare/management.mjs';

const quote=v=>"'"+v.replaceAll("'","''")+"'";
export async function testNight({sha,witness,approver,operator,keys,panel,signed,query,fixture,vectors,Flow,Approve,Origin,switchTo}){
  const transaction=async(readOnly,fn)=>{
    // psql solo en el ensayo, en una conexión privada por transacción.
    let script=readOnly?'BEGIN READ ONLY;':'BEGIN;';
    const result=await fn((sql,params=[])=>{
      script+=sql.replace(/\$(\d+)/g,(_,i)=>quote(params[+i-1]))+';\n';
      if(readOnly&&sql.startsWith('SELECT')){
        const json=query(script+'ROLLBACK;');
        script='';
        return {rows:[{plan:JSON.parse(json)}]};
      }
    });
    if(script)query(script+'COMMIT;');
    return result;
  };
  const templateKeys=keys;
  const cases=vectors.map((v,i)=>{
    const rule=JSON.parse(v.recipe)[1];
    rule.category_name=['Programación','Ingeniería de datos','Inteligencia artificial'][i];
    rule.zone='America/Lima';rule.category=randomUUID();
    const {institution}=rule,recipe=JSON.stringify(['profile-v1',rule]);
    const pair=query(`SELECT encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex')
      FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
      WHERE i.id='${institution}'`);
    return {institution,recipe,pair,extractor:sha(recipe)};
  });
  const reason='Piloto interno de laboratorio';
  const overview=()=>panel({action:'overview'});
  const request=mode=>({action:'night',mode,digest:overview().night.digest,reason});
  const render=controls=>settingsPage({controls,csrf:'vista'},String,(move,label)=>move+label);
  async function click(mode){
    const controls=overview();
    assert.ok(render(controls).includes('control:night-'+mode));
    const form=new URLSearchParams({move:'control:night-'+mode,reason});
    const response=await controlPage({previous:{controls},form},async(op,args)=>panel(args),{});
    assert.equal(response.view.status,'ok');
    return response.view.controls.night;
  }
  for(const scenario of ['stop','expired','lost','race','night','late','now']){
    const name='plan_'+scenario;
    keys={...templateKeys};
    execFileSync('/usr/lib/postgresql/17/bin/createdb',['-w','-U','supabase_admin','-T','weekly_lab','-O','postgres',name]);
    switchTo(name);
    const target=query('SET search_path=pg_catalog; '+orderDestinationSQL);
    fixture("UPDATE admin_privado.order_keys SET expires=now()+interval '2 days';UPDATE catalogo_privado.flow_control SET local_minute=NULL");
    fixture(`UPDATE admin_privado.https_keys SET expires=now()+interval '2 days';
      INSERT INTO admin_privado.https_keys VALUES ('night',sha256(uuid_send(gen_random_uuid())),now(),now()+interval '2 days');`);
    const before=query("SELECT md5(engine::text) FROM catalogo_privado.flow_control WHERE station='FG2'");
    const doc={target,human:approver,cases};
    await assert.rejects(prepareNight(transaction,{...doc,cases:[cases[0],cases[0],cases[2]]}));
    await prepareNight(transaction,doc);
    await assert.rejects(prepareNight(transaction,doc));
    const plan=overview().night;
    assert.deepEqual(plan.urls,cases.map(c=>JSON.parse(c.recipe)[1].url));
    const pin=plan.digest,port=nightPort(transaction,pin);
    const issue=purpose=>nightIssuer({expected:pin,target,purpose,key:keys[purpose],read:port.read,
      inspect:async id=>({...JSON.parse(query('BEGIN READ ONLY;SET LOCAL search_path=pg_catalog; '+
        orderObservationSQL.replace('$1',quote(id))+';ROLLBACK;')),night:(await port.read(pin)).digest,
        siteClosed:true,engineAbsent:true,manualOnly:true,tlsVerified:true,separated:true,priorReconciled:true})});
    // En el banco por socket el custodio local agrupa propuesta y par.
    const local={...port,async propose(plan,raw,proofs){
      const result=await port.propose(plan,raw,proofs);
      if(JSON.parse(raw).action)await port.pair(plan,raw);
      return result;
    }};
    const bindings={CERT_NIGHT:pin,CERT_NIGHT_READ:{resolve:port.resolve}};
    const env={CERT_NIGHT:pin,CERT_OPERATOR:issue('operator'),CERT_VERIFIER:issue('verifier'),CERT_CUSTODIAN:local,
      CERT_STATION_STEP:new StationStep({CERT_FLOW:new Flow({...bindings,CERT_APPROVER:new Approve(bindings)})}),
      CERT_ORIGIN_STEP:new OriginStep({CERT_ORIGIN_APPROVAL:new Origin(bindings)})};
    const runner=new Night(env);
    assert.equal(await new Night({...env,CERT_VERIFIER:null}).advance(),'DENIED');
    assert.equal(await new Night({...env,CERT_ENGINE:{}}).advance(),'DENIED');
    const mixed={CERT_FLOW:{},CERT_ORIGIN_APPROVAL:{}};
    await assert.rejects(new StationStep(mixed).dispatch('{"kind":"run"}'));
    await assert.rejects(new OriginStep(mixed).dispatch('{"kind":"origin"}'));
    assert.equal(await runner.advance(),'IDLE');
    const args=request('now');
    assert.throws(()=>panel(args,'aal1'));
    assert.throws(()=>panel({...args,reason:' '}));
    assert.throws(()=>panel({...args,digest:sha('otro')}));
    assert.throws(()=>panel(args));
    const observed=['stop','expired','lost','now'].includes(scenario)?await (await import('./inspection.mjs')).observers({fixture,query,sha,pin,target,keys,port,env,witness}):null;
    if(!observed){
      fixture("INSERT INTO admin_privado.https_keys SELECT 'observe_'||purpose,sha256(uuid_send(gen_random_uuid())),now(),now()+interval '2 days' FROM admin_privado.order_keys");
    }
    if(scenario==='stop'){
      fixture("UPDATE admin_privado.https_keys SET expires=now()+interval '4 hours 10 minutes' WHERE scope='observe_operator'");
      assert.throws(()=>panel(args));
      assert.equal(fixture("SELECT catalogo_privado.observer_coverage(expires) FROM admin_privado.https_keys WHERE scope='observe_operator'"),'f');
      assert.equal(fixture("SELECT catalogo_privado.observer_coverage(expires-interval '1 microsecond') FROM admin_privado.https_keys WHERE scope='observe_operator'"),'t');
      fixture("UPDATE admin_privado.https_keys SET expires=now()+interval '2 days' WHERE scope='observe_operator'");
    }
    if(scenario==='race'){
      fixture("UPDATE admin_privado.order_keys SET expires=now()+interval '4 hours 5 minutes' WHERE purpose='operator'");
      assert.throws(()=>panel(args));
      assert.throws(()=>panel(request('night')));
      fixture("UPDATE admin_privado.order_keys SET expires=now()+interval '2 days' WHERE purpose='operator'");
      const requests=['now','night'].map(mode=>signed('manage',{...args,mode}));
      const results=await Promise.all(requests.map(([body,sig])=>new Promise((ok,fail)=>{
        const child=spawn('/usr/lib/postgresql/17/bin/psql',['-XwqAt','-d',name,'-U','supabase_admin','-v','ON_ERROR_STOP=1'],
          {stdio:['pipe','ignore','ignore'],timeout:15000});
        child.on('error',fail);child.on('close',code=>ok(code));
        child.stdin.end('BEGIN;SET LOCAL ROLE sm_cert_panel;SELECT catalogo_privado.panel_command('+
          quote(body)+','+quote(sig)+');SELECT pg_sleep(0.15);COMMIT;');
      })));
      assert.deepEqual(results.sort(),[0,3]);
      assert.ok(['waiting','running'].includes(overview().night.state));
      assert.equal((await click('revoke')).state,'revoked');
      assert.equal(await runner.advance(),'IDLE');
      continue;
    }
    if(scenario==='late'){
      fixture("UPDATE catalogo_privado.pilot_night SET planned=now()-interval '1 minute'");
      assert.doesNotMatch(render(overview()),/control:night-night/);
      assert.throws(()=>panel(request('night')));
    }
    const state=await click(scenario==='night'?'night':'now');
    assert.equal(Date.parse(state.ends)-Date.parse(state.starts),14400000);
    assert.throws(()=>panel(args));
    assert.throws(()=>panel(request('night')));
    if(scenario==='night'){
      assert.equal(state.state,'waiting');
      assert.equal(await runner.advance(),'IDLE');
      assert.equal(query("SELECT (starts AT TIME ZONE 'America/Lima')::time,(ends AT TIME ZONE 'America/Lima')::time FROM catalogo_privado.pilot_night"),'01:00:00|05:00:00');
      // Desplazamiento exclusivo de la historia de la copia desechable.
      fixture("UPDATE catalogo_privado.pilot_night SET starts=now()-interval '1 minute',ends=now()+interval '239 minutes',authorized=now()-interval '2 minutes'");
    }
    const current=await port.read(pin);
    assert.equal(nextCommand({...current,state:'expired'}),null);
    assert.equal(nextCommand(current,Math.floor(Date.parse(current.ends)/1000)-300),null);
    const first=nextCommand(current);
    await assert.rejects(env.CERT_OPERATOR.prove(pin,JSON.stringify({...first,pair:sha('otro')})));
    await assert.rejects(port.read(sha('otro')));
    let noRetry=0;
    assert.equal(await runner.scheduled({noRetry(){noRetry++;}}),'RECORDED');
    assert.equal(noRetry,1);
    assert.equal(nextCommand({...await port.read(pin),state:'expired'}).action,'disable');
    if(['stop','expired','lost'].includes(scenario)){
      const counts=()=>query("SELECT (SELECT count(*) FROM catalogo_privado.pilot_order),(SELECT count(*) FROM catalogo_privado.pair_event WHERE NOT active),(SELECT count(*) FROM catalogo_privado.flow_batch),(SELECT count(*) FROM catalogo_privado.flow_receipt)");
      let raw,dispatches=0;
      const cut=new Night({...env,CERT_STATION_STEP:{async dispatch(input){
        raw=input;dispatches++;
        if(scenario==='lost')await new Approve(bindings).admit(raw);
        throw Error('Interrupción');
      }}});
      assert.equal(await cut.advance(),'RECONCILE');
      const lost=scenario==='lost';
      assert.equal(counts(),lost?'2|0|1|0':'2|0|0|0');
      assert.equal(await cut.advance(),'RECONCILE');
      assert.equal(dispatches,1);
      if(scenario==='expired'){
        // Historia sintética solo en plan_expired. Desplazar juntos el plan y
        // el horizonte inmutable del alta. Fuera de esta transacción se
        // ejecutan las órdenes y todas las verificaciones sin excepciones.
        fixture(`BEGIN;
          UPDATE catalogo_privado.pilot_night SET authorized=authorized-interval '5 hours',
            starts=starts-interval '5 hours',ends=ends-interval '5 hours';
          SET LOCAL session_replication_role=replica;
          UPDATE catalogo_privado.pair_event SET recorded_at=recorded_at-interval '5 hours',
            auto_until=auto_until-interval '5 hours' WHERE active;
          COMMIT;`);
        assert.equal(overview().night.state,'expired');
      }else{
        if(!lost)fixture("UPDATE admin_privado.https_keys SET expires=clock_timestamp() WHERE scope='observe_operator'");
        assert.equal((await click('revoke')).state,'revoked');
        if(!lost){
          assert.equal(await runner.advance(),'RECONCILE');
          assert.equal(counts(),'2|0|0|0');
          fixture("UPDATE admin_privado.https_keys SET expires=now()+interval '2 days' WHERE scope='observe_operator'");
          console.log('016 now exige dos ámbitos y margen estricto, revocación sin observador vigente');
        }
      }
      await assert.rejects(new Approve(bindings).admit(raw));
      assert.equal(overview().night.active,1);
      // Revisión controlada por el puerto privado previo. Nunca repetir Once.
      const before=observed.total();
      assert.equal(await runner.advance(),lost?'RECONCILE':'RECORDED');
      assert.equal(counts(),lost?'2|0|1|0':'3|1|0|0');
      assert.equal(overview().night.active,lost?1:0);
      if(!lost)assert.equal(observed.total(),before+2);
      const missing=(await port.read(pin)).history.filter(x=>!x.recorded);
      assert.equal(missing.length,1);
      assert.equal(missing[0].action,'FG1');
      assert.equal(Boolean(missing[0].consumed),lost);
      assert.equal(await runner.advance(),'RECONCILE');
      assert.equal(counts(),lost?'2|0|1|0':'3|1|0|0');
      assert.equal(dispatches,1);
      console.log('016',scenario,lost?'consumo sin recibo bloqueado':'baja única sin consumir FG1');
      continue;
    }
    if(scenario!=='now'){
      const raw=JSON.stringify(nextCommand(await port.read(pin)));
      const proofs={operator:await env.CERT_OPERATOR.prove(pin,raw),verifier:await env.CERT_VERIFIER.prove(pin,raw)};
      await assert.rejects(port.propose(pin,raw,{...proofs,operator:proofs.verifier}));
      await port.propose(pin,raw,proofs);
      await assert.rejects(port.propose(pin,raw,proofs));
      assert.equal(await runner.advance(),'RECONCILE');
      const expiry=fixture("SELECT expires FROM admin_privado.order_keys WHERE purpose='verifier'");
      fixture("UPDATE admin_privado.order_keys SET expires=now() WHERE purpose='verifier'");
      await assert.rejects(env.CERT_STATION_STEP.dispatch(raw));
      assert.equal((await click('revoke')).state,'revoked');
      // La revocación no suplanta al verificador perdido ni marca un cierre.
      assert.equal(await runner.advance(),'RECONCILE');
      assert.equal(overview().night.active,1);
      const audit=()=>query("SELECT count(*),count(*) FILTER(WHERE NOT active) FROM catalogo_privado.pair_event");
      assert.equal(audit(),'1|0');
      const principal=fixture("SELECT encode(principal,'hex') FROM admin_privado.order_keys WHERE purpose='verifier'");
      fixture("UPDATE admin_privado.order_keys SET expires="+quote(expiry)+",principal=sha256(uuid_send(gen_random_uuid())) WHERE purpose='verifier'");
      assert.equal(await runner.advance(),'RECONCILE');
      assert.equal(audit(),'1|0');
      keys.verifier=randomBytes(32);
      fixture("UPDATE admin_privado.order_keys SET principal=decode("+quote(principal)+",'hex'),k=decode("+
        quote(keys.verifier.toString('hex'))+",'hex') WHERE purpose='verifier'");
      env.CERT_VERIFIER=issue('verifier');
      await assert.rejects(env.CERT_STATION_STEP.dispatch(raw));
      assert.equal(await runner.advance(),'RECORDED');
      assert.equal(overview().night.active,0);
      assert.equal(audit(),'2|1');
      assert.equal(query(`SELECT count(*) FROM catalogo_privado.pair_event e JOIN catalogo_privado.pilot_order x
        ON e.order_id=x.ref AND e.approval_hash=x.fingerprint WHERE NOT e.active AND x.operation='disable'
        AND x.consumed IS NOT NULL AND x.night='${pin}' AND e.previous_id=(SELECT order_id FROM catalogo_privado.pair_event WHERE active)`),'1');
      assert.equal(query('SELECT count(*) FROM catalogo_privado.flow_batch'),'0');
      console.log('014',scenario,'pérdida y sustitución detenidas, mismo principal renovado, cierre único del par abierto');
      assert.throws(()=>panel(args));
      continue;
    }
    let gets=0;
    globalThis.fetch=async (url,options)=>{
      if(options.method==='POST')return observed.send(url,options);
      gets++;
      assert.equal(options.method,'GET');
      const i=cases.findIndex(c=>new URL(JSON.parse(c.recipe)[1].url).origin===new URL(url).origin);
      return Object.defineProperty(new Response(vectors[i].outputs[0]),'url',{value:url});
    };
    const uncertain=new Night({...env,CERT_STATION_STEP:{async dispatch(raw){await env.CERT_STATION_STEP.dispatch(raw);throw Error('Sin acuse');}}});
    assert.equal(await uncertain.advance(),'RECONCILE');
    assert.equal(gets,1);
    // El avance siguiente se deriva del recibo confirmado por otra lectura.
    for(let i=2;i<17;i++){
      assert.equal(fixture("SELECT catalogo_privado.pilot_closed(digest) FROM catalogo_privado.pilot_night"),'f');
      assert.equal(await runner.advance(),'RECORDED','orden '+i);
    }
    assert.equal(gets,8);
    assert.equal(observed.total(),34);
    console.log('016 dos observaciones por transición, 34 RPC y 17 órdenes');
    assert.equal(await runner.advance(),'IDLE');
    assert.equal(overview().night.state,'closed');
    await (await import('./visibility.mjs')).testVisibility({pin,cases,fixture,query,sha,signed});
    assert.equal(query('SELECT count(*) FROM catalogo_privado.institutions WHERE is_active'),'0');
    assert.equal(query('SELECT count(*) FROM catalogo_privado.decision'),'2');
    assert.equal(query('SELECT count(*) FROM catalogo_privado.course_state WHERE missing=ARRAY[\'mode\']::text[]'),'1');
    assert.equal(query("SELECT md5(engine::text) FROM catalogo_privado.flow_control WHERE station='FG2'"),before);
  }
  console.log('014 Admin ahora y noche, 17 consumos, 8 recibos, 2 decisiones internas, 1 pendiente y cierre');
}
