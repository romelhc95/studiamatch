import {profileCases} from './profiles.mjs';
import {directCases} from './direct.mjs';
import {Manual} from '../../../scripts/certificacion/services/manual.mjs';
import {discover,courseReader,monitorFor} from '../../../scripts/certificacion/course.mjs';
import {runStation} from '../../../scripts/certificacion/station.mjs';
import {instruction} from '../../../scripts/certificacion/services/order.mjs';
import {createHash} from 'node:crypto';
import index from './catalogo.html';
import structure from './estructura.html';
const origin='https://dmc.pe', seed=origin+'/categoria-producto/cursos',url=origin+'/producto/curso-mlops-llmops';
const institution='ensayo',pair='c'.repeat(64);
const profile={institution_id:institution,seed_urls:[seed],max_courses_per_run:1};
const ctx={profile,origin,pair,seeds:[seed]};
const rule={institution,url,slug:'curso',edition:'1',course:'00000000-0000-4000-8000-000000000001',category:'00000000-0000-4000-8000-000000000002',
  category_name:'Ensayo',topic:'MLOps y LLMOps',zone:'America/Lima',authority:'Ensayo'};
const reader=courseReader(rule);
const enc=s=>new TextEncoder().encode(s);
const listing=s=>discover(enc(s),ctx,seed);
const detail=s=>reader.normalized(enc(s),profile,url);
let count=0;
function ok(value,condition){if(!value)throw Error(condition);count++;}
async function deny(f,reason){
  try{await f();}catch(e){ok(e.message===reason,'esperado '+reason+', recibido '+e.message);return;}
  throw Error('Aceptó '+reason);
}
// Estructura reducida del ensayo. Se completan únicamente los contenedores
// observados que no forman parte del fragmento de fecha. No es una captura.
const header='<link rel="canonical" href="'+url+'"><script type="application/ld+json">'+
  '{"@graph":[{"@type":"WebPage"},{"@type":"Product"}]}</script>';
const hours='<div class="brxe-div"><div class="brxe-div"><p class="brxe-text-basic">Duración</p>'+
  '<p class="brxe-text-basic">28 horas</p></div></div>';
const extra='<div class="brxe-block card-producto"><h3>Control ajeno</h3><p>27/01/2027</p><p>92 hrs</p></div>';
const prices=[2,1].map(n=>'<p><span class="woocommerce-Price-amount amount">'+
  '<span class="woocommerce-Price-currencySymbol">S/</span> '+n+'</span></p>').join('');
const bound=structure.replace('28 hrs</p>','28 hrs</p>'+prices).replace('<main>',header+'<main><h1 class="brxe-heading">MLOps LLMOps</h1>'+extra)
  .replaceAll('box-producto">','box-producto">'+hours);
