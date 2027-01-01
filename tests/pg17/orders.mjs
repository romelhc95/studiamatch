// Este proceso se ejecuta al final del banco, con PG por socket aislado y sin HTTP.
import assert from 'node:assert/strict';
import {register} from 'node:module';
import {randomBytes,randomUUID as uuid} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {signedPanel} from './journey.mjs';
import {issuer} from '../../scripts/certificacion/order-proof.mjs';
import {settingsPage,controlFields} from '../../admin/cloudflare/management.mjs';
import {identifyOwnerSQL,orderDestinationSQL,orderObservationSQL,proposeSQL,pairSQL,orderReceiptSQL} from '../../db/free-nueva/contrato.mjs';
import {evidenceSQL} from '../../web/scripts/evidencia-certificacion.mjs';
import {dmc} from '../../scripts/certificacion/dmc.mjs';
import {extractorPin} from '../../scripts/certificacion/course.mjs';

const literal=s=>"'"+String(s).replaceAll("'","''")+"'";
let database='weekly_lab';
function query(input,user='postgres'){
  return execFileSync('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-d',database,'-U',user,
    '-v','ON_ERROR_STOP=1'],{input,encoding:'utf8',timeout:15000,stdio:['pipe','pipe','pipe']}).trim();
}
const fixture=input=>query(input,'supabase_admin');
const rpc=(scope,input)=>fixture('BEGIN;SET LOCAL ROLE sm_cert_'+scope+'; '+input+' COMMIT;');
const saved=()=>query("SELECT md5(engine::text) FROM catalogo_privado.flow_control WHERE station='FG2' AND jsonb_array_length(engine)=2");
const fail=fn=>assert.throws(fn,e=>Boolean(e.stderr));
export async function testOrders(sha,actor,witness){
  assert.equal(query("SELECT inet_server_addr() IS NULL AND current_setting('listen_addresses')='' AND current_setting('cluster_name') LIKE 'sm_lab_%'"),'t');
  (await import('./release.mjs')).metadata(fixture,witness);
  const original=saved();
  assert.ok(original);
  query(`BEGIN; SET LOCAL sm.expected_target='${query(witness)}';
    SET LOCAL sm.owner_request='${JSON.stringify({subject:actor,workName:'Perfil Sintético'})}';
    ${identifyOwnerSQL} COMMIT;`);
  let expectedRole='admin';
  const {signed}=signedPanel(fixture,sha,()=>({actor,verified:Math.floor(Date.now()/1000),expected:expectedRole}));
  const panel=(args,level)=>{
    const [body,signature]=signed('manage',args,level);
    return JSON.parse(rpc('panel','SELECT catalogo_privado.panel_command('+literal(body)+','+literal(signature)+');'));
  };
  const serviceStep=await (await import("./routine.mjs")).routineBank(fixture,name=>{database=name;},witness,query);
  // El canal se limita al socket de la copia desechable. Ambas firmas y el control MFA son reales.
  database='sources_lab';
  {
    const {panelPort}=await import('../../scripts/certificacion/ports.mjs');
    const {project,version}=await import('../../scripts/certificacion/services/https.mjs');
    const {panelResult}=await import('../../admin/cloudflare/panel.mjs');
    const {readQueue}=await import('../compiled/queue.js');
    const {createHmac}=await import('node:crypto');
    const channel=fixture("SELECT pg_get_functiondef('catalogo_privado.https_channel()'::regprocedure)");
    const socket=channel.replace("db='postgres' AND tls","db='"+database+"' AND inet_server_addr() IS NULL");
    assert.notEqual(channel,socket);
    const session=uuid(),sessionProof=sha(session),key=randomBytes(32);
    const port=panelPort({project,version,query(statement,args){
      assert.equal(statement,'SELECT catalogo_privado.panel_command($1,$2) AS value');
      const iat=Math.floor(Date.now()/1000);
      const claims={role:'authenticated',sub:actor,session_id:session,aal:'aal2',aud:'authenticated',
        iss:'https://'+project+'.supabase.co/auth/v1',exp:iat+60,amr:[{method:'totp',timestamp:iat}]};
      const body=JSON.stringify({version,scope:'panel',op:'panel_command',args,nonce:uuid(),target:fixture(witness),iat,session:sessionProof});
      const signature=createHmac('sha256',key).update('sm-https-008-v1\n'+body).digest('hex');
      const value=JSON.parse(fixture(`BEGIN; ${socket.replace("db='sources_lab'","db='"+database+"'")};
        UPDATE admin_privado.https_keys SET k=decode('${key.toString('hex')}','hex') WHERE scope='panel';
        SET LOCAL SESSION AUTHORIZATION authenticator; SET LOCAL ROLE authenticated;
        SET LOCAL request.method='POST'; SET LOCAL request.path='/rpc/sm_panel';
        SET LOCAL request.headers='{}';SET LOCAL request.jwt.claims='${JSON.stringify(claims)}';
        SELECT public.sm_panel(${literal(body)},${literal(signature)});
        ${database==='automatic_lab'?'SET LOCAL SESSION AUTHORIZATION DEFAULT; SET LOCAL ROLE NONE; '+channel+'; COMMIT;':'ROLLBACK;'}`)).value;
      return {rows:[{value}]};
    }});
    const read=async(op,args)=>panelResult(op,args,await port.command(...signed(op,args,'aal2',sessionProof)));
    database='automatic_lab';
    const current=()=>fixture("SELECT count(*) FROM catalogo_privado.service_catalog WHERE visible");
    const save=args=>read('admin_update_course',args);
    const role=value=>{
      fixture("UPDATE admin_privado.memberships SET role="+literal(value)+",active=true,generation=gen_random_uuid() WHERE user_id="+literal(actor));
      expectedRole=value;
    };
    role('user');
    const list=await readQueue(read,{});
    assert.equal(list.view.items.filter(i=>i.capture).length,1);
    const index=list.view.items.findIndex(i=>i.capture.source.startsWith('https://posgrado.utec.'));
    assert.ok(index>=0);
    let editor=await readQueue(read,{previous:list.state,form:new URLSearchParams({move:'capture:'+index})},save);
    assert.equal(editor.view.capture.service,true);
    assert.equal(current(),'0');
    const decide=(move,mode)=>readQueue(read,{previous:editor.state,form:new URLSearchParams({
      ...Object.fromEntries(Object.entries(editor.view.capture.fields).map(([k,v])=>[k,v??''])),
      move,mode,reason:'Contraste editorial sintético'})},save);
    const job=editor.state.editingCapture.job;
    const forbid=async version=>assert.rejects(save({p_course_id:fixture("SELECT course_key FROM catalogo_privado.routine_catalog WHERE job="+literal(job)),
      p_version:version,p_reason:'Retirada no permitida',p_manual_overrides:{capture:job,publication:'withdraw'}}));
    assert.equal(editor.view.capture.reviewer,true);
    await forbid(0);
    await assert.rejects(decide('capture-withdraw','Virtual'));
    await assert.rejects(read('manage',{action:'overview'}));
    await assert.rejects(read('settings',{action:'run',station:'FG2'}));
    await assert.rejects(read('contacts',{}));
    await assert.rejects(port.command(...signed('admin_get_course_queue_facets',{capture:job},'aal1',sessionProof)));
    editor=await decide('capture-save','Virtual');
    assert.equal(current(),'0');
    assert.equal((await decide('capture-preview','Virtual')).view.capture.display.mode,'Virtual');
    assert.equal((await decide('capture-publish','Virtual')).view.capturePublished,true);
    assert.equal(current(),'1');
    await forbid(2);
    assert.ok(!(await read('admin_get_course_queue_facets',{capture:job}))[0].analysis?.length);
    role('admin');
    const again=await readQueue(read,{});
    editor=await readQueue(read,{previous:again.state,form:new URLSearchParams({move:'capture:'+again.state.captures.indexOf(job)})},save);
    assert.deepEqual(editor.view.capture.history.map(x=>x.role),['user','user']);
    assert.equal(editor.view.capture.visible,true);
    assert.equal(current(),'1');
    await serviceStep.verifyEditorial(false);
    editor=await decide('capture-withdraw','Virtual');
    assert.equal(editor.view.capture.visible,false);
    assert.equal(current(),'0');
    assert.deepEqual(editor.view.capture.history.map(x=>x.role),['admin','user','user']);
    role('user');
    await assert.rejects(save({p_course_id:fixture("SELECT course_key FROM catalogo_privado.routine_catalog WHERE job="+literal(job)),p_version:3,
      p_reason:'No anular el veto',p_manual_overrides:{capture:job,publication:'publish'}}));
    role('admin');
    editor=await decide('capture-publish','Virtual');
    assert.equal(current(),'1');
    editor=await decide('capture-withdraw','Virtual');
    assert.equal(current(),'0');
    await serviceStep.verifyEditorial(true);
    console.log('021 user con MFA revisa, guarda y publica, veto exclusivo admin');
    console.log('021 revisión firmada, publicación y veto auditados');
    database='sources_lab';
    const page=await readQueue(read,{});
    assert.equal(page.view.total,3);
    assert.equal(page.view.readings,3);
    assert.ok(page.view.items.every(x=>x.capture.private&&!x.capture.editable));
    const pending=await readQueue(read,{previous:page.state,form:new URLSearchParams({
      move:'filter',institution:'',quality:'',editorial:'pending_review'})});
    assert.equal(pending.view.total,1);
    const capture=page.state.pages[0].ids[0];
    const prior=signed('admin_get_course_queue_facets',{capture},'aal2',sessionProof);
    // Solo en el clon descartable de fuentes, después de probar la lectura Admin.
    fixture("UPDATE admin_privado.memberships SET active=false WHERE user_id="+literal(actor));
    await assert.rejects(port.command(...prior));
    fixture("UPDATE admin_privado.memberships SET role='user',active=true,generation=gen_random_uuid() WHERE user_id="+literal(actor));
    expectedRole='user';
    assert.equal((await read('admin_get_course_queue_facets',{capture}))[0].analysis,null);
    fixture("UPDATE catalogo_privado.routine_source SET enabled=true,until_at=now()+interval '1 hour' WHERE id IN (SELECT source FROM catalogo_privado.routine_run WHERE result->>'state'='review')");
    assert.equal((await readQueue(read,{})).view.total,0);
    assert.deepEqual((await read('admin_get_course_queue_facets',{}))[0].issues,[]);
    await assert.rejects(read('admin_update_course',{p_course_id:capture,p_manual_overrides:{capture,name:'Ensayo'},p_version:0,p_reason:'Cambio privado'}));
    expectedRole='admin';
    console.log('018 suspensión y aislamiento de capturas privadas frente a user');
    console.log('018 Panel y sm_panel PG17, tres capturas privadas y una pendiente');
  }
  // Calendario con MFA sintética en la copia independiente del servicio.
  database='routine_lab';
  const schedule=()=>panel({action:'overview'}).flows.find(x=>x.station==='FG1');
  const monthly={action:'schedule',station:'FG1',minute:0,days:[7],lastSunday:true,paused:false,
    reason:'Último domingo del mes',scheduleRevision:schedule().scheduleRevision};
  const save=(args,level)=>{
    const [body,sig]=signed('settings',args,level);
    return JSON.parse(rpc('panel','SELECT catalogo_privado.panel_command('+literal(body)+','+literal(sig)+');'));
  };
  fail(()=>save(monthly,'aal1'));
  fail(()=>save({...monthly,days:[6]}));
  assert.equal(save(monthly).committed,true);
  fail(()=>save(monthly));
  const applied=schedule();
  assert.equal(applied.lastSunday,true);
  const poll=()=>serviceStep('poll',{station:'FG1'});
  assert.equal(poll(),null);
  const start={action:'run',station:'FG1',scheduleRevision:applied.scheduleRevision};
  fail(()=>save(start,'aal1'));assert.equal(save(start).committed,true);fail(()=>save(start));
  assert.equal(schedule().pending,true); assert.equal(schedule().next,applied.next);
  const job=poll(); assert.equal(job.slot,'admin');assert.equal(poll(),null);
  assert.equal(schedule().next,applied.next);
  assert.equal(schedule().pending,false);
  fixture("UPDATE catalogo_privado.flow_control SET maintenance=true WHERE station='FG1'");
  const task=serviceStep('take',{station:'FG1',...job});assert.ok(task.job);
  serviceStep('finish',{station:'FG1',...job,job:task.job,data:{status:503}});
  assert.equal(serviceStep('take',{station:'FG1',...job,seq:2}),null);
  assert.equal(schedule().history[0].status,'503');
  assert.equal(schedule().history[0].state,'error');
  const total=()=>Number(fixture("SELECT count(*) FROM catalogo_privado.routine_execution WHERE station='FG1'"));
  const reset=()=>fixture("UPDATE catalogo_privado.flow_control SET requested_at=NULL WHERE station='FG1'; UPDATE catalogo_privado.routine_execution SET started=started-interval '2 minutes' WHERE station='FG1'");
  fixture("UPDATE catalogo_privado.routine_source SET spacing=600 WHERE directory");
  reset();
  const before=total();
  assert.equal(save(start).committed,true);
  const empty=poll();
  assert.equal(serviceStep('take',{station:'FG1',...empty}),null);
  assert.equal(total(),before+1);
  assert.equal(schedule().history[0].state,'idle');
  assert.deepEqual(schedule().history[0].captures,[]);
  assert.ok(schedule().history[0].duration>=0);
  assert.equal(poll(),null);
  reset();
  assert.equal(serviceStep('take',{station:'FG1',run:'21'}),null);
  fail(()=>serviceStep('take',{station:'FG1',run:'21'}));
  assert.equal(total(),before+2);
  assert.equal(schedule().history[0].state,'idle');
  assert.equal(schedule().history[0].actions,true);
  console.log('016 Admin y Actions vacíos y error 503, un historial por ejecución');
  assert.equal(schedule().next,null);
  const [facets,proof]=signed('admin_get_course_queue_facets',{});
  const queue=JSON.parse(rpc('panel','SELECT catalogo_privado.panel_command('+literal(facets)+','+literal(proof)+');'));
  assert.ok(Array.isArray(queue.issues));
  assert.ok(panel({action:'overview'}).flows.find(f=>f.station==='FG2').history.length>0);
  fixture("UPDATE catalogo_privado.flow_control SET maintenance=false,last_sunday=false,week_mask=127,completed_at=now(),local_minute=floor(extract(epoch FROM (now() AT TIME ZONE 'America/Lima')::time)/60) WHERE station='FG1'");
  reset();
  assert.equal(save(start).committed,true);
  const joined=poll();assert.equal(joined.slot,'admin');
  assert.deepEqual(serviceStep('take',{station:'FG1',run:'22'}),{joined:true});
  assert.equal(serviceStep('watch',{station:'FG1',run:'22'}),'joined');
  assert.equal(serviceStep('take',{station:'FG1',...joined}),null);
  assert.equal(total(),before+3);
  const row=schedule().history[0];
  assert.ok(row.manual&&row.calendar&&row.actions);
  assert.ok(schedule().last);
  assert.equal(poll(),null);
  fail(()=>serviceStep('take',{station:'FG1',run:'22'}));
  fixture("UPDATE catalogo_privado.routine_source SET spacing=2 WHERE directory; UPDATE catalogo_privado.routine_run SET began=began-interval '2 minutes' WHERE station='FG1'");
  const lost=serviceStep('take',{station:'FG1',run:'23'});
  assert.ok(lost.job);
  fail(()=>serviceStep('take',{station:'FG1',run:'24'}));
  fixture("UPDATE catalogo_privado.routine_run SET began=began-interval '31 seconds' WHERE execution='23'");
  assert.equal(schedule().history[0].state,'uncertain');
  fail(()=>serviceStep('take',{station:'FG1',run:'23'}));
  fail(()=>serviceStep('finish',{station:'FG1',run:'23',job:lost.job,data:{status:200}}));
  assert.equal(total(),before+4);
  serviceStep.reconcile('23');
  fail(()=>serviceStep.reconcile('23'));
  fail(()=>serviceStep('take',{station:'FG1',run:'23'}));
  const reconciled=schedule().history[0];
  assert.equal(reconciled.state,'reconciled');assert.equal(reconciled.captures[0].status,null);
  assert.equal(total(),before+4);
  console.log('016 coincidencia triple sin perder ventana, acuse incierto bloqueado');
  console.log('016 botón manual durante pausa, reserva única y calendario independiente');
  assert.deepEqual(applied.days,[7]);
  assert.equal(fixture("SELECT catalogo_privado.month_slot('2028-02-20 00:00',0,NULL)"),'2028-02-27 00:00:00');
  assert.equal(fixture("SELECT catalogo_privado.month_slot('2028-02-27 00:00',0,NULL)"),'2028-03-26 00:00:00');
  database='weekly_lab';
  console.log('016 calendario mensual, MFA, edición obsoleta y cambio de mes');
  const target=query('SET search_path=pg_catalog; '+orderDestinationSQL);
  assert.match(target,/^[a-f0-9]{64}$/);
  const approver=sha(actor),operator=sha(uuid()), keys={operator:randomBytes(32),verifier:randomBytes(32)};
  fixture(`INSERT INTO admin_privado.order_keys VALUES
   ('operator',decode('${operator}','hex'),decode('${keys.operator.toString('hex')}','hex'),now()+interval '1 hour'),
   ('verifier',decode('${sha(uuid())}','hex'),decode('${keys.verifier.toString('hex')}','hex'),now()+interval '1 hour')`);
  for(const scope of ['approve','panel','flow','site','enrol']){
    fail(()=>rpc(scope,'SELECT * FROM admin_privado.order_keys;'));
    fail(()=>rpc(scope,'SELECT * FROM catalogo_privado.pilot_order;'));
  }
  register('./order-loader.mjs',import.meta.url);
  const {default:Flow}=await import('../../scripts/certificacion/services/flow.mjs');
  const {default:Approve,Origin}=await import('../../scripts/certificacion/services/approve.mjs');
  const {Manual}=await import('../../scripts/certificacion/services/manual.mjs');
  let engineReads=0;
  globalThis.orderDatabase=scope=>({project:'qulwlgpjoqkkwzinqsjh',version:'20261229032727',
    query(statement,values){
      assert(['approve','flow'].includes(scope));
      const input=statement.replace(/\$(\d+)/g,(_,n)=>literal(values[+n-1]));
      const result=rpc(scope,'SELECT to_json(value) FROM ('+input+') q;');
      if(statement.includes('engine_for(')){assert.equal(result,'');engineReads++;}
      return {rows:[{value:result?JSON.parse(result):null}]};
    }});
  let reads=0, approvals=0;
  const vectors=JSON.parse(readFileSync('profiles011.json'));
  await (await import('./night.mjs')).testNight({sha,witness,approver,operator,keys,panel,signed,query,fixture,vectors,Flow,Approve,Origin,
    switchTo:value=>{database=value;}});
  database='weekly_lab';engineReads=0;
  for(const [index,v] of vectors.entries()){
    const now=Math.floor(Date.now()/1000),until=now+86400;
    const rule=JSON.parse(v.recipe)[1];
    rule.category_name=['Programación','Ingeniería de datos','Inteligencia artificial'][index];
    rule.zone='America/Lima';rule.category=uuid();
    const {institution,url}=rule, origin=new URL(url).origin, extractor=extractorPin(rule);
    const pair=query(`SELECT encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex')
      FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
      WHERE i.id='${institution}'`);
    const enable={action:'enable',id:uuid(),institution,target,operator,approver,pair,origin,extractor,
      site_type:rule.reader.type,since:String(now),until:String(now+200),auto_until:String(until),
      ...index===0&&{extra_seed:url}};
    // Dos lecturas frescas por conexión nueva. La separación física de custodios
    // y el inventario del montaje TLS se representan con dobles en este banco.
    const inspect=()=>({...JSON.parse(query('BEGIN READ ONLY;SET LOCAL search_path=pg_catalog; '+
      orderObservationSQL.replace('$1',literal(institution))+'; ROLLBACK;')),
      siteClosed:true,engineAbsent:true,manualOnly:true,tlsVerified:true,separated:true,priorReconciled:true});
    const run=(doc,withEngine=false,loseReceipt=false)=>{
      const raw=JSON.stringify(doc);
      const env={CERT_COMMAND:raw,CERT_ORDER_SHA256:sha(raw),CERT_PAIR:pair,CERT_ORIGIN:origin,CERT_INSTITUTION:institution};
      if(withEngine)env.CERT_ENGINE={};
      if(doc.kind==='origin')env.CERT_ORIGIN_APPROVAL=new Origin(env);
      else env.CERT_FLOW=new Flow({...env,CERT_APPROVER:new Approve(env)});
      if(loseReceipt){
        const channel=env.CERT_FLOW;
        env.CERT_FLOW={async run(command){
          const result=await channel.run(command);
          assert.ok(result.capture);
          throw Error('Acuse perdido después del registro');
        }};
      }
      const instanceId=doc.order.job??doc.order.approval;
      return new Manual(env).run({instanceId},{do:(_,policy,f)=>{
        assert.equal(policy.retries.limit,0);return f({attempt:1});
      }});
    };
    const pairCommand=o=>query(`BEGIN;SET LOCAL sm.pair_order=${literal(JSON.stringify(o))};
      SET LOCAL sm.approval='${sha(JSON.stringify(o))}'; SET LOCAL sm.expected_target='${target}';
      SET LOCAL sm.operator='${operator}';SET LOCAL sm.approver='${approver}';${pairSQL} COMMIT;`);
    const inbox=()=>panel({action:'overview'}).orders;
    async function propose(doc){
      const raw=JSON.stringify(doc), digest=sha(raw);
      const policy={target,digest,pair,institution,origin,cutoff:until*1000};
      const sign=(purpose,extra={})=>issuer({...policy,purpose},keys[purpose],async()=>({...inspect(),...extra}))(raw);
      const proofs={operator:await sign('operator'),verifier:await sign('verifier')};
      const submit=(s=proofs,text=raw)=>query(`BEGIN;SET LOCAL sm.command=${literal(text)};
        SET LOCAL sm.proofs=${literal(JSON.stringify(s))};${proposeSQL} COMMIT;`);
      if(!approvals){
        for(const invalid of [{target:sha('otro')},{engineAbsent:false},{siteClosed:false},{separated:false},{manualOnly:false}])
          await assert.rejects(sign('verifier',invalid));
        await assert.rejects(sign('verifier',{priorReconciled:false}));
        await assert.rejects(sign('verifier',{tlsVerified:false}));
        fail(()=>submit({operator:proofs.operator}));
        fail(()=>submit({...proofs,verifier:proofs.operator}));
        fail(()=>submit(proofs,raw+' '));
        fail(()=>pairCommand(doc));
      }
      submit();
      fail(()=>submit());
      const controls=panel({action:'overview'}), row=controls.orders[0];
      assert.equal(row.digest,digest);
      assert.equal(row.state,'pending');
      assert.ok(row.url.startsWith(origin+'/'));
      assert.equal(row.target,target);
      const args={action:'confirm_order',ref:row.ref,digest,reason:'Validación de laboratorio'};
      fail(()=>panel({...args,digest:sha('sustitución')}));
      if(!approvals){
        fail(()=>panel(args,'aal1'));
        fail(()=>pairCommand(doc));
        fail(()=>panel({...args,reason:' '}));
        const html=settingsPage({controls,csrf:'vista'},String,(move,label)=>move+label);
        assert.doesNotMatch(html,/control:confirm-order:/);
        assert.ok(!html.includes(row.ref) && !html.includes(proofs.operator) && !html.includes(proofs.verifier));
      }
      const move='control:confirm-order:0';
      assert.equal(controlFields(move),undefined);
      assert.equal(panel(args).committed,true);
      assert.equal(panel({action:'overview'}).orders[0].state,'confirmed');
      fail(()=>panel(args));
      approvals++;
      return ()=>{
        const receipt=query('BEGIN READ ONLY;SET LOCAL search_path=pg_catalog; '+
          orderReceiptSQL.replace('$1',literal(row.ref)).replace('$2',literal(digest))+'; ROLLBACK;');
        assert.ok(receipt.startsWith(row.ref+'|'+row.action+'|'));
        assert.equal(inbox().find(x=>x.ref===row.ref).state,'recorded');
      };
    }
    if(!index){
      await assert.rejects(propose({...enable,until:String(now+301)}));
      await assert.rejects(propose({...enable,auto_until:String(until+1)}));
      await assert.rejects(propose({...enable,approver:operator}));
    }
    const opened=await propose(enable);
    fail(()=>pairCommand({...enable,id:uuid()}));
    if(!index){
      // La revocación de una de las capacidades invalida incluso una orden confirmada.
      const before=fixture("SELECT expires::text FROM admin_privado.order_keys WHERE purpose='verifier'");
      fixture("UPDATE admin_privado.order_keys SET expires=now() WHERE purpose='verifier'");
      fail(()=>pairCommand(enable));
      fixture("UPDATE admin_privado.order_keys SET expires="+literal(before)+" WHERE purpose='verifier'");
    }
    pairCommand(enable);opened();fail(()=>pairCommand(enable));
    const window=()=>({since:Date.now()-1000,until:Date.now()+160000});
    const job=(station,extra)=>({kind:'run',...window(),order:{station,institution,pair,job:uuid(),actor:operator,
      url:station==='FG1'&&index===2?dmc.index:url,...extra},...station!=='FG3'&&{rule}});
    const first=job('FG1',{extractor});
    globalThis.fetch=async (target,options)=>{
      assert.ok([first.order.url,url].includes(target));assert.equal(options.method,'GET');
      reads++;
      return Object.defineProperty(new Response(v.outputs[0]),'url',{value:target});
    };
    const step=async (item,state)=>{
      const before=reads;
      const verify=await propose(item);
      assert.equal((await run({...item,until:item.until-1})).state,'UNCONFIRMED');
      assert.equal(reads,before);
      if(item.order.station==='FG2'){
        assert.equal((await run(item,true)).state,'UNCONFIRMED');
        assert.equal(reads,before);
      }
      const loss=index===1 && item.order.station==='FG2';
      const result=await run(item,false,loss);
      assert.equal(result.state,loss?'UNCONFIRMED':state);
      verify(); // Si se pierde el acuse, conciliar por ref y huella.
      assert.equal((await run(item)).state,'UNCONFIRMED');
      assert.equal(reads,before+(item.kind==='origin'?0:1));
      return result;
    };
    const proposal=(await step(first,'PROPOSED')).proposal;
    const originOrder={kind:'origin',...window(),order:{institution,pair,origin,actor:approver,proposal,
      approval:uuid(),until:new Date(until*1000).toISOString()}};
    await assert.rejects(propose({...originOrder,order:{...originOrder.order,actor:operator}}));
    await step(originOrder,'APPROVED');
    const second=job('FG2',{source:proposal,extractor});
    await step(second,'CAPTURED');
    const decision=query("SELECT request_id FROM catalogo_privado.decision WHERE course_id='"+rule.course+"'");
    if(index===2){
      assert.equal(decision,'');
      assert.equal(query("SELECT missing FROM catalogo_privado.course_state WHERE course_id='"+rule.course+"'"),'{mode}');
    }else{
      assert.ok(decision);
      assert.equal(query("SELECT valid_until<=to_timestamp("+until+") FROM catalogo_privado.decision WHERE request_id='"+decision+"'"),'t');
      assert.equal(rpc('site',"SELECT catalogo_privado.live_edition('"+decision+"') IS NULL;"),'t');
      const grant=JSON.parse(fixture("BEGIN READ ONLY;SET LOCAL ROLE sm_catalog_owner;SELECT binding FROM ("+
        evidenceSQL.replace('$1::uuid[]',"ARRAY['"+decision+"']::uuid[]")+") q; ROLLBACK;"));
      const third={...job('FG3',{source:proposal,approval:decision,massFailure:false}),grant};
      const observed=await step(third,'OBSERVED');
      assert.equal(observed.status,200);assert.equal(observed.down,false);
      assert.equal(query("SELECT matched FROM catalogo_privado.observation WHERE round_id='"+observed.round+"'"),'t');
    }
    const {auto_until,extra_seed,extractor:omit,...stop}=enable;
    const close={...stop,id:uuid(),action:'disable',previous:enable.id};
    const closed=await propose(close);
    pairCommand(close);closed();
  }
  assert.equal(engineReads,3);
  assert.equal(saved(),original);
  assert.equal(approvals,17);assert.equal(reads,8);
  assert.equal(query("SELECT count(*) FROM catalogo_privado.pilot_order WHERE consumed IS NOT NULL AND reason IS NOT NULL"),'17');
  assert.equal(query("SELECT count(*) FROM catalogo_privado.institution_profiles WHERE NOT is_active"),'28');
  assert.equal(query("SELECT count(*) FROM catalogo_privado.flow_control WHERE last_slot IS NOT NULL"),'0');
  console.log('013 Admin AAL2, dos firmas separadas, 17 autorizaciones y consumos únicos, 8 recibos, Site cerrado y sin IA');
}
