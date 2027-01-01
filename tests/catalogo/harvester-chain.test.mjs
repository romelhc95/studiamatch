import {controlPage,settingsPage} from '../../admin/cloudflare/management.mjs';
import {integrations} from '../../admin/cloudflare/harvester-models.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomBytes,randomUUID} from 'node:crypto';
import {custody} from '../../scripts/certificacion/custody.mjs';
import {providers} from '../../scripts/certificacion/providers.mjs';
import {runStation} from '../../scripts/certificacion/station.mjs';

const input={description:'4 horas',missing:['duration']};
const literal={duration:'4 horas',mode:null};
const ids=['gpt-4.1-nano','openai/gpt-oss-20b','@cf/meta/llama-3.3-70b-instruct-fp8-fast'];
const recipe='prueba de cadena',url='https://ensayo.invalid/ficha';
const order={station:'FG2',source:randomUUID(),institution:'ensayo',url,pair:'a'.repeat(64),
  actor:'b'.repeat(64),extractor:createHash('sha256').update(recipe).digest('hex')};
function setup(outcomes,timeout,identity={model:ids[0]}){
  const calls=[],master=randomBytes(32),keys=['sk-','gsk_'].map(k=>k+randomBytes(24).toString('hex'));
  const reply=i=>{
    calls.push(i);
    const status=outcomes[i];
    if(status instanceof Response)return status;
    if(status==='lost')throw Error('sin acuse');
    if(status==='timeout')return new Promise(()=>{});
    if(typeof status==='number')return new Response(null,{status});
    const data=status??literal;
    if(i===2)return Response.json({response:data});
    const text=JSON.stringify(data);
    if(i===1)return Response.json({model:ids[i],choices:[{finish_reason:'stop',message:{role:'assistant',content:text}}]});
    return Response.json({...identity,status:'completed',output:[{type:'message',role:'assistant',status:'completed',
      content:[{type:'output_text',text}]}]});
  };
  const adapters=providers({CERT_OPENAI_ENABLED:'1',CERT_WORKERS_AI_ENABLED:'1',CERT_GROQ_ENABLED:'1',
    AI:{async run(id,args,options){
      assert.equal(id,ids[2]);assert.equal(options.returnRawResponse,true);
      assert.deepEqual(JSON.parse(args.messages[1].content),input);
      assert(keys.every(k=>!JSON.stringify(args).includes(k)));
      return reply(2);
    }}},async(address,options)=>{
    const i=['https://api.openai.com/v1/responses','https://api.groq.com/openai/v1/chat/completions'].indexOf(address);
    assert(i>=0 && options.method==='POST' && options.redirect==='error' && options.headers.Authorization==='Bearer '+keys[i]);
    assert(!JSON.stringify(options).includes(keys[1-i]));
    const request=JSON.parse(options.body);
    assert.equal(request.model,ids[i]);
    assert.deepEqual(JSON.parse(i===0?request.input:request.messages[1].content),input);
    if(i===1){
      assert.equal(request.response_format.type,'json_schema');
      assert.equal(request.response_format.json_schema.strict,true);
      assert.equal(request.response_format.json_schema.schema.additionalProperties,false);
    }
    return reply(i);
  });
  const vault=custody(master,adapters,timeout);
  const chain=[vault.seal('openai',ids[0],keys[0]),vault.seal('groq','gpt-oss-20b',keys[1]),
    vault.seal('cloudflare','llama-3.3-70b-instruct-fp8-fast')];
  const run=(engines=chain,duration=null)=>runStation({
    context:()=>({origin:new URL(url).origin,pair:order.pair}),engine:()=>engines,ready:()=>true,
    record:q=>{assert(keys.every(k=>!JSON.stringify(q).includes(k)));return q;}
  },{...order,job:randomUUID()},{
    read:()=>Object.defineProperty(new Response('ensayo'),'url',{value:url}),approveRun:()=>true,
    harvester:{recipe,normalized:()=>({signals:{summary:'Taller de 4 horas',mode:'valid',duration:duration?'valid':'absent'}}),
      enriched:()=>({description_long:'Taller de 4 horas · Viernes',mode:'Virtual',duration}),classified:v=>v},
    enrich:vault.enrich
  });
  return {calls,adapters,chain,run,enrich:vault.enrich};
}

