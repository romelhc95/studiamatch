// Este proceso se ejecuta al final del banco, con PG por socket aislado y sin HTTP.
import assert from 'node:assert/strict';
import {register} from 'node:module';
import {randomBytes,randomUUID as uuid} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {signedPanel} from './journey.mjs';
import {issuer} from '../../scripts/certificacion/order-proof.mjs';
import {controlPage,settingsPage,controlFields} from '../../admin/cloudflare/management.mjs';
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
  const original=saved();
  assert.ok(original);
  query(`BEGIN; SET LOCAL sm.expected_target='${query(witness)}';
    SET LOCAL sm.owner_request='${JSON.stringify({subject:actor,workName:'Perfil Sintético'})}';
    ${identifyOwnerSQL} COMMIT;`);
  const {signed}=signedPanel(fixture,sha,()=>({actor,verified:Math.floor(Date.now()/1000),expected:'admin'}));
  const panel=(args,level)=>{
    const [body,signature]=signed('manage',args,level);
    return JSON.parse(rpc('panel','SELECT catalogo_privado.panel_command('+literal(body)+','+literal(signature)+');'));
  };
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
  const now=Math.floor(Date.now()/1000),until=now+86400;
  let reads=0, approvals=0;
  const vectors=JSON.parse(readFileSync('profiles011.json'));
  await (await import('./night.mjs')).testNight({sha,witness,approver,operator,keys,panel,signed,query,fixture,vectors,Flow,Approve,Origin,
    switchTo:value=>{database=value;}});
  database='weekly_lab';engineReads=0;
  for(const [index,v] of vectors.entries()){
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
        assert.ok(html.includes('control:confirm-order:0') && html.includes(row.url) && html.includes(digest));
        assert.ok(!html.includes(row.ref) && !html.includes(proofs.operator) && !html.includes(proofs.verifier));
      }
      const move='control:confirm-order:0';
      const form=new URLSearchParams({move,reason:args.reason});
      assert.deepEqual(controlFields(move,form),['view','move','reason']);
      const res=await controlPage({previous:{controls},form},async(op,params,write)=>{
        assert.equal(op,'manage');
        if(write)assert.deepEqual(params,args);
        return panel(params);
      },{});
      assert.equal(res.view.status,'ok');
      assert.equal(res.view.controls.orders[0].state,'confirmed');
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
