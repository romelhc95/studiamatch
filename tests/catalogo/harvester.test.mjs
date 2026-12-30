import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomBytes,randomUUID} from 'node:crypto';
import {controlFields,controlPage,settingsPage} from '../../admin/cloudflare/management.mjs';
import {custody} from '../../scripts/certificacion/custody.mjs';
import {evidence} from '../../scripts/certificacion/extraction.mjs';
import {providers} from '../../scripts/certificacion/providers.mjs';
import {runStation} from '../../scripts/certificacion/station.mjs';

const openai='gpt-4.1-mini',nano='gpt-4.1-nano';
const cloudflare='llama-3.3-70b-instruct-fp8-fast',small='llama-3.1-8b-instruct';
const modelId='@cf/meta/'+cloudflare;
const secret=randomBytes(32).toString('hex');
const fields={name:'Texto privado de control',price_pen:123,start:'2099-07-25',mode:null,duration:null,
  description_long:'Texto previo. Duración de 14 horas. Modalidad online en vivo.'};
const input=evidence(fields);
const answer={duration:'14 horas',mode:'online en vivo'};
const env={CERT_OPENAI_ENABLED:'1',CERT_WORKERS_AI_ENABLED:'1'};
const completed=(data,model=openai)=>Response.json({model,status:'completed',output:[{type:'message',role:'assistant',status:'completed',
  content:[{type:'output_text',text:JSON.stringify(data)}]}]});
function setup(reply=(_,opts)=>completed(answer,JSON.parse(opts.body).model),run=()=>({response:answer}),timeout){
  const calls=[];
  const engines=providers({...env,AI:{run(...args){calls.push(['cloudflare',...args]);return run(...args);}}},
    (...args)=>{calls.push(['openai',...args]);return reply(...args);});
  const vault=custody(randomBytes(32),engines,timeout);
  const a=vault.seal('openai',openai,secret),b=vault.seal('cloudflare',cloudflare);
  return {vault,calls,a,b};
}

test('Selección única y modelos efectivos. El mismo contrato cambia en ambos sentidos',async()=>{
  const {vault,calls,a,b}=setup();
  assert(!JSON.stringify(a).includes(secret));
  assert.deepEqual(b,{provider:'cloudflare',model:cloudflare});
  for(const config of [a,b,a])assert.deepEqual((await vault.enrich(config,input)).answer,answer);
  assert.deepEqual(calls.map(c=>c[0]),['openai','cloudflare','openai']);
  const [,url,options]=calls[0],body=JSON.parse(options.body);
  assert(url==='https://api.openai.com/v1/responses' && options.method==='POST' && options.redirect==='error');
  assert(options.headers.Authorization==='Bearer '+secret);
  assert(body.store===false && body.model===openai && body.text.format.strict && body.text.format.type==='json_schema');
  assert.deepEqual(JSON.parse(body.input),input);
  assert.equal(calls[1][1],modelId);
  assert.deepEqual(JSON.parse(calls[1][2].messages[1].content),input);
  assert.deepEqual(calls[1][2].response_format.json_schema,body.text.format.schema);
  assert.equal(body.text.format.schema.additionalProperties,false);
  assert.deepEqual(body.text.format.schema.required,['duration','mode']);
  for(const str of [options.body,JSON.stringify(calls[1])]){
    assert(!str.includes(secret) && !str.includes(a.cipher) && !str.includes(fields.name) && !str.includes('Texto previo'));
  }
});

test('Sin despliegue, sin enlace, combinación ajena, secreto innecesario o sobre alterado',async()=>{
  const {vault,calls,a,b}=setup();
  assert.equal(providers({AI:{run(){}}}).size,0);
  assert(!providers(env).has('cloudflare'));
  for(const args of [['cloudflare',openai],['cloudflare',cloudflare,secret],['openai',cloudflare,secret],['openai',openai]])
    assert.throws(()=>vault.seal(...args));
  const noMaster=custody(null,providers({...env,AI:{run(){}}}));
  assert.deepEqual(noMaster.seal('cloudflare',cloudflare),b);
  assert.throws(()=>noMaster.seal('openai',openai,secret));
  for(const invalid of [{...a,model:nano},{...a,model:undefined},{...b,model:'otro'},{...a,model:cloudflare},{...a,cipher:a.cipher+'aa'},{...a,provider:b.provider,model:b.model},{...b,key:''}])
    await assert.rejects(vault.enrich(invalid,input));
  await assert.rejects(vault.enrich(b,{...input,account:'otro'}));
  assert.equal(calls.length,0);
});