test('FG2 respeta cada posición, el primer éxito, la desactivación y el agotamiento sin mezclar claves',async()=>{
  for(const [outcomes,expected] of [[[],[0]],[[429],[0,1]],[[401,403],[0,1,2]],[[404,429,403],[0,1,2]]]){
    const {calls,run}=setup(outcomes);
    const row=await run();
    assert.deepEqual(calls,expected);
    assert.equal(row.inference.attempts.length,expected.length);
    assert.equal(row.inference.used,outcomes.length<3);
    assert.equal(row.fields.duration,outcomes.length===3?null:literal.duration);
    assert.equal(row.inference.attempts.at(-1).result,outcomes.length===3?'rejected':'confirmed');
  }
  const {calls,run,chain,adapters}=setup([,,429]);
  await run(chain,'4 horas');await run(null);
  await assert.rejects(run([chain[0],chain[0]]));
  assert.deepEqual(calls,[]);
  adapters.delete('openai');
  const row=await run([chain[2],chain[0],chain[1]]);
  assert.deepEqual(calls,[2,1]);
  assert.deepEqual(row.inference.attempts.map(a=>a.result),['rejected','unavailable','confirmed']);
});

test('OpenAI acredita el modelo antes de aceptar o descartar una salida completa',async()=>{
  for(const model of [undefined,null,'','gpt-4.1-mini',ids[0]+'-2099-01-01',ids[0]+'-2025-02-31']){
    for(const body of [literal,{}]){
      const {calls,run}=setup([body],1000,{model});
      const row=await run();
      assert.deepEqual(calls,[0]);
      assert.equal(row.inference.reason,'unconfirmed');
      assert.deepEqual(row.inference.attempts,[{provider:'openai',model:ids[0],result:'uncertain'}]);
      assert.equal(row.fields.duration,null);
    }
  }
  const {calls,run}=setup([],1000,{model:ids[0]+'-2025-04-14'});
  assert.equal((await run()).fields.duration,'4 horas');
  assert.deepEqual(calls,[0]);
});

test('Una posición y una llamada, sin confundir falta de acuse con rechazo o salida inválida',async()=>{
  for(const [value,result,reason] of [[429,'rejected','rejected'],[{},'unusable','unusable'],
    ['lost','uncertain','unconfirmed'],[literal,'confirmed',undefined]]){
    const {calls,run,chain}=setup([value]);
    const row=await run(chain[0]);
    assert.equal(row.inference.reason,reason);
    assert.deepEqual(row.inference.attempts,[{provider:'openai',model:ids[0],result}]);
    assert.deepEqual(calls,[0]);
  }
});

test('Un fallo incierto o una abstención impiden pasar al siguiente',async()=>{
  for(const failure of ['lost','timeout',500,503,
    Response.json({error:{message:'Servicio no disponible'}},{status:503,headers:{'Retry-After':'1'}})]){
    const {run,calls}=setup([failure],100);
    const row=await run();
    assert.deepEqual(calls,[0]);
    assert.equal(row.fields.duration,null);
    assert.equal(row.inference.reason,'unconfirmed');
    assert.equal(row.inference.attempts[0].result,'uncertain');
  }
  for(const bad of [{...literal,duration:'14 horas'},{...literal,mode:'Virtual'}]){
    const {run,calls}=setup([bad,429]);
    const row=await run();
    assert.deepEqual(calls,[0,1,2]);
    assert.deepEqual(row.inference.attempts.map(a=>a.result),['unusable','rejected','confirmed']);
    assert.equal(row.fields.duration,'4 horas');
    assert.equal(row.fields.mode,'Virtual');
  }
  const {run,calls}=setup([429,{duration:null,mode:null}]);
  const row=await run();
  assert.deepEqual(calls,[0,1]);assert.equal(row.inference.duration,false);
  assert.equal(row.inference.used,true);
});