const body=bound.replace('ver-mas','sin-vinculo');
const add=(page,s)=>page.replace('</main>',s+'</main>');
function authorize(order){
  const since=Date.now(),raw=JSON.stringify({kind:'run',order,since,until:since+60000,rule});
  return instruction({CERT_ORDER_SHA256:createHash('sha256').update(raw).digest('hex'),CERT_ORIGIN:origin,
    CERT_PAIR:pair,CERT_INSTITUTION:institution},raw,'run');
}
export default {async test(_ctrl,_env,execution){
  await directCases(ok,deny,rule);
  await profileCases(ok,deny,rule,index,bound);
  ok(JSON.stringify(await listing(index))===JSON.stringify([url]),'índice');
  await deny(()=>detail(body),'DMC_EDITION_LINK');

  const other=index.slice(index.indexOf('<li '),index.indexOf('</li>')+5).replace(url,origin+'/otra');
  ok((await listing(index.replace('<li ',other.repeat(9)+'<li ')))[0]===url,'décimo');
  await deny(()=>listing(index.replace(url,url+'/')),'DMC_LINK');
  await deny(()=>listing(index.replace(url,'https://otro.invalid/producto/curso-mlops-llmops')),'DMC_LINK');
  await deny(()=>listing(index+index),'DMC_FORMAT');
  await deny(()=>listing(index.replace('</ul>',other.replace(origin+'/otra',url)+'</ul>')),'DMC_LINK');
  await deny(()=>listing(index.replace('LLMOps','otro')),'DMC_TITLE');
  await deny(()=>listing(index.replace('CollectionPage','Product')),'DMC_FORMAT');
  await deny(()=>listing('<link rel="canonical" href="'+seed+'/">'+index),'DMC_CANONICAL');
  await deny(()=>listing('<template>'+index+'</template>'),'DMC_FORMAT');
  await deny(()=>listing('<script>'+index.replace(/<script.*<\/script>/,'')+'</script>'),'DMC_FORMAT');
  await deny(()=>detail(bound.replace('href="'+url+'">Enlace','href="'+url+'/">Enlace')),'DMC_EDITION_LINK');
  await deny(()=>detail(bound.replace('7 de enero, 2027','7 de enero, 2028')),'DMC_MAIN');
  await deny(()=>detail(bound.replaceAll(', 2027','')),'DMC_MAIN');
  await deny(()=>detail(bound.replace('programa</p>', 'programa</p><span></span>')),'DMC_MAIN');
  await deny(()=>detail(bound.replace('programa</p>', 'programa</p></div><div class="brxe-div">')),'DMC_MAIN');
  await deny(()=>detail(bound.replace(url,url+'/')),'DMC_CANONICAL');
  await deny(()=>detail(bound.replace('WebPage','Product')),'DMC_FORMAT');
  await deny(()=>detail(bound.replace('07/01/2027','08/01/2027')),'DMC_DATE');
  await deny(()=>detail(bound.replaceAll('2027</p>','2028</p>').replace('07/01/2028','07/01/2027')),'DMC_DATE');
  await deny(()=>detail(bound.replaceAll('7 de enero','31 de febrero').replace('07/01','31/02')),'DMC_DATE');
  await deny(()=>detail(bound.replace('28 hrs','92 hrs')),'DMC_HOURS');
  await deny(()=>detail(bound.replace('07/01/2027','')),'DMC_EDITION');
  await deny(()=>detail(bound.replace('07/01/2027','07/01/2027</p><p>07/01/2028')),'DMC_EDITION');
  await deny(()=>detail(add(bound,'<div class="brxe-block card-producto"><a class="ver-mas" href="'+url+'">Otro</a></div>')),'DMC_EDITION_LINK');
  await deny(()=>detail(add(bound,'<h1 class="brxe-heading">MLOps LLMOps</h1>')),'DMC_TITLE');
  await deny(()=>reader.normalized(enc(bound),{...profile,institution_id:'otro'},url),'DMC_SCOPE');
  await deny(()=>discover(enc(index),ctx,seed+'/'),'DMC_SEED');
  await deny(()=>discover(enc(index),{...ctx,origin:'https://otro.invalid'},seed),'Ficha fuera del contrato');
  await deny(()=>detail(bound.replace('28 horas','92 horas')),'DMC_HOURS');
  await deny(()=>detail(bound.replace('{"@type":"Product"}','[')),'DMC_FORMAT');
  ok((await detail(bound.replace(prices,''))).start==='2027-01-07','sin importes');
  const data=reader.classified(reader.enriched(await detail(add(bound,'<script>throw Error("No ejecutar")</script>'))));
  ok(data.start==='2027-01-07' && data.name==='MLOps LLMOps' && data.duration==='28 horas' &&
     data.price_pen===null && data.price_status==='consultar' && data.description_long===null && data.mode===null,'campos');
  console.log('Estructura sintética DMC. Dos fechas completas y tarjeta vinculada, 2027-01-07, 28 horas, precio consultar.');
  const job=station=>({station,actor:'b'.repeat(64),institution,pair,job:crypto.randomUUID(),url:station==='FG1'?seed:url,
     ...(station==='FG1'?{}:{source:crypto.randomUUID()})});
  for(const st of ['FG1','FG2','FG3']){
    const o=job(st);
    ok(authorize(o).order.url===o.url,st);
    for(const addr of [o.url+'/',o.url+'?x',o.url+'#extra',origin+'/otra',o.url.replace('dmc.pe','dmc.pe.invalid')])
      await deny(()=>authorize({...o,url:addr}),'Orden fuera de alcance');
  }
  let gets=0,stored=0;
  const port={context:async()=>ctx,ready:async()=>true,engine:async()=>null,
    record:async data=>{stored++;return data;}};
  const run=(st,s,redirect=false)=>runStation(port,job(st),{discover,harvester:reader,approveRun:async()=>true,
    read:async(u,o)=>{
      gets++;ok(o.redirect==='error'&&o.credentials==='omit'&&o.method==='GET','transporte');
      const r=new Response(s,redirect?{status:301,headers:{location:seed}}:{headers:{'content-type':'text/html'}});
      Object.defineProperty(r,'url',{value:u});return r;
    }});
  await deny(()=>run('FG1','',true),'Ejecución FG no acreditada');
  ok(gets===1&&stored===0,'301');
  ok((await run('FG1',index)).candidates[0]===url,'FG1');
  await deny(()=>run('FG2',body),'DMC_EDITION_LINK');
  ok(stored===1,'no persiste un inicio parcial');
  const hit=await run('FG2',bound);
  ok(hit.stages.length===3 && hit.fields.start===data.start && hit.fields.price_pen===null &&
     hit.raw===createHash('sha256').update(bound).digest('hex') && stored===2 && gets===4,'FG2');
  const grant={id:rule.course,edition:rule.edition,revision:1,zone:rule.zone,url,start:hit.fields.start,
    initial:{rawHash:hit.raw,round:crypto.randomUUID(),capture:crypto.randomUUID()}};
  grant.decision={approval:crypto.randomUUID(),digest:pair,round:grant.initial.round};
  const monitor=(html,target=url)=>runStation(port,{...job('FG3'),url:target,massFailure:false,approval:grant.decision.approval},
    {verify:monitorFor(grant),approveRun:async()=>true,read:async u=>Object.defineProperty(new Response(html),'url',{value:u})});
  const vectors={
    equivalent:bound.replace('<main>','<main class="otro"><!-- ejemplo --><script nonce="variable">throw 0</script>'),
    product:bound.replace('"@type":"Product"','"@type":"Product","sku":"otro"'),
    offer:bound.replace('S/</span> 2','S/</span> 3'),
    structured:bound.replace('"@type":"Product"','"@type":"Product","offers":{"price":5}'),
    title:bound.replace('MLOps LLMOps</h1>','MLOps LLMOps II</h1>'),
    mode:bound.replace('</h1>','</h1><p>Modalidad presencial</p>'),
    date:bound.replaceAll('7 de enero','8 de enero').replace('07/01/2027','08/01/2027'),
    hours:bound.replaceAll('28 horas','30 horas').replace('28 hrs','30 hrs'),
    ambiguous:bound.replace('07/01/2027','07/01/2027</p><p>07/01/2027'),
    wrongUrl:bound.replace('rel="canonical" href="'+url,'rel="canonical" href="'+url+'/')
  };
  ok(hit.dmc.version==='dmc-v1' && !('dmc' in hit.fields),'prueba privada de origen');
  const samples={initial:hit};
  for(const [name,html] of Object.entries(vectors)){
    const obs=await monitor(html);
    samples[name]=obs;
    ok(obs.raw!==hit.raw && obs.matched===false,'no aprobar en cliente');
    if(['ambiguous','wrongUrl'].includes(name))ok(!obs.dmc,'incompleta '+name);
    else ok(obs.dmc && (JSON.stringify(obs.dmc)===JSON.stringify(hit.dmc))===(name==='equivalent'),name);
  }
  const foreign=await monitor(bound,url+'/');
  ok(!foreign.dmc && !foreign.matched,'URL distinta');
  console.log('FG3 DMC v1. Bytes diferentes, una equivalencia y nueve cierres. PG decide el resultado.');
  const order=job('FG2'),since=Date.now(),raw=JSON.stringify({kind:'run',order,since,until:since+60000,rule});
  const env={CERT_COMMAND:raw,CERT_ORDER_SHA256:createHash('sha256').update(raw).digest('hex'),
    CERT_PAIR:pair,CERT_ORIGIN:origin,CERT_INSTITUTION:institution};
  let calls=0;
  const report=async reason=>new Manual(execution,{...env,CERT_FLOW:{run:s=>{
    calls++;ok(s===raw,'misma orden');return {job:order.job,blocked:reason};
  }}}).run({instanceId:order.job},{do:(n,options,cb)=>{ok(options.retries.limit===0,'sin reenvío');return cb({attempt:1});}});
  const reply=await report('DMC_EDITION_LINK');
  ok(reply.state==='BLOCKED'&& reply.reason==='DMC_EDITION_LINK'&& calls===1,'motivo privado');
  ok((await report('texto ajeno')).state==='UNCONFIRMED','sin texto libre');
  const u='https://otro.invalid/ficha';
  const c={'@type':'Course',url:u,name:'Curso',about:'Prueba',startDate:'2028-01-01'};
  const markup=o=>enc('<script type="application/ld+json">'+JSON.stringify(o)+'</script>');
  ok(discover(markup({'@type':'ItemList',itemListElement:[c]}),{origin:new URL(u).origin,profile})[0]===u,'ItemList');
  ok(courseReader({...rule,url:u,topic:c.about}).normalized(markup(c),profile,u).start===c.startDate,'Course');
  console.log('Controles '+count+'. Red aislada, puertos de estación sintéticos. Regresión JSON-LD conforme.');
}};