test('Respuestas incompletas, ajenas, no literales o con campos extra detienen sin sustitución',async()=>{
  for(const bad of [{...answer,duration:'4 horas'},{...answer,price_pen:0},{...answer,start:'2099-01-01'},
      {duration:answer.duration},{...answer,mode:'presencial'},null]){
    const {vault,a,b,calls}=setup(()=>completed(bad),()=>({response:bad}));
    for(const config of [a,b])assert.equal((await vault.enrich(config,input)).attempts[0].result,'unusable');
    assert.deepEqual(calls.map(c=>c[0]),['openai','cloudflare']);
  }
  for(const reply of [()=>Response.json({status:'incomplete'}),()=>new Response(null,{status:429}),
      ()=>Response.json({text:'a'.repeat(32769)}),()=>{throw Error(secret);}]){
    const {vault,a,calls}=setup(reply);
    const result=await vault.enrich(a,input);
    assert.equal(result.answer,null);
    assert(!JSON.stringify(result).includes(secret));
    assert.equal(calls.length,1);
  }
});

test('Espera de ambos proveedores termina con un intento, nunca hay fallback',async()=>{
  const wait=()=>new Promise(()=>{});
  const {vault,a,b,calls}=setup(wait,wait,15);
  for(const config of [a,b])assert.equal((await vault.enrich(config,input)).attempts[0].result,'uncertain');
  assert.deepEqual(calls.map(c=>c[0]),['openai','cloudflare']);
  assert(calls[0][2].signal.aborted);
});

test('FG2 conserva campos ciertos y no transmite ante evidencia insuficiente, ambigua o inexistente',async()=>{
  const {vault,a,calls}=setup(()=>completed({...answer,mode:null}));
  const order={institution:'institución',station:'FG2',job:randomUUID(),actor:'a'.repeat(64),
    pair:'b'.repeat(64),source:randomUUID(),url:'https://ensayo.invalid/curso'};
  const run=(values,config=a)=>runStation({
    context:()=>({origin:new URL(order.url).origin,pair:order.pair}),ready:()=>true,engine:()=>config,record:q=>q
  },order,{read:url=>Object.defineProperty(new Response('ensayo'),'url',{value:url}),approveRun:()=>true,
    harvester:{normalized:()=>({...fields,...values}),enriched:v=>v,classified:v=>v},enrich:vault.enrich});
  for(const description_long of [null,'','Curso sin detalles','1 hora o 14 horas','1,5 horas','No presencial','1 a 5 horas']){
    const row=await run({description_long});
    assert(!row.inference?.used);
  }
  await run(answer);
  await run({},null);
  for(const description_long of ['14 horas prueba@ejemplo.invalid','14 horas <script>','14 horas https://ajeno.invalid'])
    await assert.rejects(run({description_long}));
  assert.equal(calls.length,0);
  const actual=await run({mode:'presencial'});
  assert.deepEqual(actual.fields,{...fields,mode:'presencial',duration:'14 horas'});
  assert.deepEqual(actual.inference,{used:true,provider:'openai',model:openai,duration:true,mode:false,
    attempts:[{provider:'openai',model:openai,result:'confirmed'}]});
  assert.equal(calls.length,1);
});