test('Catálogo por clave y proveedor, sin contaminación entre consultas ni credencial para Workers AI',async()=>{
  const keys=['sk-','sk-','gsk_'].map(prefix=>prefix+randomBytes(20).toString('hex'));
  let calls=0;
  const vault=custody(randomBytes(32),providers({CERT_OPENAI_ENABLED:'1',CERT_GROQ_ENABLED:'1'},async(url,options)=>{
    calls++;
    const index=keys.findIndex(k=>options.headers.Authorization==='Bearer '+k);
    assert.equal(options.method,'GET');
    assert.equal(url,index===2?'https://api.groq.com/openai/v1/models':'https://api.openai.com/v1/models');
    return Response.json({data:[{id:[ids[0],'gpt-4.1-mini','openai/gpt-oss-120b'][index]},
      {id:'ajeno'},{id:index===2?ids[0]:ids[1]},{id:ids[1],active:false}]});
  }));
  for(const [i,expected] of [ids[0],'gpt-4.1-mini','gpt-oss-120b'].entries()){
    const entries=await vault.catalog(i===2?'groq':'openai',keys[i]);
    assert.deepEqual(entries.map(x=>x.model),[expected]);
    assert(!JSON.stringify(entries).includes(keys[i]));
  }
  await assert.rejects(vault.catalog('groq',keys[0]));
  await assert.rejects(vault.catalog('openai',keys[2]));
  await assert.rejects(vault.catalog('cloudflare'));
  assert.equal(calls,3);
});

test('Harvester distingue la prioridad guardada del fallo del directorio y explica la pausa',async()=>{
  const chain=[{provider:'groq',model:'gpt-oss-20b'},{provider:'mistral',model:'mistral-small-latest'}];
  const execute=async op=>op==='settings'?{committed:true,event:'ok'}:
    {members:[],audit:[],pending:[],flows:[{station:'FG2',generation:'2',chain:[...chain].reverse()}]};
  const previous={menu:{source:'offline',enabled:['groq','mistral']},controls:{flows:[{station:'FG2',generation:'1',chain}]}};
  const form=new URLSearchParams({move:'control:up:mistral',reason:'Cambiar prioridad'});
  const {view}=await controlPage({previous,form},execute);
  const html=settingsPage(view,String,(_,label)=>label);
  assert(html.includes('Prioridad actualizada.') && html.includes('Principal · Mistral'));
  assert(!html.includes('No se pudo actualizar'));
  assert(html.includes('Si el proveedor no confirma la solicitud, FG2 se detiene para evitar un posible cobro duplicado.'));
});

