// Copia PG17 del corte sin eventos. Operador postgres ordinario y grupos de 008
// sin LOGIN. Solo el arranque local selecciona esos grupos, como en journey.mjs.
import assert from 'node:assert/strict';
import {randomUUID as uuid} from 'node:crypto';
import {spawn,execFileSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {readFileSync} from 'node:fs';
import {pilotSQL} from '../../db/free-nueva/conciliar.mjs';
import {editions} from '../../scripts/certificacion/editions.mjs';
import {courseReader,extractorPin} from '../../scripts/certificacion/course.mjs';
import {runStation} from '../../scripts/certificacion/station.mjs';
import {providers} from '../../scripts/certificacion/providers.mjs';
import {custody} from '../../scripts/certificacion/custody.mjs';
import {dmc} from '../../scripts/certificacion/dmc.mjs';

const bin='/usr/lib/postgresql/17/bin/',db='types_lab';
const flags=['-w','-U','supabase_admin'];
const args=['-X','-qAt','-w','-v','ON_ERROR_STOP=1','-d',db,'-U'];
const exec=(input,user='postgres')=>execFileSync(bin+'psql',[...args,user],
  {input,encoding:'utf8',timeout:15000,stdio:['pipe','pipe','pipe']}).trim();
const service=(role,statement)=>'BEGIN; SET LOCAL ROLE sm_cert_'+role+'; '+statement+' COMMIT;';
const denied=(statement,why,user)=>assert.throws(()=>exec(statement,user),err=>err.stderr.includes(why));
const arg=q=>"'"+JSON.stringify(q).replaceAll("'","''")+"'::jsonb";
const admit=q=>service('approve','SELECT catalogo_privado.admit_station('+arg(q)+');');
const record=q=>service('flow','SELECT catalogo_privado.run_station('+arg(q)+');');
const rpc=s=>exec(s,'supabase_admin');
const reject=(s,msg)=>denied(s,msg,'supabase_admin');

// El segundo backend debe haber esperado al primero y fallar por el motivo previsto.
async function race(first,second,user,reason){
  const peers=[];
  try{
    for(let i=0;i<2;i++){
      const ps=spawn(bin+'psql',[...args,user],{timeout:15000,stdio:['pipe','pipe','pipe']});
      const lines=createInterface({input:ps.stdout})[Symbol.asyncIterator]();
      const peer={ps,done:once(ps,'close'),line:async()=>(await lines.next()).value,error:''};
      peers.push(peer);
      ps.stderr.on('data',buf=>{peer.error+=buf;});
      ps.stdin.write('SELECT pg_backend_pid();\n');
      peer.pid=Number(await peer.line());
    }
    const [a,b]=peers;
    assert.ok(first.endsWith(' COMMIT;'));
    a.ps.stdin.write(first.slice(0,-8)+" SELECT 'held';\n");
    if(user==='supabase_admin')assert.equal(await a.line(),'t');
    assert.equal(await a.line(),'held',a.error);
    b.ps.stdin.end(second+'\n');
    const until=Date.now()+1500;
    while(exec('SELECT '+a.pid+'=ANY(pg_blocking_pids('+b.pid+'))')!=='t'){
      assert.ok(Date.now()<until,'Falta contención');
      await new Promise(resolve=>setTimeout(resolve,15));
    }
    a.ps.stdin.end('COMMIT;\n');
    assert.equal((await a.done)[0],0);
    assert.equal((await b.done)[0],3);
    assert.ok(b.error.includes(reason),b.error);
  }finally{
    for(const {ps} of peers)if(ps.exitCode===null)ps.kill();
  }
}

export async function testTypes(args){
  // Dos copias independientes del mismo corte. Solo cambia la autorización de la política.
  await scenario(args,false);
  await scenario(args,true);
  // Una autorización con la huella exacta de cada categoría en un corte independiente.
  for(const label of ['Consultar','A consultar','Sin confirmar','None','nan','Consulta','¿CONSULTA?','«¡Á  \u00a0 CónsUlTáR!»'])
    await scenario(args,true,{label,valid:false});
  for(const label of ['Data','Nanotecnología','Consulta de datos'])await scenario(args,true,{label,valid:true});
}

async function scenario({sql,pair,order,command,sha,pin,member},auto,category){
  assert.equal(sql("SELECT current_database()='replay_lab' AND current_setting('listen_addresses')='' AND inet_server_addr() IS NULL"),'t');
  execFileSync(bin+'createdb',[...flags,'-O','postgres','-T','replay_lab',db]);
  try{
    const target=exec("SELECT encode(sha256(convert_to(concat_ws('|','sm-pair-v1',current_setting('cluster_name'),current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),'UTF8')),'hex')");
    const act=o=>command(o,undefined,undefined,target);
    const make=(n,site_type,origin)=>{
      const institution=exec("SELECT md5('laboratorio"+n+"')::uuid");
      return {...order,id:uuid(),target,site_type,institution,pair:pair(institution),origin};
    };
    const seed='https://posgrado.utec.edu.pe/cursos/programa-en-python';
    const ssr={...make(12,'traditional_ssr','https://posgrado.utec.edu.pe'),extra_seed:seed},other=make(2,ssr.site_type,'https://dos.invalid');
    const spa=make(5,'spa_js_heavy','https://www.datapath.ai'),shop=make(3,'ecommerce',dmc.origin);
    const vectors=JSON.parse(readFileSync(new URL('./profiles011.json',import.meta.url)));
    if(category){
      const v=vectors[0],rule=JSON.parse(v.recipe)[1];
      rule.category_name=category.label;
      const reader=courseReader(rule);
      v.recipe=reader.recipe;
      v.extractor=extractorPin(rule);
      v.outputs[2]=JSON.stringify(reader.classified(JSON.parse(v.outputs[1])));
    }
    const names=vectors.map(v=>JSON.parse(v.outputs[2]).name);
    for(const [n,o] of [ssr,spa,shop].entries()){
      o.extractor=vectors[n].extractor;
      if(auto)o.auto_until=String(Number(order.until)+3600);
    }
    if(auto)denied(act({...ssr,extractor:undefined}),'Orden no acreditada');
    denied(act({...ssr,auto_until:order.since}),'Orden no acreditada');
    const untouched=()=>exec(`SELECT count(*),md5(string_agg(row(i,p,i.xmin,i.ctid,p.xmin,p.ctid)::text,',' ORDER BY i.id))
      FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
      WHERE i.id NOT IN ('${ssr.institution}','${spa.institution}','${shop.institution}') AND NOT i.is_active AND NOT p.is_active`);
    const inactive=untouched();
    assert.match(inactive,/^25[|][a-f0-9]{32}$/);
    const events=[];
    const proof=active=>{
      const evidence=events.map(o=>({raw:JSON.stringify(o),approval:sha(JSON.stringify(o))}));
      const read=items=>JSON.parse(exec('BEGIN READ ONLY; SET LOCAL search_path=pg_catalog; '+pilotSQL(pin,items)+'; ROLLBACK;'));
      assert.deepEqual(read(evidence),{pairs:28,active,events:events.length,verified:true});
      assert.equal(read(evidence.slice(1)).verified,false);
      assert.equal(read([evidence[1],...evidence.slice(1)]).verified,false);
    };
    denied(act({...ssr,site_type:spa.site_type}),'Par, origen');
    denied(act({...ssr,site_type:undefined}),'Orden no acreditada');
    denied(act({...ssr,extra_seed:undefined}),'Par, origen');
    denied(act({...ssr,extra_seed:seed+'/'}),'Par, origen');
    denied(act({...spa,extra_seed:seed}),'Par, origen');
    denied(command(ssr,sha(JSON.stringify({...ssr,extra_seed:undefined})),undefined,target),'Orden no acreditada');
    await race(act(ssr),act(other),'postgres','Par, origen');
    exec(act(spa));exec(act(shop));
    events.push(ssr,spa,shop);
    proof(3);
    assert.equal(untouched(),inactive);
    const stop=o=>({...o,id:uuid(),action:'disable',previous:o.id,extractor:undefined,auto_until:undefined,extra_seed:undefined});
    denied(act({...stop(ssr),previous:shop.id}),'Par, origen');
    const context=o=>service('flow',"SELECT catalogo_privado.pair_context('"+o.institution+"');");
    const {operator:actor,approver}=order;
    const jobs=[];
    for(const o of [ssr,spa,shop]){
      const ctx=JSON.parse(rpc(context(o)));
      assert.equal(ctx.profile.site_type,o.site_type);
      const who=o.institution;
      if(o===ssr){
        assert.deepEqual(ctx.seeds,[o.origin+'/cursos',seed]);
        assert.deepEqual(ctx.profile.seed_urls,ctx.seeds);
        assert.equal(exec("SELECT jsonb_array_length(seed_urls) FROM catalogo_privado.institution_profiles WHERE institution_id='"+who+"'"),'1');
        if(auto&&!category)console.log('010 SSR enlace adicional en orden cotejada, proyección directa y perfil original intacto');
      }
      const fg1={extractor:o.extractor,institution:who,actor,pair:o.pair,job:uuid(),station:'FG1',url:o===shop?dmc.index:ctx.seeds.at(-1)};
      const url=o===shop?dmc.url:fg1.url;
      const raw=sha('Listado sintético '+o.site_type);
      if(o===ssr)reject(admit({...fg1,url:ctx.seeds[0]}),'Sin permiso');
      reject(admit({...fg1,pair:other.pair}),'Sin permiso');
      reject(admit({...fg1,extractor:sha('otro')}),'Sin permiso');
      assert.equal(rpc(admit(fg1)),'t');
      reject(record({...fg1,status:200,raw}),'Falta evidencia');
      reject(record({...fg1,status:200,raw,candidate:other.origin+'/ficha'}),'Falta evidencia');
      const {proposal:src}=JSON.parse(rpc(record({...fg1,status:200,raw,candidate:url})));
      reject(admit({...fg1,job:uuid()}),'Sin permiso');
      const grant=(by,origin)=>service('approve',`SELECT catalogo_privado.approve_origin('${who}','${src}',
        '${uuid()}',decode('${by}','hex'),'${origin}',decode('${o.pair}','hex'),clock_timestamp()+interval '5 days');`);
      const fg2={...fg1,job:uuid(),station:'FG2',source:src,url};
      reject(admit(fg2),'Sin permiso');
      reject(grant(actor,o.origin),'Propuesta no disponible');
      reject(grant(approver,other.origin),'Origen no acreditado');
      rpc(grant(approver,o.origin));
      reject(grant(approver,o.origin),'Propuesta no disponible');
      reject(admit({...fg2,url:url+'/otra'}),'Sin permiso');
      jobs.push(fg2);
    }
    reject(admit({...jobs[1],source:jobs[0].source}),'Sin permiso');
    // Parada con lote ya admitido y todavía sin recibo. El cambio de rol solo
    // selecciona el custodio ordinario en el clúster local. No se abre otra lectura.
    const pending=admit(jobs[1]).slice(0,-8);
    const cancel=act(stop(spa)).slice(6,-8);
    assert.equal(rpc(pending+' SET LOCAL ROLE NONE; SET LOCAL SESSION AUTHORIZATION postgres; '+cancel+
      ` SELECT phase,(SELECT count(*) FROM catalogo_privado.institutions WHERE is_active),
               (SELECT count(*) FROM catalogo_privado.flow_receipt WHERE batch='${jobs[1].job}')
        FROM catalogo_privado.flow_batch WHERE batch='${jobs[1].job}'; ROLLBACK;`),'t\nfailed|2|0');
    proof(3);
    assert.equal(untouched(),inactive);
    if(auto&&!category)console.log('010 parada con FG2 admitido. Lote cerrado sin recibo inventado y otros dos tipos activos. ROLLBACK.');
    // En un subensayo se pierde la respuesta. Ni con otro id se repite la captura.
    reject(admit(jobs[0]).slice(0,-8)+" SET LOCAL ROLE sm_cert_flow; SELECT catalogo_privado.run_station("+
      arg({...jobs[0],status:503})+"); SET LOCAL ROLE sm_cert_approve; SELECT catalogo_privado.admit_station("+
      arg({...jobs[0],job:uuid()})+"); ROLLBACK;",'pilot_fg2_once');
    // La firma, AAL2, el nonce y la decisión pasan por el mismo Panel de 007.
    const {signedPanel}=await import('./journey.mjs');
    const {signed}=signedPanel(rpc,sha,()=>({actor:member,verified:Math.floor(Date.now()/1000),expected:'admin'}));
    const panel=(op,args,level)=>{
      const [body,signature]=signed(op,args,level);
      return service('panel',"SELECT catalogo_privado.panel_command('"+body.replaceAll("'","''")+"','"+signature+"');");
    };
    const call=(...args)=>JSON.parse(rpc(panel(...args)));
    const engine={provider:'cloudflare',model:'llama-3.1-8b-instruct'};
    if(auto)call('settings',{action:'engine',change:'put',slot:0,provider:engine.provider,generation:'0',station:'FG2',sealed:engine,reason:'Motor de laboratorio'});
    const ingest=async job=>{
      const n=jobs.indexOf(job);
      const data=vectors[n];
      const fields=JSON.parse(data.outputs[2]);
      const stages=['normalized','enriched','classified'];
      const result=outputs=>({...job,...data,outputs,fields:JSON.parse(outputs[2]),status:200,rawRef:uuid(),
        stages:outputs.map((text,i)=>({stage:stages[i],ref:uuid(),digest:sha(text)}))});
      const payload=result(data.outputs);
      if(auto)assert.deepEqual(JSON.parse(rpc(service('flow',"SELECT catalogo_privado.engine_for('"+job.job+"');"))),engine);
      if(category)return JSON.parse(rpc(record(payload)));
      reject(record({...payload,recipe:data.recipe+' '}),'Falta vínculo');
      reject(record({...payload,fields:{...fields,mode:'Presencial'}}),n===2?'Captura DMC':'Valor sin evidencia');
      reject(record({...payload,outputs:data.outputs.slice(1)}),'Falta vínculo');
      reject(record({...payload,inference:{used:true,provider:'openai',model:'gpt-4.1-mini',duration:false,mode:false}}),'Procedencia');
      reject(record({...payload,stages:[]}), 'Clasificación incompleta');
      if(n===2){
        reject(record({...payload,dmc:undefined}),'Captura DMC');
        reject(record({...payload,inference:{used:false,reason:'review'}}),'Procedencia');
      }
      if(auto && n===0){
        const verify=(fields,expected)=>{
          const once=record({...payload,fields:{...payload.fields,...fields}}).slice(0,-8);
          const [ack,state]=rpc(once+" SET LOCAL ROLE NONE; SELECT (SELECT count(*) FROM catalogo_privado.courses),"+
            "(SELECT count(*) FROM catalogo_privado.decision),(SELECT issue FROM catalogo_privado.flow_receipt WHERE station='FG2'); ROLLBACK;").split('\n');
          assert.equal(JSON.parse(ack).blocked,expected);
          assert.equal(state,'0|0|'+expected);
        };
        const notice={...job,raw:data.raw,status:200,issue:'date'};
        const inspection=panel('admin_get_course_queue_facets',{});
        const [_,facets,empty]=rpc(record(notice).slice(0,-8)+' '+inspection.slice(6,-8)+
          ' SET LOCAL ROLE NONE; SELECT (SELECT count(*) FROM catalogo_privado.courses),(SELECT count(*) FROM catalogo_privado.decision);ROLLBACK;').split('\n');
        assert.equal(empty,'0|0');
        assert.equal(JSON.parse(facets).issues.length,1);
        assert.equal(JSON.parse(facets).issues[0].source,job.url);
        assert.equal(JSON.parse(facets).issues[0].reason,'date');
        reject(record({...notice,url:job.url+'/otra'}),'no rows');
        verify({name:' '},'identity');verify({slug:'pendiente'},'identity');
        verify({category_name:'Consultar'},'classification');
        verify({start:'2001-01-01'},'date');verify({start:null},'date');
        for(const key of ['mode','duration']){
          const once=record(result(data.outputs.map(text=>JSON.stringify({...JSON.parse(text),[key]:'Pendiente'})))).slice(0,-8);
          assert.equal(rpc(once+" SET LOCAL ROLE NONE; SELECT quality,missing,(SELECT count(*) FROM catalogo_privado.decision) FROM catalogo_privado.course_state; ROLLBACK;").split('\n')[1],
            'pending|{'+key+'}|0');
        }
        // Solo para ensayar el contrato PG de procedencia, una variante de la muestra.
        const literal=(summary,answer,signal='absent',inference={...engine,used:true,duration:!!answer,mode:false,attempts:[{...engine,result:'confirmed'}]})=>{
          const outputs=data.outputs.map((text,i)=>{
            const f=JSON.parse(text);
            f.duration=i?answer:null;
            f.description_long=summary+' · Viernes de 18:00 a 20:00';
            if(!i)f.signals={summary,mode:'valid',duration:signal};
            return JSON.stringify(f);
          });
          return record({...result(outputs),inference});
        };
        const receipt=(input,expected,attempt)=>{
          const test=input.slice(0,-8)+" SET LOCAL ROLE NONE; SELECT field_sources#>>'{fields,duration}',"+
            "field_sources#>>'{inference,model}',(SELECT count(*) FROM catalogo_privado.decision),field_sources#>'{inference,attempts}' "+
            "FROM catalogo_privado.stage_result WHERE stage='classified'; ROLLBACK;";
          const [source,model,count,history]=rpc(test).split('\n')[1].split('|');
          assert.equal([source,model,count].join('|'),expected);
          if(attempt)assert.deepEqual(JSON.parse(history),[{...engine,result:attempt}]);
          else assert.equal(history,'');
        };
        receipt(literal('4 horas','4 horas'),'literal|'+engine.model+'|1','confirmed');
        receipt(literal('4 horas',null),'abstained|'+engine.model+'|0','confirmed');
        for(const [outcome,reason,reply] of [
          ['rejected','rejected',()=>new Response(null,{status:429})],
          ['unusable','unusable',()=>({response:{duration:'14 horas',mode:null}})],
          ['uncertain','unconfirmed',()=>{throw Error('corte');}]
        ]){
          let calls=0;
          const vault=custody(null,providers({CERT_WORKERS_AI_ENABLED:'1',AI:{run(){calls++;return reply();}}}));
          const outputs=data.outputs.map((text,i)=>{
            const f=JSON.parse(text);
            f.duration=null;
            f.description_long='4 horas · Viernes de 18:00 a 20:00';
            if(!i)f.signals={summary:'4 horas',mode:'valid',duration:'absent'};
            return f;
          });
          const row=await runStation({context:()=>({origin:ssr.origin,pair:job.pair}),ready:()=>true,record:q=>q,
            engine:()=>JSON.parse(rpc(service('flow',"SELECT catalogo_privado.engine_for('"+job.job+"');")))},
            job,{approveRun:()=>true,enrich:vault.enrich,
              read:url=>Object.defineProperty(new Response('ensayo'),'url',{value:url}),
              harvester:{recipe:data.recipe,normalized:()=>outputs[0],enriched:()=>outputs[1],classified:()=>outputs[2]}});
          assert.equal(calls,1);
          assert.equal(row.inference.reason,reason);
          receipt(record(row),reason+'|'+engine.model+'|0',outcome);
          const [attempt]=row.inference.attempts;
          for(const attempts of [undefined,[],[attempt,attempt],[{...attempt,provider:'otro'}],
            [{...attempt,result:outcome==='uncertain'?'rejected':'uncertain'}]])
            reject(record({...row,inference:{...row.inference,attempts}}),'Procedencia');
        }
        console.log('011 PG17 proveedor único, un intento por rechazo, salida inutilizable o acuse incierto, cero decisiones');
        receipt(literal('4 horas',null,'conflict',{used:false,reason:'conflict'}),'conflict||0');
        receipt(literal('4 horas o 6 horas',null,'absent',{used:false,reason:'no_literal'}),'missing||0');
        reject(literal('4 horas','4 horas','conflict'),'Motivo de omisión');
        reject(literal('4 horas o 6 horas','4 horas'),'Motivo de omisión');
        reject(literal('14 horas','4 horas'),'Literal no acreditado');
        reject(literal('4 horas',null,'absent',{used:false,reason:'no_literal'}),'Falta resultado');
        console.log('011 PG17 literal, conflicto, abstención, fallo sin acuse, fecha ambigua y URL privada');
        const sample={...payload.fields,institution_name:'Institución',url:job.url};
        for(const k of ['name','institution_name','url','slug','category_name','mode','duration']){
          const query='SELECT catalogo_privado.quality_gaps('+arg({...sample,[k]:null})+');';
          assert.equal(rpc(query),'{'+k+'}');
        }
        for(const label of ['SIN  INFORMACIÓN.','¿N/A?','—Sin\u00a0categoría—','No disponible','Sin especificar','s/d','undefined','Por  confirmar']){
          const values={...sample,name:label,institution_name:label,slug:'a-consultar',category_name:label};
          assert.equal(rpc('SELECT catalogo_privado.quality_gaps('+arg(values)+');'),
            '{name,institution_name,slug,category_name}');
        }
        console.log('011 siete carencias, identidad, clasificación, fecha ausente o vencida, pendientes y cero decisiones');
      }
      assert.equal(JSON.parse(rpc(record(payload))).course,fields.course);
      reject(admit({...job,job:uuid()}),'Sin permiso');
      reject(record(payload),'Lote cerrado');
    };
    const project='qulwlgpjoqkkwzinqsjh';
    const connection={project,version:'20261229032727',query(statement,[id,pin]){
      assert.match(statement,/edition_cut/);
      assert.ok([spa,shop,ssr].some(o=>o.institution===id && o.pair===pin));
      const value=JSON.parse(rpc(service('site',"SELECT catalogo_privado.edition_cut('"+id+"',decode('"+pin+"','hex'));")));
      for(const row of value.rows){
        const [course,,tag]=row.projection;
        assert.equal(Object.keys(course).length,28);
        if(category){
          assert.equal(tag.name,category.label);
          assert.equal(course.price_pen,null);
          assert.equal(course.price_status,'consultar');
        }
      }
      return {rows:[{value}]};
    }};
    const origins=[ssr,spa,shop].map(({institution,pair,origin,site_type:type})=>({
      institution,pair,origin,type,since:Date.now()-1000,until:Date.now()+120000}));
    const page=async (list=origins)=>{
      const raw=JSON.stringify({mode:'approved-editions-v2',project,origins:list});
      const catalog=editions(connection,null,raw,sha(raw));
      return (await catalog.page(0,sha(raw))).rows.map(t=>JSON.parse(t).course.name);
    };
    if(category){
      const {label,valid}=category;
      const job=jobs[0];
      assert.equal(rpc(admit(job)),'t');
      const ack=await ingest(job);
      assert.equal(ack.blocked,valid?undefined:'classification');
      const {issues}=call('admin_get_course_queue_facets',{});
      assert.deepEqual(issues.map(i=>[i.reason,i.source]),valid?[]:[['classification',job.url]]);
      const state=exec("SELECT (SELECT count(*) FROM catalogo_privado.courses),"+
        "(SELECT count(*) FROM catalogo_privado.decision),"+
        "(SELECT count(*) FROM catalogo_privado.editorial_log WHERE action='approve' AND actor_role='FG2'),"+
        "(SELECT count(*) FROM catalogo_privado.course_state WHERE quality='complete')");
      assert.equal(state,valid?'1|1|1|1':'0|0|0|0');
      const visible=await page();
      assert.deepEqual(visible,valid?[names[0]]:[]);
      console.log('011 categoría',JSON.stringify({label,issue:ack.blocked??null,state,visible:visible.length}));
      return;
    }
    await race(admit(jobs[0]),admit({...jobs[0],job:uuid()}),'supabase_admin','Lote en curso');
    await ingest(jobs[0]);
    if(!auto){
      assert.equal(exec(`SELECT quality,cardinality(missing),(SELECT count(*) FROM catalogo_privado.decision),
        (SELECT count(*) FROM catalogo_privado.editorial_log WHERE action='approve')
        FROM catalogo_privado.course_state`),'complete|0|0|0');
      console.log('011 los mismos siete pilares sin permiso temporal no generan aprobación');
      return;
    }
    for(const job of jobs.slice(1)){
      assert.equal(rpc(admit(job)),'t');
      await ingest(job);
    }
    assert.equal(exec(`SELECT count(*),count(DISTINCT site_type),count(DISTINCT c.id),count(DISTINCT listing_hash)
      FROM catalogo_privado.courses c JOIN catalogo_privado.institution_profiles p USING(institution_id)
      JOIN catalogo_privado.source_proposal s USING(institution_id) WHERE s.detail_url=c.url`),'3|3|3|3');
    assert.equal(exec("SELECT count(*) FROM catalogo_privado.editorial_log WHERE action='approve' AND actor_role='FG2'"),'2');
    assert.equal(exec("SELECT count(*) FROM catalogo_privado.course_state WHERE quality='pending' AND missing='{mode}' AND active"),'1');
    assert.deepEqual(await page(),[names[0],names[1]]);
    await assert.rejects(page([origins[0],origins[0]]));
    await assert.rejects(page([{...origins[0],type:'ecommerce'}]));
    assert.deepEqual(await page([{...origins[0],until:Date.now()-1},origins[1]]),[names[1]]);
    console.log('011 FG2 concurrente, tres propuestas, dos automáticas auditadas, una pendiente por modalidad, Site autorizado');
    const course=JSON.parse(vectors[2].outputs[2]).course;
    const detail=()=>call('admin_get_course_editorial',{p_course_id:course});
    const inspect=()=>call('decision',{inspect:'publish',course});
    const filters={p_editorial_status:'pending_review',p_quality_status:'pending'};
    assert.equal(call('admin_count_course_queue_filtered',filters).total,1);
    assert.equal(call('admin_get_course_queue_filtered',filters)[0].course_id,course);
    assert.equal(detail().source,dmc.url);
    assert.deepEqual(detail().missing,['mode']);
    assert.equal(inspect().available,false);
    const edit={p_course_id:course,p_version:1,p_reason:'Comprobación editorial sintética',p_manual_overrides:{mode:'Virtual'}};
    assert.throws(()=>rpc(panel('admin_update_course',edit,'aal1')));
    assert.throws(()=>rpc(panel('quality',{course,value:'complete',version:1,reason:'Sin evidencia'})));
    assert.equal(call('admin_update_course',edit).success,true);
    assert.deepEqual(detail().missing,[]);
    assert.equal((await page()).length,2);
    const {display,values,...confirm}=inspect();
    assert.equal(confirm.revision,2);
    assert.equal(values.mode,'Virtual');
    const published=call('decision',{confirm,reason:edit.p_reason});
    assert.equal(published.committed,true);
    assert.equal((await page()).length,3);
    assert.equal(detail().last_decision.role,'admin');
    assert.equal(call('admin_update_course',edit).success,false);
    reject(admit({...jobs[2],job:uuid()}),'Sin permiso');
    const claim=()=>JSON.parse(rpc(service('site',"SELECT catalogo_privado.live_edition('"+published.decisionId+"');")));
    const {binding:current}=claim();
    const {extractor,...last}=jobs[2];
    const monitor={...last,station:'FG3',job:uuid(),approval:published.decisionId,massFailure:false};
    assert.equal(rpc(admit(monitor)),'t');
    const baseline={course,edition:current.edition,revision:2,round:current.initial.round,capture:current.initial.capture,
      raw:current.initial.rawHash,zone:current.zone,start:current.start};
    const check={...monitor,status:200,raw:vectors[2].raw,dmc:vectors[2].dmc,matched:false,
      digest:current.decision.digest,date:current.start,baseline};
    const {round,down}=JSON.parse(rpc(record(check)));
    assert.equal(down,false);
    assert.equal(exec("SELECT matched FROM catalogo_privado.observation WHERE round_id='"+round+"'"),'t');
    assert.equal(call('admin_update_course',{...edit,p_version:detail().version,
      p_manual_overrides:{mode:'Virtual',name:'Borrador posterior'}}).success,true);
    assert.equal(detail().revision,3);
    assert.equal(claim().binding.revision,2);
    assert.deepEqual(await page(),names);
    console.log('011 motor activo, DMC corregido por Panel, FG3 200 y borrador sin sustituir la revisión publicada');
    const {display:label,values:prior,...withdraw}=call('decision',{inspect:'withdraw',course});
    assert.equal(call('decision',{confirm:withdraw,reason:'Retiro explícito de ensayo'}).committed,true);
    assert.deepEqual(await page(),[names[0],names[1]]);
    console.log('011 Panel firmado, AAL1 rechazado, filtros, revisión, corrección con AAL2, decisión, retiro y dos fichas intactas');
    const remaining=[ssr,spa,shop];
    for(const o of [spa,shop,ssr]){
      const off=stop(o);
      exec(act(off));events.push(off);
      remaining.splice(remaining.indexOf(o),1);
      proof(remaining.length);
      assert.deepEqual(await page(),remaining.includes(ssr)?[names[0]]:[]);
      reject(context(o),'no rows');
      for(const live of remaining)assert.equal(JSON.parse(rpc(context(live))).pair,live.pair);
      denied(act(off),'Par, origen');
      denied(act({...o,id:uuid()}),'Par, origen');
    }
    denied(act(other),'Par, origen');
    assert.equal(exec('SELECT count(*) FROM catalogo_privado.decision'),'4');
    assert.equal(untouched(),inactive);
    console.log('011 otros 25 pares inactivos sin reescritura');
    console.log('010 cierres independientes 3→2→1→0, seis órdenes conciliadas. Sin reapertura ni reutilización.');
  }finally{
    execFileSync(bin+'dropdb',[...flags,'--force',db]);
  }
}
