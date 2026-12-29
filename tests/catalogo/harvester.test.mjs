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
const completed=data=>Response.json({status:'completed',output:[{type:'message',role:'assistant',status:'completed',
  content:[{type:'output_text',text:JSON.stringify(data)}]}]});
function setup(reply=()=>completed(answer),run=()=>({response:answer}),timeout){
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
  for(const config of [a,b,a])assert.deepEqual(await vault.enrich(config,input),answer);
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
    for(const config of [a,b])await assert.rejects(vault.enrich(config,input),/privada/);
    assert.deepEqual(calls.map(c=>c[0]),['openai','cloudflare']);
  }
  for(const reply of [()=>Response.json({status:'incomplete'}),()=>new Response(null,{status:429}),
      ()=>Response.json({text:'a'.repeat(32769)}),()=>{throw Error(secret);}]){
    const {vault,a,calls}=setup(reply);
    await assert.rejects(vault.enrich(a,input),e=>!e.message.includes(secret));
    assert.equal(calls.length,1);
  }
});

test('Espera de ambos proveedores termina con un intento, nunca hay fallback',async()=>{
  const wait=()=>new Promise(()=>{});
  const {vault,a,b,calls}=setup(wait,wait,15);
  for(const config of [a,b])await assert.rejects(vault.enrich(config,input),/privada/);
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
  assert.deepEqual(actual.inference,{used:true,provider:'openai',model:openai,duration:true,mode:false});
  assert.equal(calls.length,1);
});

test('Panel fija modelos y campos por operación y nunca devuelve clave, sobre ni respuesta privada',async()=>{
  const {vault,a}=setup();
  const controls={flows:[{station:'FG2',configured:true,provider:'cloudflare',model:cloudflare}],members:[],audit:[],pending:[]};
  const html=status=>settingsPage({controls,csrf:'control',status},String,(action,label)=>action+label);
  assert.equal(html().match(/name="key"/g).length,1);
  const [openForm,cloudForm]=html().match(/<label>Modelo de [^<]+<select name="model" required>[^]*?<\/select><\/label>/g);
  assert(openForm.includes('OpenAI') && openForm.includes(openai) && openForm.includes(nano) && !openForm.includes(cloudflare));
  assert(cloudForm.includes('Workers AI') && cloudForm.includes(modelId) && cloudForm.includes('@cf/meta/'+small) && !cloudForm.includes(openai));
  assert.equal(html().match(/ selected/g).length,1);
  assert(cloudForm.includes('value="'+cloudflare+'" selected'));
  assert(!openForm.includes(' selected') && openForm.includes('<option value="">'));
  const saved=[];
  async function submit(provider,model,key,capabilities=vault,reason='Prueba acotada'){
    const move='control:'+provider;
    const form=new URLSearchParams({move,view:'control',reason,...(key?{key}:{})});
    if(model!==undefined)for(const item of [model].flat())form.append('model',item);
    return (await controlPage({form,previous:{controls}},async (op,args)=>{
      if(op==='manage')return controls;
      assert.equal(op,'settings');
      saved.push(args);return {committed:true,event:'registrado'};
    },capabilities)).view;
  }
  assert(controlFields('control:openai').includes('key'));
  assert(!controlFields('control:cloudflare').includes('key'));
  for(const model of [undefined,'','otro',cloudflare,[openai,nano]])
    assert.equal((await submit('openai',model,secret)).status,'unknown');
  for(const model of [undefined,'',modelId,nano,[small,small]])
    assert.equal((await submit('cloudflare',model)).status,'unknown');
  assert.equal((await submit('rules',nano)).status,'unknown');
  assert.equal((await submit('cloudflare',small,secret)).status,'unknown');
  assert.equal((await submit('openai',nano,secret,vault,secret)).status,'unknown');
  assert.equal((await submit('openai',nano,secret,{})).status,'unavailable');
  assert.equal((await submit('openai',nano,secret,{seal:()=>a})).status,'unavailable');
  assert.equal(saved.length,0);
  for(const [provider,model] of [['openai',openai],['openai',nano],['cloudflare',cloudflare],['cloudflare',small],['rules']]){
    const view=await submit(provider,model,provider==='openai'?secret:null);
    assert.equal(view.status,'ok');
    assert.equal(saved.at(-1).sealed?.model,model);
    assert(!JSON.stringify(view).includes(secret) && !html(view.status).includes(secret));
  }
  assert.deepEqual(saved.map(s=>s.sealed?.provider),['openai','openai','cloudflare','cloudflare',undefined]);
  assert(!JSON.stringify(saved).includes(secret) && !html().includes(a.cipher));
});

test('El modelo alternativo se transmite sin cambiar proveedor ni recompilar',async()=>{
  const {vault,calls}=setup();
  for(const args of [['openai',nano,secret],['cloudflare',small]]){
    const sealed=vault.seal(...args);
    assert.equal(sealed.model,args[1]);
    assert.deepEqual(await vault.enrich(sealed,input),answer);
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
  const {vault,calls}=setup(()=>completed(literal),()=>({response:literal}));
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
    assert.deepEqual(row.inference,{used:true,provider:selected.provider,model:selected.model,duration:true,mode:false});
    assert(!JSON.stringify(row).includes(secret));
  }
  assert.deepEqual(calls.map(c=>c[0]),['openai','cloudflare']);
  const expected={description:'4 horas',missing:['duration']};
  assert.deepEqual(JSON.parse(JSON.parse(calls[0][2].body).input),expected);
  assert.deepEqual(JSON.parse(calls[1][2].messages[1].content),expected);
});