test('Directorio explícito de 334 entradas. La oferta externa no controla capacidades ni recibe claves',async()=>{
  const record=(id,name=id)=>[id,{id,name,env:['IGNORAR'],api:'https://otro.invalid'}];
  const index={version:1,providers:Object.fromEntries([record('cloudflare-workers-ai'),record('groq','<Otra>'),
    ...Array.from({length:332},(_,i)=>record('otro-'+i))])};
  const controls={flows:[{station:'FG2',chain:[{provider:'openai',model:'gpt-4.1-mini'}],generation:'2'}],
    members:[],audit:[],pending:[]};
  const requests=[],executed=[];
  const vault=custody(randomBytes(32),providers({CERT_GROQ_ENABLED:'1',CERT_OPENAI_ENABLED:'1',CERT_WORKERS_AI_ENABLED:'1',
    AI:{models(){assert.fail();},run(){assert.fail();}}}));
  let data=index;
  const services={
    directory:refresh=>vault.directory(refresh,async(url,options)=>{
      requests.push({url,options});
      if(!data)throw Error('no disponible');
      return Response.json(data);
    }),
    catalog(){executed.push('catalog');}
  };
  const post=(move,previous,provider)=>controlPage({previous,
    form:new URLSearchParams({move:'control:'+move,...move==='directory'?{slot:'1'}:
      move==='search'?{query:provider}:provider?{provider}:{}})},async op=>{
    assert.equal(op,'manage');return controls;
  },services);
  const opened=await post('open');
  assert.equal(requests.length,0);
  assert(!opened.view.menu);
  assert(!settingsPage(opened.view,String,(_,label)=>label).includes('name="provider"'));
  assert.equal((await post('select:1',opened.state,'groq')).view.status,'unavailable');
  const refreshed=await post('directory',opened.state);
  assert.deepEqual(refreshed.view.menu.enabled,['groq','cloudflare']);
  assert.equal(refreshed.view.entries.length,334);
  const html=settingsPage({...refreshed.view,csrf:'vista'},s=>s.replaceAll('<','&lt;'),(move,label)=>label);
  assert(!/IGNORAR|otro[.]invalid|<Otra>|name="key"/.test(html));
  assert(html.includes('otro-331') && html.includes('Sin integración revisada'));
  assert.equal(html.match(/name="provider"/g).length,1);
  const filtered=await post('search',refreshed.state,'oTrA');
  assert.deepEqual(filtered.view.entries.map(e=>e.id),['groq']);
  assert.equal((await post('select:1',filtered.state,'cloudflare')).view.status,'unavailable');
  const unknown=await post('search',filtered.state,'OTRO-331');
  assert.equal(unknown.view.entries.length,1);
  const unavailable=settingsPage(unknown.view,String,(_,label)=>label);
  assert(unavailable.includes('Sin integración revisada') && !unavailable.includes('name="key"'));
  assert.equal((await post('select:1',unknown.state,'otro-331')).view.status,'unavailable');
  assert.equal((await post('search',unknown.state,'')).view.entries.length,334);
  assert.deepEqual((await post('search',unknown.state,'jamás')).view.entries,[]);
  assert.equal(requests.length,1);
  for(const [position,id] of [[0,'otro-1'],[1,'openai'],[2,'groq'],[3,'cloudflare']]){
    const res=await post('select:'+position,refreshed.state,id);
    assert.equal(res.view.status,'unavailable');
  }
  const selected=await post('select:1',refreshed.state,'cloudflare');
  const binding=settingsPage(selected.view,String,(move,label)=>label);
  assert(!binding.includes('name="key"') && binding.includes('Consultar modelos de mi cuenta') && binding.includes('Cloudflare Workers AI'));
  data={version:1,providers:Object.fromEntries([record('openai'),record('otro-332')])};
  const changed=await post('directory',selected.state);
  assert.deepEqual(changed.view.menu.enabled,['openai']);
  assert(!changed.state.selected && !changed.state.choice);
  for(data of [null,{...index,version:2},{version:1,providers:{fake:{id:'groq',name:'fake'}}}]){
    const res=await post('directory',refreshed.state);
    assert.equal(res.view.menu.source,'offline');
    assert.deepEqual(res.view.menu.enabled,[]);
    const offline=settingsPage(res.view,String,(_,label)=>label);
    assert(offline.includes('No se pudo actualizar el directorio de proveedores. Se conserva el orden guardado.'));
    assert(offline.includes('Volver a consultar el directorio') && !/name="(?:provider|key|model)"/.test(offline));
    assert.equal((await post('select:1',res.state,'groq')).view.status,'unavailable');
    assert.deepEqual(res.view.controls,controls);
  }
  assert.deepEqual(executed,[]);
  assert.equal(requests.length,5);
  for(const {url,options} of requests){
    assert.equal(url,'https://models.dev/experimental/v2.0/index.json');
    assert(options.method==='GET' && options.credentials==='omit' && options.redirect==='error' &&
      !options.headers && !options.body);
  }
});

test('Catálogos por cuenta paginados, modelos de texto activos y rechazo de una lista inconclusa',async()=>{
  const key='sk-'+randomBytes(20).toString('hex'),urls=[];
  let loop=false;
  const v=custody(randomBytes(32),providers({CERT_OPENAI_ENABLED:'1'},async(url,opts)=>{
    urls.push(url);
    assert(opts.headers.Authorization==='Bearer '+key);
    const first=!url.includes('?')||loop;
    return Response.json(first?{data:[{id:'gpt-4o-mini'},{id:'audio'},{id:'gpt-4.1'}],last_id:'gpt-4.1',has_more:true}:
      {data:[{id:'gpt-4o-mini'},{id:'gpt-4.1-2025-04-14'},{id:'gpt-4o-realtime-preview'},
        {id:'gpt-5-mini',active:false},{id:'gpt-5-nano'}],has_more:false});
  }));
  assert.deepEqual((await v.catalog('openai',key)).map(x=>x.model),
    ['gpt-4o-mini','gpt-4.1','gpt-4.1-2025-04-14','gpt-5-nano']);
  assert.deepEqual(urls,['https://api.openai.com/v1/models','https://api.openai.com/v1/models?after=gpt-4.1']);
  loop=true;
  await assert.rejects(v.catalog('openai',key));
  assert.equal(urls.length,4);
  const binding=custody(null,providers({CERT_WORKERS_AI_ENABLED:'1',AI:{
    models({page}){return page===1?Array(100).fill({name:'@cf/meta/llama-3-8b-instruct'}):
      [{name:'@cf/meta/llama-3.1-8b-instruct'},{name:'@cf/otra/llama-3.1-8b-instruct'}];},
    run(){assert.fail();}
  }}));
  assert.equal((await binding.catalog('cloudflare')).length,2);
  assert.deepEqual((await custody(null,providers({CERT_WORKERS_AI_ENABLED:'1',AI:{run(){}}})).directory(false)).enabled,[]);
});

