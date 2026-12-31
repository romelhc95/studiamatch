import {readQueue} from '../compiled/queue.js';
import {editions} from '../../scripts/certificacion/editions.mjs';
import {controlPage} from '../../admin/cloudflare/management.mjs';
import {providers} from '../../scripts/certificacion/providers.mjs';
import {custody} from '../../scripts/certificacion/custody.mjs';
import {invitations,reserveOwner} from '../../scripts/certificacion/invitations.mjs';
import {randomUUID,randomBytes,createHmac} from 'node:crypto';
import {once as onClose} from 'node:events';
import {createInterface} from 'node:readline';
import {spawn,execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
import {courseReader,monitorFor,discover} from '../../scripts/certificacion/course.mjs';
import {runStation} from '../../scripts/certificacion/station.mjs';
import {flowPort,approvalPort,panelPort,sitePort} from '../../scripts/certificacion/ports.mjs';
import {readFileSync,existsSync} from 'node:fs';
import {panelResult} from '../../admin/cloudflare/panel.mjs';
import {publication,fingerprint} from '../../scripts/certificacion/publication.mjs';

const project='qulwlgpjoqkkwzinqsjh';
const version='20261229032727';
const now=()=>Math.floor(Date.now()/1000);
const key=randomBytes(32).toString('hex');
const sign=text=>createHmac('sha256',key).update(text).digest('hex');
const literal=value=>value==null?'NULL':"'"+String(value).replaceAll("'","''")+"'";
function fixture(statement){
  try {
    return execFileSync('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-d','replay_lab','-U','supabase_admin','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose'],
      {input:statement,encoding:'utf8',timeout:12000,stdio:['pipe','pipe','pipe']}).trim();
  } catch {
    throw Error('Consulta del banco no confirmada');
  }
}
// El superusuario de arranque solo selecciona el grupo sin login. Nunca se conceden permisos al cliente de API.
function as(role){
  return {project,version,query(statement,params){
    const input=statement.replace(/\$(\d+)/g,(_,n)=>literal(params[Number(n)-1]));
    const json=fixture('BEGIN; SET LOCAL ROLE sm_cert_'+role+'; SELECT to_json(value) FROM ('+input+') q; COMMIT;');
    return {rows:[{value:json?JSON.parse(json):null}]};
  }};
}
// Dos administradores han autorizado una degradación cruzada antes del bloqueo.
// El segundo debe revalidar su propia autoridad cuando el primero confirme.
async function race(first,second){
  function connection(){
    const p=spawn('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-d','replay_lab','-U','supabase_admin',
      '-v','ON_ERROR_STOP=1','-v','VERBOSITY=sqlstate'],{timeout:15000,stdio:['pipe','pipe','pipe']});
    const lines=createInterface({input:p.stdout})[Symbol.asyncIterator]();
    const closed=onClose(p,'close');
    let stale=false;
    p.stderr.on('data',buf=>{if(buf.includes('P0002'))stale=true;});
    p.stdin.write('BEGIN;SET LOCAL ROLE sm_cert_panel;SELECT pg_backend_pid();\n');
    return {p,closed,line:async()=>(await lines.next()).value,stale:()=>stale};
  }
  const execute=([body,signature])=>'SELECT catalogo_privado.panel_command('+literal(body)+','+literal(signature)+") ->> 'committed';\n";
  const x=connection(),y=connection();
  try{
    const a=Number(await x.line()),b=Number(await y.line());
    assert(a>0 && b>0 && a!==b);
    x.p.stdin.write(execute(first));
    assert.equal(await x.line(),'true');
    y.p.stdin.end(execute(second)+'COMMIT;\n');
    const start=performance.now();
    while(fixture('SELECT '+a+'=ANY(pg_blocking_pids('+b+'))')!=='t'){
      assert(performance.now()-start<3500,'Sin contención verificable');
      await new Promise(resolve=>setTimeout(resolve,30));
    }
    x.p.stdin.end('COMMIT;\n');
    assert.equal((await x.closed)[0],0);
    assert.equal((await y.closed)[0],3);
    assert(y.stale());
  }finally{for(const c of [x,y])if(c.p.exitCode===null)c.p.kill();}
}
export function signedPanel(fixture,sha,session){
  fixture(`INSERT INTO admin_privado.signing_keys VALUES ('lab','${project}','${key}',now()-interval '1 minute',now()+interval '1 hour')`);
  function authorize(aal='aal2'){
    const {actor,expected,verified}=session();
    const issued=now(),nonce=randomUUID();
    const fields=[project,'POST','admin_signed_rpc'];
    const suffix=[actor,issued,nonce,'lab'];
    const message=['studiamatch-admin-rpc-payload-v1',...fields,'admin_current_user_role',...suffix,'{}'].join('\n');
    const headers={'x-studiamatch-admin-rpc-actor':actor,'x-studiamatch-admin-rpc-key-id':'lab',
      'x-studiamatch-admin-rpc-issued-at':String(issued),'x-studiamatch-admin-rpc-nonce':nonce,
      'x-studiamatch-admin-rpc-signature':sign(['studiamatch-admin-rpc-v1',...fields,...suffix].join('\n')),
      'x-studiamatch-admin-rpc-payload-signature':sign(message)};
    const claims={amr:[{method:'totp',timestamp:verified}],sub:actor,role:'authenticated',iss:'https://'+project+'.supabase.co/auth/v1',aal,exp:issued+120};
    assert.equal(fixture(`BEGIN;SET LOCAL SESSION AUTHORIZATION authenticator;SET LOCAL ROLE authenticated;
      SET LOCAL request.method='POST'; SET LOCAL request.jwt.claims='${JSON.stringify(claims)}';
      SET LOCAL request.headers='${JSON.stringify(headers)}';
      SELECT coalesce(public.admin_signed_rpc('admin_current_user_role','{}','{}'),'null');COMMIT;`),aal==='aal2'?expected:'null');
    return sha(message);
  }
  const signed=(operation,args,level,sessionProof)=>{
    const body=JSON.stringify({project,sessionProof,actor:session().actor,keyId:'lab',id:randomUUID(),roleProof:authorize(level),operation,args});
    return [body,sign('studiamatch-panel-v1\n'+body)];
  };
  return {authorize,signed};
}
export async function journey({id,secondPair,actor,digest,operator,approver,sql,sha,cuts}){
  const flow=flowPort(as('flow')),auth=approvalPort(as('approve')),panel=panelPort(as('panel'));
  const origin='https://ejemplo.invalid';
  const context=await flow.context(id);
  const job=station=>({job:randomUUID(),station,actor:operator,institution:id,pair:digest,url:context.seeds[0]});
  const original=actor;
  let expected='admin', verified=now()-2;
  const {authorize,signed}=signedPanel(fixture,sha,()=>({actor,expected,verified}));
  const call=(...args)=>panel.command(...signed(...args));
  const today=()=>Number(sql("SELECT extract(isodow FROM now() AT TIME ZONE 'America/Lima')"));
  const settingsFor=async (station,paused,minute,days)=>{
    const row=(await overview()).flows.find(f=>f.station===station);
    return {action:'schedule',station,paused,minute,days,scheduleRevision:row.scheduleRevision,reason:'Horario de ensayo'};
  };
  const schedule=async (paused,minute=null,station='FG1',days=minute===null?[]:[today()])=>
    call('settings',await settingsFor(station,paused,minute,days));
  const lima=()=>Number(sql("SELECT (extract(hour FROM t)*60+extract(minute FROM t))::int FROM (SELECT now() AT TIME ZONE 'America/Lima' t) x"));
  const secret='sk-'+randomBytes(32).toString('hex'),groqKey='gsk_'+randomBytes(32).toString('hex');
  const mini='gpt-4.1-mini',nano='gpt-4.1-nano',oss='gpt-oss-20b';
  const large='llama-3.3-70b-instruct-fp8-fast',small='llama-3.1-8b-instruct';
  const used=[],answer={duration:'4 horas',mode:null};
  let rejectOpenAI=false,badMistral=false;
  const ms='mistral-small-latest',gem='gemini-2.5-flash';
  const mkey=randomBytes(16).toString('hex'),gkey='AIza'+randomBytes(16).toString('hex');
  const engines=providers({CERT_GOOGLE_ENABLED:'1',CERT_MISTRAL_ENABLED:'1',CERT_OPENAI_ENABLED:'1',CERT_GROQ_ENABLED:'1',CERT_WORKERS_AI_ENABLED:'1',AI:{
    async models(){return [large,small].map(name=>({name:'@cf/meta/'+name}));},
    async run(model,input){
      assert.equal(model,'@cf/meta/'+small);
      assert(!JSON.stringify(input).includes(secret));used.push('cloudflare');
      return {response:answer};
    }}},async(url,{method,body,headers})=>{
    for(const [name,base,model,token] of [['google','https://generativelanguage.googleapis.com/v1beta/openai',gem,gkey],
        ['mistral','https://api.mistral.ai/v1',ms,mkey]]){
      if(!url.startsWith(base+'/'))continue;
      assert(headers.Authorization==='Bearer '+token);
      if(method==='GET')return Response.json({data:[{id:model,capabilities:{completion_chat:true}}]});
      assert(url===base+'/chat/completions' && JSON.parse(body).model===model && !body.includes(token));
      used.push(name);
      const content=JSON.stringify(badMistral && name==='mistral'?{duration:'3 días',mode:null}:answer);
      return Response.json({model,choices:[{finish_reason:'stop',message:{role:'assistant',content}}]});
    }
    const groq=url.startsWith('https://api.groq.com/');
    if(method==='GET')return Response.json({data:(groq?['openai/'+oss]:[mini,nano]).map(id=>({id}))});
    assert(headers.Authorization==='Bearer '+(groq?groqKey:secret) && !body.includes(secret) && !body.includes(groqKey));
    assert.equal(JSON.parse(body).model,groq?'openai/'+oss:nano);
    used.push(groq?'groq':'openai');
    if(groq || rejectOpenAI)return new Response(null,{status:429});
    return Response.json({model:nano,status:'completed',output:[{type:'message',role:'assistant',status:'completed',
      content:[{type:'output_text',text:JSON.stringify(answer)}]}]});
  });
  const vault=custody(randomBytes(32),engines);
  const overview=()=>call('manage',{action:'overview'});
  const fg2=controls=>controls.flows.find(f=>f.station==='FG2');
  let generation=fg2(await overview()).generation;
  const settings=sealed=>({action:'engine',station:'FG2',generation,reason:'Cambio acotado de prueba',
    ...sealed?{change:'put',slot:0,provider:sealed.provider,sealed}:{change:'rules'}});
  const choose=async (name,model,key,index)=>{
    let previous={controls:await overview()};
    const op=name.includes(':')||name==='rules'?name:'put:'+name;
    if(model){
      const {chain}=fg2(previous.controls),pos=chain.findIndex(x=>x.provider===name);
      const slot=index??(pos===-1?chain.length:pos);
      const entries=['openai','groq','cloudflare-workers-ai','google','mistral'].map(id=>({id,name:id}));
      const directory=async()=>({source:'index',enabled:['openai','groq','cloudflare','google','mistral'],entries});
      const start=new URLSearchParams({move:'control:directory',slot});
      previous=(await controlPage({form:start,previous},call,{directory})).state;
      const search=new URLSearchParams({move:'control:search',query:name});
      previous=(await controlPage({form:search,previous},call,{})).state;
      const pick=new URLSearchParams({move:'control:select:'+slot,provider:name});
      previous=(await controlPage({form:pick,previous},call,vault)).state;
      const form=new URLSearchParams({move:'control:catalog:'+name,...key?{key}:{}});
      previous=(await controlPage({form,previous},call,vault)).state;
    }
    const form=new URLSearchParams({move:'control:'+op,reason:'Selección en laboratorio'});
    if(model)form.set('model',model);
    const {view}=await controlPage({form,previous},(op,args)=>call(op,args),vault);
    assert.equal(view.status,'ok');
    const item=fg2(view.controls);
    generation=item.generation;
    if(model)assert.equal(item.chain.find(p=>p.provider===name).model,model);
    if(name==='rules')assert.deepEqual(item.chain,[]);
    const setting='engine/'+op.replace(':','/')+' → '+(item.chain.map(p=>p.provider+'/'+p.model).join(' > ')||'rules');
    const event=JSON.parse(sql("SELECT detail::text FROM admin_privado.access_audit WHERE event='portal' AND detail->>'action'='setting' ORDER BY recorded_at DESC LIMIT 1"));
    assert(event.setting===setting && event.reason==='Selección en laboratorio' && event.station==='FG2');
    for(const marker of ['cipher',secret,gkey,mkey,groqKey])assert(!JSON.stringify({view,event}).includes(marker));
    return item.chain.map(p=>p.provider);
  };
  await assert.rejects(call('settings',settings(null),'aal1'));
  await assert.rejects(call('settings',settings({provider:'otro',model:'otro'})));
  const envelope=vault.seal('openai',mini,secret);
  for(const invalid of [{provider:'cloudflare',model:large,cipher:'abcd'},
      {provider:'cloudflare',model:nano},{provider:'cloudflare',model:'@cf/meta/'+small},
      {provider:'cloudflare'},{...envelope,model:small},{...envelope,model:undefined},
      {...envelope,provider:'groq'},{...envelope,key:'extra'}]){
    await assert.rejects(call('settings',settings(invalid)));
  }
  await assert.rejects(call('settings',{...settings(envelope),sealed:[envelope,envelope]}));
  await assert.rejects(call('settings',{...settings(envelope),provider:'groq'}));
  // Evidencia del único banco aislado. Antes de informar, enlazar el recibo persistido
  // con la estación, lote, intento y resultado de esta ejecución.
  function receipt(order,status,join,where){
    assert.equal(sql(`SELECT count(*) FROM catalogo_privado.flow_receipt r
      JOIN catalogo_privado.flow_batch b USING(batch,station,institution_id)
      JOIN catalogo_privado.flow_attempt a USING(batch,item,attempt)
      JOIN catalogo_privado.${join} ON x.batch=r.batch AND x.item=r.item
      WHERE b.phase='done' AND r.outcome='recorded' AND a.status=${status}
        AND r.station=${literal(order.station)} AND r.batch=${literal(order.job)}
        AND r.institution_id=${literal(id)} AND ${where}`),'1');
  }
  const begin=job('FG1');
  const start=new Date(Date.now()+864000000).toISOString().slice(0,10);
  const page={url:origin+'/curso/','@type':'Course',startDate:start,about:'ensayo',name:'Recibido',courseMode:'online',description:'Duración de 4 horas',
    offers:{priceCurrency:'PEN',price:20}};
  const index={'@type':'ItemList',itemListElement:[page,{...page,url:'https://ajeno.invalid/'}]};
  const html=data=>Buffer.from('<!doctype html><html><head><script type="application/ld+json">'+JSON.stringify(data)+'</script></head></html>');
  let reads=0;
  const tx=(status=200)=>({approveRun:auth.admit,discover,enrich:vault.enrich,read:async url=>{
    reads++;
    const response=new Response(html(url===begin.url?index:page),{status});
    Object.defineProperty(response,'url',{value:url});
    return response;
  }});
  await assert.rejects(runStation(flow,{...begin,url:origin+'.ajeno/'},tx()));
  assert.equal(reads,0);
  // 012. Una revisión de la misma estación, incluso con dos sesiones concurrentes.
  const otherFlows=async()=> (await overview()).flows.filter(f=>f.station!=='FG1');
  const otherBefore=await otherFlows();
  const weekly=await settingsFor('FG1',false,0,[1,3,7]);
  const scheduleAudit=()=>Number(sql("SELECT count(*) FROM admin_privado.access_audit WHERE detail->>'setting' LIKE 'schedule/%'"));
  const beforeAudit=scheduleAudit();
  for(const bad of [{days:[]},{days:[1,1]},{days:[8]},{days:[0]},{days:['2']},{days:[1.5]},
    {days:[null]},{days:'1'},{days:undefined},{minute:1440},{minute:-1},{minute:null},{reason:'   '},
    {station:'FG3'},{scheduleRevision:undefined},{scheduleRevision:undefined,days:undefined}])
    await assert.rejects(call('settings',{...weekly,...bad}));
  await assert.rejects(call('settings',weekly,'aal1'));
  assert.equal(scheduleAudit(),beforeAudit);
  await race(signed('settings',weekly),signed('settings',{...weekly,days:[2]}));
  await assert.rejects(call('settings',weekly));
  assert.equal(scheduleAudit(),beforeAudit+1);
  const active=(await overview()).flows.find(f=>f.station==='FG1');
  assert.deepEqual(active.days,[1,3,7]);
  assert.equal(active.minute,0);
  assert.notEqual(weekly.scheduleRevision,active.scheduleRevision);
  assert.match(active.next,/T00:00:00$/);
  assert.deepEqual(await otherFlows(),otherBefore);
  const saved=JSON.parse(sql("SELECT detail FROM admin_privado.access_audit WHERE detail->>'setting' LIKE 'schedule/%' ORDER BY recorded_at DESC LIMIT 1"));
  assert.equal(saved.setting,'schedule/'+weekly.scheduleRevision+'/[1, 3, 7]/0/false');
  assert.equal(saved.reason,weekly.reason);
  assert(saved.operator && saved.station==='FG1');
  console.log('012 revisión por estación, contención confirmada, motivo y un solo evento');
  await schedule(false,lima(),'FG1',[today()%7+1]);
  await assert.rejects(runStation(flow,{...begin,scheduled:true},tx()));
  assert.equal(reads,0);
  await schedule(true,600,'FG1',[1,2]);
  const paused=(await overview()).flows.find(f=>f.station==='FG1');
  assert.deepEqual(paused.days,[1,2]);
  assert.equal(paused.next,null);
  await assert.rejects(runStation(flow,begin,tx()));
  await schedule(false,(lima()+10)%1440);
  await assert.rejects(runStation(flow,{...begin,scheduled:true},tx()));
  assert.equal(reads,0);
  await schedule(false,lima());
  const {proposal,candidates}=await runStation(flow,{...begin,scheduled:true},tx());
  await schedule(true);await schedule(false,lima());
  await assert.rejects(runStation(flow,{...job('FG1'),scheduled:true},tx()));
  console.log('007 pausa y horario Lima, una ventana sin repetición tras reanudar');
  const approval={proposal,institution:id,approval:randomUUID(),actor:approver,origin,pair:digest,
    until:new Date(Date.now()+864000000).toISOString()};
  await assert.rejects(auth.approve({...approval,actor:operator}));
  assert.equal(await auth.approve(approval),approval.approval);
  await assert.rejects(auth.approve(approval));
  const course=randomUUID(),category=randomUUID();
  assert.deepEqual(candidates,[page.url]);
  receipt(begin,200,'source_proposal x',`x.source_id=${literal(proposal)} AND x.approval_id=${literal(approval.approval)}`);
  console.log('LAB-PG17 FG1 recibo verificado');
  const capture={...job('FG2'),source:proposal,url:candidates[0]};
  const harvester=courseReader({course,category,category_name:'Ensayo',edition:'1',slug:'curso',institution:id,
    topic:page.about,url:capture.url,zone:'America/Lima',authority:'Ensayo'});
  // Cada variante usa una transacción desechable independiente. Solo las opciones
  // firmadas del Panel persisten entre variantes, no la admisión ni la captura.
  async function exercise(order,expected,results){
    const p=spawn('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-d','replay_lab','-U','supabase_admin',
      '-v','ON_ERROR_STOP=1','-v','VERBOSITY=sqlstate'],{timeout:15000,stdio:['pipe','pipe','pipe']});
    const lines=createInterface({input:p.stdout})[Symbol.asyncIterator](),closed=onClose(p,'close');
    const query=async statement=>{
      p.stdin.write(statement+';\n');
      const line=await lines.next();
      assert.equal(line.done,false);
      return line.value;
    };
    const connection=role=>({project,version,async query(statement,params){
      const input=statement.replace(/\$(\d+)/g,(_,n)=>literal(params[Number(n)-1]));
      const json=await query('SET LOCAL ROLE sm_cert_'+role+'; SELECT to_json(value) FROM ('+input+') q');
      return {rows:[{value:JSON.parse(json)}]};
    }});
    try{
      p.stdin.write('BEGIN;\n');
      const response=await runStation(flowPort(connection('flow')),{...capture,job:randomUUID()},
        {harvester,enrich:vault.enrich,approveRun:approvalPort(connection('approve')).admit,read:url=>{
          const r=new Response(html(page));Object.defineProperty(r,'url',{value:url});return r;
        }});
      assert.equal(response.course,course);
      assert.deepEqual(used.splice(0),order);
      const trace=JSON.parse(await query("SET LOCAL ROLE NONE; SELECT field_sources->'inference' FROM catalogo_privado.stage_result WHERE stage='classified'"));
      assert.equal(trace.provider,expected);
      assert.equal(trace.duration,true);
      if(results)assert.deepEqual(trace.attempts.map(x=>x.result),results);
    }finally{p.stdin.end('ROLLBACK;\n');assert.equal((await closed)[0],0);}
    assert.equal(fixture('SELECT count(*) FROM catalogo_privado.stage_result'),'0');
  }
  await schedule(false,null,'FG2');
  const manual=fg2(await overview());
  assert.deepEqual(manual.days,[]);
  assert.equal(manual.next,null);
  assert.deepEqual(await choose('mistral',ms,mkey),['mistral']);
  await exercise(['mistral'],'mistral',['confirmed']);
  await choose('groq',oss,groqKey);
  await choose('up:groq');
  await exercise(['groq','mistral'],'mistral',['rejected','confirmed']);
  assert.deepEqual(await choose('google',gem,gkey),['groq','mistral','google']);
  const current=fg2(await overview());
  assert.deepEqual(current.chain.map(x=>x.provider),['groq','mistral','google']);
  await assert.rejects(call('settings',{...settings(envelope),slot:3}));
  await assert.rejects(call('settings',{...settings(vault.seal('groq',oss,groqKey)),slot:1}));
  badMistral=true;
  await exercise(['groq','mistral','google'],'google',['rejected','unusable','confirmed']);
  assert.deepEqual(await choose('remove:mistral'),['groq','google']);
  assert.deepEqual(await choose('mistral',ms,mkey,0),['mistral','google']);
  await choose('rules');
  console.log('011 prioridad libre, uno, dos y tres sin OpenAI ni Workers AI, ROLLBACK de cada admisión');
  generation=fg2(await overview()).generation;
  const stale=settings(null);
  await choose('openai',mini,'sk-'+randomBytes(32).toString('hex'));
  await assert.rejects(call('settings',stale));
  await choose('rules');
  await choose('cloudflare',large);
  await choose('openai',mini,'sk-'+randomBytes(32).toString('hex'));
  assert.deepEqual(await choose('openai',nano,secret),['cloudflare','openai']);
  assert.deepEqual(await choose('remove:cloudflare'),['openai']);
  await choose('groq',oss,groqKey);
  assert.deepEqual(await choose('up:groq'),['groq','openai']);
  assert.deepEqual(await choose('down:groq'),['openai','groq']);
  assert.deepEqual(await choose('up:groq'),['groq','openai']);
  async function openSlot(order,handlers){
    const {station}=order, before=reads;
    await schedule(false,lima(),station,[today()%7+1]);
    await assert.rejects(runStation(flow,{...order,scheduled:true},handlers));
    await schedule(true,null,station);
    await assert.rejects(runStation(flow,order,handlers));
    await schedule(false,(lima()+10)%1440,station);
    await assert.rejects(runStation(flow,{...order,scheduled:true},handlers));
    assert.equal(reads,before);
    await schedule(false,lima(),station);
    return {...order,scheduled:true};
  }
  async function checkSlot(order,handlers){
    const before=reads;
    await schedule(true,null,order.station);
    await schedule(false,lima(),order.station);
    await assert.rejects(runStation(flow,{...order,job:randomUUID()},handlers));
    assert.equal(reads,before);
    console.log('007',order.station,'pausa, fuera de horario y ventana única tras reanudar');
  }
  const scheduledCapture=await openSlot(capture,{...tx(),harvester});
  const checkedFlow={...flow,async record(payload){
    const [first,last]=payload.inference.attempts;
    for(const attempts of [undefined,[],[last],[first,first],[last,first],
      [{...first,result:'uncertain'},last],[first,{...last,model:mini}],[first,{...last,result:'rejected'}]]){
      await assert.rejects(flow.record({...payload,inference:{...payload.inference,attempts}}));
    }
    assert.equal(sql('SELECT count(*) FROM catalogo_privado.stage_result'),'0');
    return flow.record(payload);
  }};
  const stored=await runStation(checkedFlow,scheduledCapture,{...tx(),harvester,async enrich(config,request){
    generation=fg2(await overview()).generation;
    await assert.rejects(call('settings',settings(null)));
    return vault.enrich(config,request);
  }});
  await checkSlot(scheduledCapture,{...tx(),harvester});
  assert.equal(stored.course,course);
  assert.deepEqual(used,['groq','openai']);
  assert.equal(sql("SELECT field_sources->'inference'->>'provider' FROM catalogo_privado.stage_result WHERE stage='classified'"),'openai');
  assert.equal(sql("SELECT duration FROM catalogo_privado.courses"),'4 horas');
  console.log('007 HTML JSON-LD, proveedor elegido, clave sustituida en custodia aislada, extracto acreditado');
  await assert.rejects(runStation(flow,capture,{...tx(),harvester}));
  assert.equal(reads,2);
  await assert.rejects(runStation(flow,{...capture,job:randomUUID(),source:randomUUID()},{...tx(),harvester}));
  assert.equal(reads,2);
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.stage_result WHERE done'),'3');
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.decision'),'0');
  receipt(capture,200,'intake x',`x.capture_id=${literal(stored.capture)} AND x.source_id=${literal(proposal)}
    AND (SELECT count(*) FROM catalogo_privado.stage_result WHERE capture_id=x.capture_id AND done)=3`);
  console.log('LAB-PG17 FG2 recibo verificado');
  console.log('007 FG1 origen exacto, segundo actor, FG2 tres etapas y 1 curso pendiente sin decisión');
  const second=randomUUID();
  const enrol=(action,data)=>as('enrol').query('SELECT catalogo_privado.enrol($1,$2::jsonb) AS value',
    [action,JSON.stringify(data)]).rows[0].value;
  const manage=(action,data={})=>call('manage',{action,reason:'Control de ensayo',...data});
  const accounts=async()=>await manage('overview');
  const recipient=sha('segunda@example.invalid');
  const authPolicy=JSON.stringify({issuer:'https://'+project+'.supabase.co/auth/v1',kind:'invite',since:now()-1,until:now()+600,ttl:360});
  const policyPin=sha(authPolicy);
  const invite={role:'user',workName:'Luz Sierra',authority:policyPin,recipient,expires:now()+300};
  const own=(await accounts()).members.find(x=>x.own);
  await assert.rejects(manage('suspend',{version:own.version}));
  assert.throws(()=>enrol('first',{...invite,owner:recipient}));
  await assert.rejects(manage('invite',{...invite,expires:now()-1}));
  await assert.rejects(manage('invite',{...invite,expires:now()+90000}));
  const temporary=await manage('invite',invite);
  await assert.rejects(manage('invite',invite));
  await manage('cancel',{ticket:temporary.event});
  assert.throws(()=>enrol('sent',{ticket:temporary.event,recipient,subject:second}));
  const ticket=(await manage('invite',invite)).event;
  fixture(`INSERT INTO auth.users(id,email,email_confirmed_at,is_anonymous) VALUES ('${second}','segunda@example.invalid',now(),false)`);
  const link={ticket,recipient,subject:second,authority:policyPin};
  const factor=randomUUID(),session=randomUUID(),address='segunda@example.invalid';
  let dispatched=0;
  const api=invitations(as('enrol'),{authPolicy,policyPin,
    inviteUserByEmail:async email=>{dispatched++;return {error:null,data:{user:{id:second,email,invited_at:new Date().toISOString()}}};},
    verifiedUser:async()=>({error:null,data:{user:{id:second,email:address,email_confirmed_at:true,invited_at:true,
      factors:[{status:'verified',factor_type:'totp',id:factor}]}}})
  });
  await assert.rejects(reserveOwner({ownerPin:sha('ajeno'),address,ttl:120,reserve:()=>assert.fail()}));
  const opts={address,ownerPin:recipient,workName:invite.workName,authPolicy,policyPin,ttl:300,reserve:x=>x};
  await assert.rejects(reserveOwner({...opts,policyPin:sha('otro')}));
  assert.ok((await reserveOwner(opts)).expires<=now()+300);
  assert.ok(api.deadline(7200).expires<=now()+360);
  const long=JSON.stringify({...JSON.parse(authPolicy),ttl:90001,until:now()+120000});
  assert.ok((await reserveOwner({...opts,authPolicy:long,policyPin:sha(long),ttl:92000})).expires<=now()+86400);
  assert.equal(await invitations(as('enrol'),{inviteUserByEmail:async()=>{dispatched++}}).send(ticket,address),false);
  assert.equal(dispatched,0);
  assert.equal(await api.send(ticket,address),true);
  assert.equal(await api.send(ticket,address),false);
  assert.equal(dispatched,1);
  const proof='header.'+Buffer.from(JSON.stringify({sub:second,aud:'authenticated',role:'authenticated',
    iss:'https://'+project+'.supabase.co/auth/v1',aal:'aal2',session_id:session,exp:now()+60,amr:[{method:'totp',timestamp:now()}]})).toString('base64url')+'.test';
  assert.equal(await api.complete(proof,second,randomUUID(),session),false);
  const ready={...link,confirmed:true,method:'totp',verified:now(),aal:'aal2'};
  for(const bad of [{role:'admin'},{subject:original},{aal:'aal1'},{method:'password'},{confirmed:false},{recipient:sha('ajeno')}]){
    assert.throws(()=>enrol('complete',{...ready,...bad}));
  }
  assert.equal(await api.complete(proof,second,factor,session),true);
  assert.throws(()=>enrol('complete',ready));
  const other=async()=>(await accounts()).members.find(x=>!x.own);
  const row=await other();
  assert.equal(row.role,'user');
  assert.match(row.alias,/^Luz Sierra · SM-[0-9a-f]{10}$/);
  assert.match(own.alias,/^Alba Norte · SM-[0-9a-f]{10}$/);
  const shortAddress='tercera@example.invalid',third=randomUUID(),expires=now()+3;
  fixture("INSERT INTO auth.users(id) VALUES ('"+third+"')");
  const temporaryApi=invitations(as('enrol'),{authPolicy,policyPin,
    inviteUserByEmail:async email=>({error:null,data:{user:{id:third,email,invited_at:true}}}),
    verifiedUser:async()=>({error:null,data:{user:{id:third,email:shortAddress,email_confirmed_at:true,invited_at:true,
      factors:[{status:'verified',factor_type:'totp',id:factor}]}}})});
  const short=await manage('invite',{...invite,workName:'Rosa Sur',role:'admin',recipient:sha(shortAddress),expires});
  const pending=(await accounts()).pending.find(x=>x.ticket===short.event);
  assert.match(pending.alias,/^Rosa Sur · SM-/);
  assert.equal(await temporaryApi.send(short.event,shortAddress),true);
  while(now()<expires)await new Promise(resolve=>setTimeout(resolve,50));
  const expiredProof='header.'+Buffer.from(JSON.stringify({sub:third,aud:'authenticated',role:'authenticated',
    iss:'https://'+project+'.supabase.co/auth/v1',aal:'aal2',session_id:session,exp:now()+60,amr:[{method:'totp',timestamp:now()}]})).toString('base64url')+'.test';
  assert.equal(await temporaryApi.complete(expiredProof,third,factor,session),false);
  assert.equal(sql("SELECT count(*) FROM admin_privado.memberships WHERE user_id='"+third+"'"),'0');
  assert.equal(sql("SELECT phase FROM admin_privado.invitations WHERE ticket='"+short.event+"'"),'sent');
  await manage('cancel',{ticket:short.event});
  console.log('007 plazos Auth, negocio y 24h, sin referencia cero envíos, alta emitida vencida rechazada');
  await manage('promote',{version:row.version});
  await assert.rejects(manage('suspend',{version:row.version}));
  const downgrade=version=>signed('manage',{action:'demote',version,reason:'Decisiones simultáneas'});
  const left=downgrade((await other()).version);
  const prior=verified;
  const startMfa=now();while(startMfa===now())await new Promise(resolve=>setTimeout(resolve,50));
  actor=second;expected='admin';verified=now();
  const right=downgrade(own.version);
  actor=original;expected='admin';verified=prior;
  await race(left,right);
  assert.equal(sql("SELECT count(*) FROM admin_privado.memberships WHERE active AND role='admin'"),'1');
  assert.equal(sql("SELECT count(*) FROM admin_privado.access_audit WHERE detail->>'action'='demote'"),'1');
  console.log('007 dos cambios de rol firmados en contención, un solo evento y un administrador activo');
  // JWT anterior a la rotación aun con el rol original.
  actor=second;expected='null';authorize();
  actor=original;expected='admin';
  await manage('suspend',{version:(await other()).version});
  assert.equal((await other()).alias,row.alias);
  actor=second;expected='null';authorize();
  actor=original;expected='admin';
  await manage('resume',{version:(await other()).version});
  const fresh=async()=>{
    const stamp=now();while(now()===stamp)await new Promise(done=>setTimeout(done,50));
    verified=now();
  };
  await fresh();
  generation=fg2(await overview()).generation;
  const deniedSchedule=await settingsFor('FG1',true,null,[]);
  actor=second;expected='user';
  await assert.rejects(call('settings',deniedSchedule));
  await assert.rejects(call('contacts',{}));
  await assert.rejects(manage('overview'));
  await assert.rejects(call('settings',settings(null)));
  await assert.rejects(call('decision',{inspect:'withdraw',course}));
  await assert.rejects(call('quality',{course,value:'archive',version:1,reason:'No permitido'}));
  actor=original;expected='admin';
  console.log('007 acceso verificado, invitación única, cancelación, rechazo de rol inyectado, rotación, suspensión y MFA posterior');
  const site=sitePort(as('site'),async()=>true);
  const edit={p_course_id:course,p_manual_overrides:{name:'Edición aprobable',description_long:'Descripción del editor'},p_version:1,p_reason:'Completar datos'};
  await assert.rejects(panel.command(...signed('admin_update_course',edit,'aal1')));
  const read=async(op,args)=>panelResult(op,args,await call(op,args));
  const list=await read('admin_get_course_queue_filtered',{p_first:20,p_editorial_status:'pending_review'});
  assert.equal(list[0].courses[0].course_id,course);
  const {course:item}= (await read('admin_get_course_editorial',{p_course_id:course}))[0];
  assert.equal(item.version,1);
  assert.equal(item.source,page.url);
  assert.ok(item.changes.some(c=>c.field==='name' && c.role==='FG2' && c.after===page.name));
  let state;
  async function move(action,form={}){
    const nav=await readQueue(read,{previous:state,form:action && new URLSearchParams({move:action,...form})},
      args=>read('admin_update_course',args),args=>call('decision',args));
    state=nav.state;
    return nav.view;
  }
  const filters={editorial:'pending_review',quality:'',institution:''};
  {
    assert.equal((await move()).total,1);
    await move('open:0',filters);
  }
  const once=signed('admin_update_course',edit);
  await assert.rejects(panel.command(once[0]+' ',once[1]));
  assert.equal((await call('admin_get_course_queue_filtered',{p_editorial_status:'pending_review'}))[0].course_id,course);
  {
    const values=Object.fromEntries(Object.entries(state.draft.values).map(([k,v])=>[k,v??'']));
    const saved=await move('save',{...values,...edit.p_manual_overrides,reason:edit.p_reason});
    assert.equal(saved.draft.mode,'saved');
    const preview=await move('preview');
    assert.equal(preview.decision.display.name,edit.p_manual_overrides.name);
    assert.equal((await panel.command(...once)).success,false);
    console.log('007 cola, guardado con auditoría y previa desde controladores Admin compilados');
  }
  const [audit]=await read('admin_get_course_audit',{p_course_id:course,p_first:1});
  assert.deepEqual(audit.events[0].new_values,{version:2,editorial_fields:edit.p_manual_overrides});
  await assert.rejects(panel.command(...once));
  assert.equal((await call('admin_update_course',edit)).success,false);
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.decision'),'0');
  const {display:oldDisplay,values:oldValues,...oldRef}=await call('decision',{inspect:'publish',course});
  assert.equal(oldValues.name,edit.p_manual_overrides.name);
  actor=second;expected='user';
  const change={...edit,p_version:2,p_manual_overrides:{name:'Edición revisada por segunda persona'}};
  assert.equal((await call('admin_update_course',change)).success,true);
  actor=original;expected='admin';
  assert.equal((await call('decision',{confirm:oldRef,reason:'Obsoleta'})).conflict,true);
  {
    assert.equal((await move('publish',{reason:'Revisión anterior'})).notice,'conflict');
    await move('filter',{...filters,editorial:'draft'});
    const reopened=await move('open:0',{...filters,editorial:'draft'});
    assert.equal(reopened.draft.source,page.url);
    assert.equal((await move('preview')).decision.display.name,change.p_manual_overrides.name);
  }
  const updated=await call('admin_get_course_editorial',{p_course_id:course});
  const diffs=updated.changes.filter(x=>x.role!=='FG2');
  assert.deepEqual(diffs.map(x=>[x.field,x.role]),[['name','admin'],['description_long','admin'],['name','user']]);
  assert.equal(diffs[0].after,diffs[2].before);
  assert.match(own.alias,/^Alba Norte · SM-[a-f0-9]{10}$/);
  assert.equal(diffs[0].author,own.alias);
  assert.equal(diffs[2].author,row.alias);
  assert.notEqual(diffs[0].author,diffs[2].author);
  const {display,values,...ref}=await call('decision',{inspect:'publish',course});
  assert.equal(values.name,change.p_manual_overrides.name);
  for(const reason of [null,' ','\t'.repeat(9)]){
    await assert.rejects(call('decision',{confirm:ref,reason}));
  }
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.decision'),'0');
  assert.equal((await call('decision',{confirm:{...ref,proof:sha('otra')},reason:'No coincide'})).conflict,true);
  const [toAudit,signature]=signed('decision',{confirm:ref,reason:'No se permite sin auditoría'});
  assert.throws(()=>fixture(`BEGIN;
    CREATE FUNCTION pg_temp.audit_abort() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Sin auditoría'; END $$;
    CREATE TRIGGER refuse BEFORE INSERT ON catalogo_privado.editorial_log FOR EACH ROW EXECUTE FUNCTION pg_temp.audit_abort();
    SET LOCAL ROLE sm_cert_panel;
    SELECT catalogo_privado.panel_command(${literal(toAudit)},${literal(signature)});COMMIT;`));
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.decision'),'0');
  assert.equal((await move('publish',{reason:'Edición revisada'})).notice,'publish');
  const approved=sql('SELECT request_id FROM catalogo_privado.decision');
  const after=await call('admin_get_course_editorial',{p_course_id:course});
  assert.equal(after.last_decision.author,diffs[0].author);
  assert.equal(after.last_decision.reason,'Edición revisada');
  assert.equal(after.changes.filter(c=>c.recent).length,0);
  assert.equal((await call('decision',{confirm:ref,reason:'Repetición'})).conflict,true);
  const cut=await site.current(approved);
  assert(!JSON.stringify(cut).includes(after.last_decision.author));
  console.log('007 tres cambios, dos autores y roles históricos, publicación con otro decisor y rechazo de obsoleta o sin motivo');
  assert.equal(cut.projection[0].name,values.name);
  assert.equal(cut.binding.initial.capture,stored.capture);
  assert.equal(cut.monitor,null);
  assert.equal(Object.keys(cut.projection[0]).length,28);
  console.log('007 AAL2 y RPC de rol 007, orden firmada, borrador, repetición rechazada, decisión y publicación por edición exacta');
  const route='courses/'+cut.projection[1].slug+'/'+cut.projection[0].slug+'/index.html';
  const grant={...cut.binding,route,sha256:fingerprint(cut.projection),is_mock_data:false};
  const iso=t=>new Date(t).toISOString().slice(0,19)+'Z';
  const permit=JSON.stringify({origin:'https://'+project+'.supabase.co',version:2,
    since:iso(Date.now()-10000),until:iso(Date.now()+500000),approved:[grant]});
  const reference=fingerprint(grant);
  const scope=JSON.stringify({institution:id,pair:digest,origin,project,mode:'approved-editions-v1',since:Date.now()-1000,until:Date.now()+120000});
  const dynamic=editions(as('site'),async()=>true,scope,sha(scope));
  await assert.rejects(dynamic.page(0,sha('ajeno')));
  const freshRows=async()=> (await dynamic.page(0,sha(scope))).rows.map(text=>JSON.parse(text).course.name);
  assert.deepEqual(await freshRows(),[values.name]);
  const {buildCut,service}=publication(as('site'),async()=>true,permit,sha(permit));
  const sealed=await buildCut();
  assert.equal(await service.available([reference],sha(permit)),true);
  assert.equal(await service.available([sha('otro')],sha(permit)),false);
  const publicKey='sb_publishable_'+'y'.repeat(24);
  const script=new URL('../../web/scripts/certificacion.mjs',import.meta.url);
  const code=readFileSync(script,'utf8').replaceAll('import.meta.url',JSON.stringify(script.href))
    .replace(/from '([.][^']+)'/g,(_,path)=>"from '"+new URL(path,script).href+"'")
    .replace('b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06',sha(publicKey));
  const {readFree,detailArtifacts}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
  const commit='a'.repeat(40);
  const config={CERT_NUEVA_URL:'https://'+project+'.supabase.co',CERT_NUEVA_PUBLICABLE:publicKey,
    CERT_NUEVA_KEY_SHA256:sha(publicKey),CERT_NUEVA_VERSION:'2',CERT_NUEVA_PERMISO:permit,CERT_NUEVA_PERMISO_SHA256:sha(permit),
    CERT_NUEVA_CORTE:sealed.content,CERT_NUEVA_CORTE_SHA256:sealed.sha256,CF_PAGES:'1',CF_PAGES_BRANCH:'develop',
    CF_PAGES_COMMIT_SHA:commit,CF_PAGES_URL:'https://studiamatch-certificacion-git.pages.dev',
    CERTIFICACION_MODO:'free',CERT_PERIMETRO:'verificado'};
  const empty=async url=>({url,status:200,redirected:false,json:async()=>[],headers:new Headers({'content-range':'*/0'})});
  const catalog=await readFree(config,empty);
  assert.equal(catalog.selected.courses[0].name,values.name);
  await assert.rejects(readFree({...config,CERT_NUEVA_CORTE:'[]'},empty));
  const files=new Map(['index.html','index.txt','__next._full.txt','__next._tree.txt',
    '__next.courses.$d$institution.$d$slug.__PAGE__.txt'].map(n=>[route.replace('index.html',n),Buffer.from(values.name)]));
  const worker=detailArtifacts(files,catalog,'certificacion-'+commit+'-'+randomUUID(),config)['_worker.js'];
  assert(!worker.includes(approved) && !worker.includes(cut.binding.initial.rawHash));
  const pages=(await import('data:text/javascript;base64,'+Buffer.from(worker).toString('base64'))).default;
  const get=svc=>pages.fetch(new Request(config.CF_PAGES_URL+'/'+route),{...config,INFORMATION:svc,
    ASSETS:{fetch:async()=>new Response(values.name)}});
  assert.equal((await get(undefined)).status,503);
  const delivered=await get(service);
  assert.equal(delivered.headers.get('referrer-policy'),'same-origin');
  assert.equal(await delivered.text(),values.name);
  console.log('007 corte privado, 28 campos, lector Free y Worker generado, sin servicio cierra');
  const none=JSON.stringify({...JSON.parse(permit),approved:[]});
  const live={...config,CERT_NUEVA_PERMISO:none,CERT_NUEVA_PERMISO_SHA256:sha(none),CERT_NUEVA_EDICIONES_SHA256:sha(scope),
    CERT_NUEVA_CORTE:undefined,CERT_NUEVA_CORTE_SHA256:undefined};
  const blank=await readFree(live,empty);
  const bundle=detailArtifacts(new Map([['index.html',Buffer.from('Portada')]]),blank,
    'certificacion-'+commit+'-'+randomUUID(),live)['_worker.js'];
  const portal=(await import('data:text/javascript;base64,'+Buffer.from(bundle).toString('base64'))).default;
  const portalHost='https://certificacion.studiamatch.com';
  const pageOf=async offset=>{
    const response=await portal.fetch(new Request(portalHost+'/catalog/editions?offset='+offset),{...live,INFORMATION:dynamic});
    assert.equal(response.status,200);
    assert.match(response.headers.get('cache-control'),/no-store/);
    const body=await response.text();
    assert(!body.includes('roi_months') && !body.includes(approved) && !body.includes(diffs[0].author));
    return JSON.parse(body);
  };
  const client=async()=>{
    if(!existsSync(new URL('./client/catalog-editions.js',import.meta.url)))
      return (await pageOf(0)).rows.map(text=>JSON.parse(text).course.name);
    process.env.SM_CATALOG_EDITIONS='1';
    const {readEditions}=await import('./client/catalog-editions.js');
    return (await readEditions(pageOf)).rows.map(row=>row.name);
  };
  assert.deepEqual(await client(),[values.name]);
  // Dos cortes PG17 de la misma captura concreta, antes y después de retirar solo una fecha.
  assert.equal(cuts.length,2);
  const pairs=[];
  for(const snapshot of cuts){
    const replay=editions({project,version,query(statement,params){
      assert.match(statement,/catalogo_privado[.]edition_cut/);
      assert.deepEqual(params,[id,digest]);
      return {rows:[{value:snapshot}]};
    }},async()=>true,scope,sha(scope));
    const readPage=offset=>replay.page(offset,sha(scope));
    const {rows}=await readPage(0);
    if(existsSync(new URL('./client/catalog-editions.js',import.meta.url))){
      const {readEditions}=await import('./client/catalog-editions.js');
      assert.deepEqual((await readEditions(readPage)).rows.map(c=>c.edition_id),rows.map(r=>JSON.parse(r).edition));
    }
    pairs.push(rows.map(row=>JSON.parse(row)));
  }
  assert.deepEqual(pairs.map(pair=>pair.map(x=>x.edition)),[['1','2'],['1']]);
  assert.equal(pairs[0][0].course.id,pairs[0][1].course.id);
  assert.notEqual(pairs[0][0].course.start_date,pairs[0][1].course.start_date);
  assert.notEqual(pairs[0][0].proof,pairs[0][1].proof);
  assert.deepEqual(pairs[0][0],pairs[1][0]);
  console.log('007 lector por edición sobre dos cortes PG17, mismo curso, retiro solo de la segunda, primera intacta');
  const sent=[];
  const transport=async(url,{body,headers})=>{
    assert.equal(url,'https://api.resend.com/emails');
    const mail=JSON.parse(body);
    sent.push([headers['Idempotency-Key'],mail.to[0]]);
    return Response.json({id:randomUUID()});
  };
  const env={...config,INFORMATION:service,INFORMATION_ADMIN:'admin@example.invalid',INFORMATION_FROM:'aviso@example.invalid',RESEND_API_KEY:'ensayo-local'};
  const send=async()=>{
    const previous=globalThis.fetch;
    globalThis.fetch=transport;
    try{
      const origin=config.CF_PAGES_URL;
      return await pages.fetch(new Request(origin+'/api/informacion',{method:'POST',
        headers:{'content-type':'application/json',origin,'CF-Connecting-IP':'192.0.2.1'},
        body:JSON.stringify({reference,consent:'informacion-v1',email:'uno@example.invalid'})}),env);
    }finally{ globalThis.fetch=previous; }
  };
  assert.equal((await send()).status,201);
  assert.equal((await send()).status,201);
  assert.equal(sent.length,2);
  assert.equal(sql('SELECT count(*) FROM admin_privado.information_requests'),'1');
  assert.equal(new Set(sent.map(x=>x[0])).size,2);
  assert.deepEqual(await call('contacts',{}),[{course:values.name,email:'uno@example.invalid'}]);
  assert.equal(sql("SELECT count(*) FROM admin_privado.notification_outbox WHERE delivery='accepted'"),'2');
  const extra={...edit,p_version:3,p_manual_overrides:{name:'Cambio de borrador pendiente'}};
  assert.equal((await call('admin_update_course',extra)).success,true);
  assert.equal((await site.current(approved)).projection[0].name,values.name);
  assert.deepEqual(await client(),[values.name]);
  actor=second;expected='user';
  const {display:d2,values:v2,...next}=await call('decision',{inspect:'publish',course});
  assert.equal((await call('decision',{confirm:next,reason:'Nueva aprobación de usuario'})).committed,true);
  actor=original;expected='admin';
  assert.equal(await site.current(approved),null);
  const latest=await call('admin_get_course_editorial',{p_course_id:course});
  assert.equal(latest.last_decision.role,'user');
  assert.equal(latest.changes.filter(c=>c.recent).length,0);
  const newer=sql('SELECT request_id FROM catalogo_privado.decision WHERE revision_no=4');
  const currentCut=await site.current(newer);
  assert.equal(currentCut.projection[0].name,v2.name);
  assert.equal((await get(service)).status,503);
  await manage('suspend',{version:(await other()).version});
  assert.equal((await other()).alias,row.alias);
  assert.deepEqual((await call('admin_get_course_editorial',{p_course_id:course})).changes,latest.changes);
  console.log('007 publicación user con motivo propio, nueva versión, atribución intacta tras suspensión');
  assert.deepEqual(await client(),[v2.name]);
  // 010 no permite una segunda captura sobre el mismo par. Se comprueba
  // aislamiento con otra institución y su propio permiso de lectura.
  const distinct={...capture,job:randomUUID(),url:origin+'/otra/'};
  await assert.rejects(runStation(flow,distinct,{...tx(),harvester,read:()=>assert.fail('Lectura indebida')}));
  const {institution,pair,origin:secondOrigin}=secondPair;
  const sibling=randomUUID(), otherPage={...page,url:secondOrigin+'/otra/'};
  const otherContext=await flow.context(institution);
  const listing={...job('FG1'),institution,pair,url:otherContext.seeds[0]};
  const fetchOther=async url=>{
    const content=url===listing.url?{...index,itemListElement:[otherPage]}:otherPage;
    return Object.defineProperty(new Response(html(content)),'url',{value:url});
  };
  const proposal2=await runStation(flow,listing,{...tx(),read:fetchOther});
  assert.deepEqual(proposal2.candidates,[otherPage.url]);
  const approval2={...approval,institution,pair,origin:secondOrigin,proposal:proposal2.proposal,approval:randomUUID()};
  assert.equal(await auth.approve(approval2),approval2.approval);
  const reader=courseReader({course:sibling,category,category_name:'Ensayo',edition:'2',slug:'otra',institution,
    topic:page.about,url:otherPage.url,zone:'America/Lima',authority:'Ensayo'});
  await choose('cloudflare',large);
  assert.deepEqual(await choose('cloudflare',small),['groq','openai','cloudflare']);
  rejectOpenAI=true;
  await runStation(flow,{...capture,job:randomUUID(),institution,pair,source:proposal2.proposal,url:otherPage.url},
    {...tx(),harvester:reader,read:fetchOther});
  assert.deepEqual(used,['groq','openai','groq','openai','cloudflare']);
  assert.equal(sql("SELECT string_agg(jsonb_array_length(field_sources#>'{inference,attempts}')::text,',' ORDER BY 1+jsonb_array_length(field_sources#>'{inference,attempts}')) FROM catalogo_privado.stage_result WHERE stage='classified'"),'2,3');
  console.log('011 cadena privada FG2, orden y reemplazo auditados, segundo y tercero efectivos, lote congelado');
  const models=sql("SELECT field_sources->'inference'->>'model' FROM catalogo_privado.stage_result WHERE stage='classified' ORDER BY 1");
  assert.equal(models,nano+'\n'+small);
  console.log('010 dos modelos por proveedor, rechazo de cruces y omisiones, elección auditada y efectiva en ambas capturas sintéticas');
  assert.equal(sql(`SELECT count(*) FROM catalogo_privado.stage_result WHERE stage='classified' AND field_sources->'inference' @> '{"used":true,"duration":true,"mode":false}'::jsonb`),'2');
  await choose('rules');
  console.log('010 Admin MFA, selección y sustitución del motor, OpenAI y Cloudflare simulados, procedencias FG2 y vuelta a reglas');
  const otherScope=JSON.stringify({...JSON.parse(scope),institution,pair,origin:secondOrigin});
  const secondReader=editions(as('site'),async()=>true,otherScope,sha(otherScope));
  const readSecond=async()=> (await secondReader.page(0,sha(otherScope))).rows.map(text=>JSON.parse(text).course.name);
  const sister='Segunda ficha';
  const quality=(value,version)=>call('quality',{course:sibling,value,version,reason:'Control de verificación'});
  assert((await quality('pending',1)).committed);
  assert.equal((await call('admin_update_course',{...edit,p_course_id:sibling,p_version:2,p_manual_overrides:{name:sister}})).success,true);
  assert.equal((await call('decision',{inspect:'publish',course:sibling})).available,false);
  assert((await quality('complete',3)).committed);
  const checked=await call('admin_get_course_editorial',{p_course_id:sibling});
  assert.equal(checked.version,4);
  assert.equal(checked.revision,3);
  assert.equal(checked.changes.filter(c=>c.role!=='FG2').length,1);
  console.log('007 calidad con versión 4 y revisión 3, sin inventar un cambio de campo');
  const {display:otherDisplay,values:otherValues,...nextRef}=await call('decision',{inspect:'publish',course:sibling});
  assert.equal((await call('decision',{confirm:nextRef,reason:'Otra ficha autorizada'})).committed,true);
  assert.deepEqual(await client(),[v2.name]);
  assert.deepEqual(await readSecond(),[sister]);
  const monitor={...job('FG3'),source:proposal,url:capture.url,approval:newer,massFailure:false};
  const verify=monitorFor(currentCut.binding);
  assert.equal(verify(Buffer.from('distinta'),monitor).matched,false);
  const attempt=await openSlot({...monitor,job:randomUUID()},{...tx(),verify});
  const beforeRounds=sql("SELECT count(*) FROM catalogo_privado.observation");
  for(const invalid of [undefined,null,'false',0]) {
    await assert.rejects(auth.admit({...attempt,massFailure:invalid}));
  }
  const checkAdmission=async order=>{
    const admitted=await auth.admit(order);
    for(const patch of [{massFailure:true},{massFailure:undefined},{mass:true}]){
      await assert.rejects(flow.ready({...attempt,...patch}));
      await assert.rejects(flow.record({...attempt,...patch,status:404}));
    }
    await assert.rejects(flow.record({...attempt,status:200,raw:sha('captura distinta'),matched:true,
      date:currentCut.binding.start,digest:currentCut.binding.decision.digest}));
    assert.equal(sql("SELECT count(*) FROM catalogo_privado.observation"),beforeRounds);
    assert.equal(await flow.ready(attempt),true);
    return admitted;
  };
  await runStation(flow,attempt,{...tx(),verify,approveRun:checkAdmission});
  await checkSlot(attempt,{...tx(),verify});
  console.log('007 FG3 rechaza clasificación ausente, alterada o ambigua y 200 con captura ajena');
  assert.equal((await site.current(newer)).monitor.matched,true);
  assert.equal((await get(service)).status,503);
  const observed=await runStation(flow,monitor,{...tx(404),verify});
  receipt(monitor,404,'observation x',`x.round_id=r.round_id AND x.round_id=${literal(observed.round)}
    AND x.purpose='monitor' AND x.status=404 AND NOT x.source_down AND x.source_id=${literal(proposal)}`);
  assert.equal(await site.current(newer),null);
  assert.equal((await get(service)).status,503);
  assert.deepEqual(await client(),[]);
  assert.deepEqual(await readSecond(),[sister]);
  await assert.rejects(buildCut());
  assert.notEqual((await send()).status,201);
  assert.equal(sent.length,2);
  await runStation(flow,{...monitor,job:randomUUID()},{...tx(),verify});
  assert.equal(await site.current(newer),null);
  const choice=await call('decision',{inspect:'withdraw',course});
  const {values:ignored,display:hidden,...withdraw}=choice;
  assert.equal((await call('decision',{confirm:withdraw,reason:'Retiro de ensayo'})).committed,true);
  assert.equal(await site.current(newer),null);
  const countBefore=reads;
  await assert.rejects(runStation(flow,{...monitor,job:randomUUID()},{...tx(),verify}));
  assert.equal(reads,countBefore);
  assert.equal((await call('quality',{course,version:4,value:'archive',reason:'Archivo tras retirar'})).committed,true);
  assert.equal((await call('admin_get_course_queue_filtered',{})).length,1);
  assert.deepEqual(await client(),[]);
  assert.deepEqual(await readSecond(),[sister]);
  console.log('LAB-PG17 FG3 recibo verificado');
  console.log('007 Worker dinámico y dos fichas, relectura al publicar, conserva la otra tras FG3 y retiro');
  console.log('007 solicitudes 1/2, bandeja privada y retirada, FG3 404 oculta y bloquea contacto');
}