test('Panel fija modelos por consulta privada, separa claves, caduca y no devuelve sobres',async()=>{
  const cloud={provider:'cloudflare',model:cloudflare};
  const controls={flows:[{station:'FG2',generation:'1',configured:true,chain:[cloud]}],members:[],audit:[],pending:[]};
  const html=view=>settingsPage({...view,csrf:'control'},String,(action,label)=>action+label);
  const empty=html({controls});
  assert(!empty.includes('name="key"'));
  assert(!empty.includes('name="model"') && empty.includes('Selecciona proveedor'));
  const saved=[],requests=[],key='sk-'+secret,gkey='gsk_'+randomBytes(20).toString('hex');
  const vault=custody(randomBytes(32),providers({...env,CERT_GROQ_ENABLED:'1',AI:{
    run(){assert.fail();},async models(){return [modelId,'@cf/meta/'+small,'ajeno'].map(name=>({name}));}
  }},async(url,opts)=>{
    assert.equal(opts.method,'GET');assert.equal(opts.redirect,'error');
    const groq=url==='https://api.groq.com/openai/v1/models';
    assert(groq||url==='https://api.openai.com/v1/models');
    assert(opts.headers.Authorization==='Bearer '+(groq?gkey:key));
    requests.push(url);
    return Response.json({data:[...(groq?['openai/gpt-oss-20b']:[nano,openai]),'ajeno'].map(id=>({id}))});
  }));
  const execute=async(op,args)=>{
    if(op==='manage')return controls;
    assert.equal(op,'settings');saved.push(args);return {committed:true,event:'registrado'};
  };
  const send=(move,previous,fields={},api=vault)=>{
    const form=new URLSearchParams({move:'control:'+move,view:'control'});
    for(const [name,value] of Object.entries(fields))for(const item of [value].flat())form.append(name,item);
    return controlPage({form,previous},execute,api);
  };
  const reason='Prueba acotada';
  const opened=(await send('open',null)).state;
  async function select(provider){
    const directory=async()=>({source:'index',enabled:['groq','openai','cloudflare'],
      entries:['groq','openai','cloudflare-workers-ai'].map(id=>({id,name:id}))});
    const listed=await send('directory',opened,{slot:0},{directory});
    const state=(await send('select:0',listed.state,{provider})).state;
    assert.equal(state.selected.provider,provider);
    return state;
  }
  assert(controlFields('control:catalog:openai').includes('key'));
  assert(!controlFields('control:catalog:cloudflare').includes('key'));
  assert.deepEqual(controlFields('control:put:groq'),['view','move','model','reason']);
  for(const [provider,values] of [['openai',{key:gkey}],['groq',{key}],['cloudflare',{key}],['openai',{}]]){
    const rejected=await send('catalog:'+provider,await select(provider),values);
    assert.equal(rejected.view.status,'unavailable');
    assert(!html(rejected.view).includes('name="model"'));
  }
  assert.equal(requests.length,0);
  assert.equal((await send('catalog:openai',await select('openai'),{key},{})).view.status,'unavailable');
  for(const [provider,values,aliases] of [['openai',{key},[nano,openai]],['cloudflare',{},[cloudflare,small]],['groq',{key:gkey},['gpt-oss-20b']]]){
    const {state,view}=await send('catalog:'+provider,await select(provider),values);
    assert.deepEqual(view.offer,{provider,aliases,slot:0});
    const markup=html(view);
    assert(markup.includes('name="model"')&&!markup.includes('ajeno'));
    assert(!markup.includes(' selected') && !markup.includes('name="key"'));
    assert(markup.includes('Selecciona modelo') && markup.includes('Guardar'));
    for(const alias of aliases)assert(markup.includes('value="'+alias+'"'));
    assert(!JSON.stringify(state).includes(secret)&&!JSON.stringify(state).includes(gkey));
    assert(!/cipher|gsk_|sk-/.test(JSON.stringify(view)+markup));
    const put='put:'+provider, model=aliases[0],before=saved.length;
    for(const invalid of [{reason},{reason,model:''},{reason,model:modelId},{reason,model:[model,model]},
      {reason,model:'otro'},{reason,model,key},{reason:key,model},{reason:'',model}]){
      assert.equal((await send(put,state,invalid)).view.status,'unknown');
    }
    const other=provider==='openai'?'cloudflare':'openai';
    assert.equal((await send('put:'+other,state,{reason,model})).view.status,'unknown');
    assert.equal((await send(put,{...state,choice:{...state.choice,until:0}},{reason,model})).view.status,'unknown');
    assert.equal(saved.length,before);
    for(const model of aliases){
      const result=await send(put,state,{reason,model});
      assert.equal(result.view.status,'ok');
      assert.equal(saved.at(-1).sealed.model,model);
      assert.equal(saved.at(-1).sealed.provider,provider);
      assert(!result.state.choice && !result.view.offer);
    }
  }
  assert.equal((await send('rules',opened,{reason,model:nano})).view.status,'unknown');
  assert.equal((await send('rules',opened,{reason})).view.status,'ok');
  assert.equal(saved.at(-1).change,'rules');
  assert(!JSON.stringify(saved).includes(secret) && !JSON.stringify(saved).includes(gkey));
  assert.equal(requests.length,2);
});