test('Mistral, Google y Groq en cualquier orden. Sin inferencia al consultar. Sin dependencia del índice',async()=>{
  const token=()=>randomBytes(16).toString('hex');
  const keys={groq:'gsk_'+token(),mistral:token(),google:'AIza'+token()};
  const hosts={groq:'https://api.groq.com/openai/v1',mistral:'https://api.mistral.ai/v1',
    google:'https://generativelanguage.googleapis.com/v1beta/openai'};
  const model={groq:'openai/gpt-oss-120b',mistral:'mistral-large-latest',google:'gemini-2.5-flash-lite'};
  const active=Object.keys(hosts);
  let calls=[],list=0,pending=false,results=[];
  const send=async(url,options)=>{
    const p=active.find(x=>url.startsWith(hosts[x]+'/'));
    assert(p && options.headers.Authorization==='Bearer '+keys[p] && !pending);
    for(const name of active)if(name!==p)assert(!JSON.stringify(options).includes(keys[name]));
    if(options.method==='GET'){
      list++;
      assert.equal(url,hosts[p]+'/models');
      return Response.json({data:[{id:model[p],capabilities:{completion_chat:true}},
        {id:'mistral-small-latest',capabilities:{completion_chat:false}},{id:'gemini-2.5-flash-image'},
        {id:'audio-model'}]});
    }
    const req=JSON.parse(options.body);
    assert.equal(url,hosts[p]+'/chat/completions');
    assert.equal(req.model,model[p]);
    assert.equal(req.response_format.type,p==='mistral'?'json_object':'json_schema');
    assert.deepEqual(JSON.parse(req.messages[1].content),input);
    pending=true;
    calls.push(p);
    await Promise.resolve();
    pending=false;
    const value=results.shift();
    if(value==='lost')throw Error('sin acuse');
    if(typeof value==='number')return new Response(null,{status:value});
    const content=value==='bad'?'{}':JSON.stringify(value??literal);
    return Response.json({model:req.model,choices:[{finish_reason:'stop',message:{role:'assistant',content}}]});
  };
  const vault=custody(randomBytes(32),providers({CERT_MISTRAL_ENABLED:'1',CERT_GOOGLE_ENABLED:'1',CERT_GROQ_ENABLED:'1'},send));
  const saved={};
  for(const p of active){
    const options=await vault.catalog(p,keys[p]);
    assert.equal(options.length,1);
    saved[p]=options[0];
    for(const k of active)if(k!==p)await assert.rejects(vault.catalog(k,keys[p]));
  }
  assert(!calls.length && list===3);
  assert.equal((await vault.directory(true,()=>Promise.reject(Error()))).source,'offline');
  for(const p of active)assert.deepEqual((await vault.enrich(saved[p],input)).answer,literal);
  for(const order of [active,[...active].reverse(),['mistral','google','groq']]){
    for(const [outcomes,expected] of [[[],1],[[429],2],[[429,'bad'],3],[[403,401,404],3],
      [['lost'],1],[[429,'lost'],2],[[{duration:null,mode:null}],1]]){
      calls=[];results=outcomes.slice();
      const row=await vault.enrich(order.map(p=>saved[p]),input);
      assert.deepEqual(calls,order.slice(0,expected));
      assert.deepEqual(row.attempts.map(a=>a.provider),calls);
      if(outcomes.length===3||outcomes.includes('lost'))assert.equal(row.answer,null);
      else assert.deepEqual(row.answer,typeof outcomes[0]==='object'?outcomes[0]:literal);
    }
  }
  assert.equal(list,3);
  assert.equal(Object.keys(integrations).length,5);
});

test('Los filtros de proveedor y modelo instalables coinciden con el registro. El cursor jamás transporta la clave',async()=>{
  const {readFileSync}=await import('node:fs');
  const sql=readFileSync(new URL('../../db/certificacion/supabase/migrations/20261229214053_studiamatch_calidad.sql',import.meta.url),'utf8');
  for(const [provider,spec] of Object.entries(integrations)){
    assert(sql.includes((provider==='cloudflare'?"item->>'provider'='cloudflare'":"WHEN '"+provider+"' THEN")));
    assert(sql.includes("item->>'model' ~ '"+spec.family.source+"'"));
  }
  const key='sk-'+randomBytes(24).toString('hex');
  let pages=0;
  const vault=custody(randomBytes(32),providers({CERT_OPENAI_ENABLED:'1'},async url=>{
    assert(!url.includes(key));pages++;
    return Response.json({data:[{id:key}],last_id:key,has_more:true});
  }));
  await assert.rejects(vault.catalog('openai',key));
  assert.equal(pages,1);
});

test('Groq permite elegir Llama del catálogo sin confundirlo con el alias OSS ni confiar en su JSON',async()=>{
  const models=['llama-3.3-70b-versatile','llama-3.1-8b-instant'];
  let response=literal;
  const vault=custody(randomBytes(32),providers({CERT_GROQ_ENABLED:'1'},async(url,options)=>{
    if(options.method==='GET')return Response.json({data:[...models,'openai/llama-3.3-70b-versatile',
      'gpt-oss-120b','whisper-large-v3'].map(id=>({id}))});
    const request=JSON.parse(options.body);
    assert(models.includes(request.model));
    assert.equal(request.response_format.type,'json_object');
    assert(!request.reasoning_effort);
    return Response.json({model:request.model,choices:[{finish_reason:'stop',message:{role:'assistant',
      content:JSON.stringify(response)}}]});
  }));
  const entries=await vault.catalog('groq','gsk_'+randomBytes(20).toString('hex'));
  assert.deepEqual(entries.map(x=>x.model),models);
  for(const entry of entries)assert.deepEqual((await vault.enrich(entry,input)).answer,literal);
  response={...literal,duration:'40 horas'};
  assert.equal((await vault.enrich(entries[0],input)).attempts[0].result,'unusable');
});

test('020 · ejecución FG2, tercer proveedor con literal de título o descripción y FG3 sin consulta',async()=>{
  const {single}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  const {project}=await import('../../scripts/certificacion/services/https.mjs');
  for(const field of ['name','description']){
    const {calls,chain,enrich}=setup([429,429]);
    const rule={url,slug:'datos',edition:'1',institution:'ensayo',category_name:'Datos',authority:'Banco',zone:'America/Lima',topic:'Datos'};
    const course={'@type':'Course',url,about:'Datos',startDate:'2030-01-01',name:'Curso',courseMode:'Virtual',[field]:'Taller de 4 horas'};
    const read=async()=>Object.defineProperty(Response.json(course),'url',{value:url});
    let data,replay;
    const db={project,enrich,async step(op,a){
      if(op==='take')return {job:'j',url,origin:new URL(url).origin,spacing:10,rule,profile:{institution_id:'ensayo'},
        ...a.station==='FG2'?{engine:chain,enginePin:'a'.repeat(64)}:{replay}};
      data=a.data;
      return {job:a.job,state:'recorded'};
    }};
    await single(db,read,'FG2','1',1);
    assert.deepEqual(calls,[0,1,2]);
    assert.equal(data.fields.duration,'4 horas');
    assert.equal(data.inference.provider,'cloudflare');
    replay={document:data.document,duration:data.fields.duration,mode:null};
    await single(db,read,'FG3','2',1);
    assert.equal(data.fields.duration,'4 horas');
    course[field]='Taller de 5 horas';
    await single(db,read,'FG3','3',1);
    assert.equal(data.fields.duration,null);
    assert.deepEqual(calls,[0,1,2]);
  }
});