test('El modelo alternativo se transmite sin cambiar proveedor ni recompilar',async()=>{
  const {vault,calls}=setup();
  for(const args of [['openai',nano,secret],['cloudflare',small]]){
    const sealed=vault.seal(...args);
    assert.equal(sealed.model,args[1]);
    assert.deepEqual((await vault.enrich(sealed,input)).answer,answer);
  }
  assert.equal(calls.length,2);
  assert.equal(JSON.parse(calls[0][2].body).model,nano);
  assert.equal(calls[1][1],'@cf/meta/'+small);
  assert(!JSON.stringify(calls[1]).includes(secret));
});

test('Modelo no disponible o respuesta de otro modelo detiene FG2 antes de registrar',async()=>{
  const order={institution:'ensayo',station:'FG2',job:randomUUID(),actor:'a'.repeat(64),
    pair:'b'.repeat(64),source:randomUUID(),url:'https://ensayo.invalid/ficha'};
  for(const unavailable of [true,false]){
    const {vault,calls}=setup(async()=>{
      if(unavailable)return new Response(null,{status:404});
      return Response.json({...await completed(answer).json(),model:openai});
    },()=>{
      if(unavailable)throw Error('no disponible');
      return {model:modelId,response:answer};
    });
    let receipts=0;
    for(const config of [vault.seal('openai',nano,secret),vault.seal('cloudflare',small)]){
      await assert.rejects(runStation({context:()=>({origin:new URL(order.url).origin,pair:order.pair}),
        ready:()=>true,engine:()=>config,record:q=>{receipts++;return q;}},{...order,job:randomUUID()},
        {read:url=>Object.defineProperty(new Response('ensayo'),'url',{value:url}),approveRun:()=>true,
          harvester:{normalized:()=>({...fields}),enriched:v=>v,classified:v=>v},enrich:vault.enrich}),/privada/);
    }
    assert.equal(receipts,0);
    assert.deepEqual(calls.map(row=>row[0]),['openai','cloudflare']);
  }
});

test('011 el perfil respeta el selector de custodia y solo transmite el literal permitido',async()=>{
  const literal={duration:'4 horas',mode:null};
  const {vault,calls}=setup(()=>completed(literal,nano),()=>({response:literal}));
  const recipe='perfil de ensayo',url='https://ensayo.invalid/ficha';
  for(const selected of [vault.seal('openai',nano,secret),vault.seal('cloudflare',small)]){
    let ready=0,records=0;
    const row=await runStation({context:()=>({origin:new URL(url).origin,pair:'a'.repeat(64)}),
      engine:()=>selected,ready:()=>++ready<=2,record:q=>{records++;return q;}},
      {station:'FG2',job:randomUUID(),source:randomUUID(),institution:'ensayo',url,pair:'a'.repeat(64),
        actor:'b'.repeat(64),extractor:createHash('sha256').update(recipe).digest('hex')},
      {read:()=>Object.defineProperty(new Response('ensayo'),'url',{value:url}),approveRun:()=>true,
        harvester:{recipe,normalized:()=>({signals:{summary:'Taller de 4 horas',duration:'absent',mode:'valid'}}),
          enriched:()=>({description_long:'Taller de 4 horas · Viernes de 18:00 a 20:00',mode:'Virtual',duration:null}),
          classified:v=>v},enrich:vault.enrich});
    assert.equal(records,1);
    assert.equal(ready,2);
    assert.equal(row.fields.duration,literal.duration);
    assert.equal(row.fields.mode,'Virtual');
    assert.deepEqual(row.inference,{used:true,provider:selected.provider,model:selected.model,duration:true,mode:false,
      attempts:[{provider:selected.provider,model:selected.model,result:'confirmed'}]});
    assert(!JSON.stringify(row).includes(secret));
  }
  assert.deepEqual(calls.map(c=>c[0]),['openai','cloudflare']);
  const expected={description:'4 horas',missing:['duration']};
  assert.deepEqual(JSON.parse(JSON.parse(calls[0][2].body).input),expected);
  assert.deepEqual(JSON.parse(calls[1][2].messages[1].content),expected);
});
