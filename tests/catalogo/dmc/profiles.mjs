import vectors from '../../pg17/profiles011.json';
import {dmc} from '../../../scripts/certificacion/dmc.mjs';
import {courseReader,discover,extractorPin} from '../../../scripts/certificacion/course.mjs';
import {instruction} from '../../../scripts/certificacion/services/order.mjs';
import {runStation} from '../../../scripts/certificacion/station.mjs';
import facts from '../../../scripts/certificacion/profiles/facts-es.json';
import faq from '../../../scripts/certificacion/profiles/course-faq.json';
import fourth from './cuarta.json';
import one from './utec.html';
import two from './datapath.html';
import four from './cuarta.html';
import {createHash} from 'node:crypto';

export async function profileCases(ok,deny,base,index,product){
  const institutions=["1c6e63e0-8869-be0d-263e-63211233fe61", "57acb38a-4321-f3ce-4cd4-465765f224ab", "a4828bf7-a548-cae4-b351-2bbfdab2cf03"];
  let n=0;
  for(const [type,format,config,body,start,mode,duration] of [
    ['traditional_ssr','facts',facts,one,'2027-02-15','Online en vivo','94 horas lectivas'],
    ['spa_js_heavy','course-faq',faq,two,'2027-01-16','Online en vivo','10 semanas'],
    ['ecommerce','product-v1',null,product,'2027-01-07',null,'28 horas'],
    ['traditional_ssr','facts',fourth,four,'2028-06-09','Virtual','6 semanas']
  ]){
    const canonical=html=>/rel="canonical" href="([^"]+)"/.exec(html)[1];
    const shop=type==='ecommerce',url=shop?base.url:canonical(body);
    const seed=shop?dmc.index:url;
    const who=institutions[n]??base.institution;
    const rule={...base,institution:who,url,reader:{type,format,config}};
    if(format==='facts')rule.topic=body===one?'Programa en Python':'Gráficos para proyectos';
    if(format==='course-faq')rule.topic=faq.term;
    rule.edition=String(n+1);
    rule.course=base.course.slice(0,-1)+String(n+1);
    rule.slug='ensayo-'+n;
    const origin=new URL(url).origin;
    const profile={seed_urls:[seed],site_type:type,max_courses_per_run:1,institution_id:who};
    const ctx={profile,origin,pair:'a'.repeat(64),seeds:[seed]};
    const port={context:async()=>ctx,engine:async()=>null,ready:async()=>true,
      record:async q=>q.issue?{job:q.job,blocked:q.issue,status:q.status}:q};
    const run=async(station,html,change={},enrich)=>{
      const order={institution:who,station,actor:'1'.repeat(64),job:crypto.randomUUID(),
        pair:ctx.pair,url:station==='FG1'?seed:url,extractor:extractorPin(rule),...change};
      if(station==='FG2')order.source=crypto.randomUUID();
      const since=Date.now(),raw=JSON.stringify({kind:'run',order,rule,since,until:since+50000});
      const item=instruction({CERT_INSTITUTION:who,CERT_PAIR:ctx.pair,CERT_ORIGIN:origin,
        CERT_ORDER_SHA256:createHash('sha256').update(raw).digest('hex')},raw,'run');
      return runStation(port,item.order,{enrich,approveRun:async()=>true,harvester:courseReader(item.rule),
        discover:(bytes,c,u)=>discover(bytes,c,u,item.rule),
        read:async u=>Object.defineProperty(new Response(html),'url',{value:u})});
    };
    ok((await run('FG1',shop?index:body)).candidate===url,'perfil y descubrimiento');
    const capture=await run('FG2',body);
    const f=capture.fields;
    ok(f?.start===start && f.mode===mode && f.duration===duration && f.price_pen===null &&
      f.price_status==='consultar' && capture.extractor===extractorPin(rule),'FG2 '+format+': '+capture.blocked);
    if(n<3){
      // La misma salida de las tres etapas alimenta el ensayo PG17.
      const sample=await run('FG2',body.replaceAll('2027','2099'));
      const {raw,recipe,outputs,extractor,dmc:proof}=sample;
      const data={raw,recipe,outputs,extractor,...proof && {dmc:proof}};
      ok(JSON.stringify(data)===JSON.stringify(vectors[n]),'Contrato PG17 '+format);
    }
    n++;
    await deny(()=>run('FG2',body,{extractor:ctx.pair}),'Orden fuera de alcance');
    if(body===one){
      ok((await run('FG2',body.replace('<h1>Programa','<h1>Otro programa'))).blocked==='identity','identidad');
      ok((await run('FG2',body.replace('Inicio:','Inic&#105;o:'))).fields.start===start,'inicio codificado');
      ok((await run('FG2',body.replace('Online','Onl&#105;ne'))).fields.mode===mode,'modalidad codificada');
      ok(f.description_long.includes('Sesión presencial: 22 de mayo de 2027') && f.description_long.includes('7:30 p. m.'),'salvedad');
      ok((await run('FG2',body.replace('febrero','abril').replace('15 de','31 de'))).blocked==='date','fecha inválida');
      ok((await run('FG2',body.replace('Duración:','Inicio:'))).blocked==='date','fecha duplicada');
      ok((await run('FG2',body.replace('Sesión presencial','Otro inicio'))).blocked==='schedule','sin salvedad');
      ok((await run('FG2',body.replace('Online en vivo','Por confirmar'))).fields.mode===null,'modalidad pendiente');
      ok((await run('FG2',body.replace('Duración:','Modalidad:'))).fields.mode===null,'ambigua');
      ok((await run('FG2',body.replace('94 horas lectivas','94&#32;horas lectivas'))).fields.duration===duration,'entidad');
    }
    if(body===two)ok((await run('FG2',body.replace('30 sesiones','3&#48; sesiones'))).fields.duration===duration,'sesiones codificadas');
    if(body===two)ok((await run('FG2',body.replace('16 de enero','15 de enero'))).blocked==='date','FAQ discordante');
    if(shop){
      port.engine=async()=>({provider:'cloudflare',model:'llama-3.1-8b-instruct'});
      const result=await run('FG2',body);
      ok(result.inference===undefined && result.fields.mode===null,'producto sin resumen ni inferencia');
    }
    if(body===four){
      const empty=body.replace('6 semanas','').replace('Representación de datos de ensayo.','4 horas');
      for(const selected of [{provider:'openai',model:'gpt-4.1-nano'},{provider:'cloudflare',model:'llama-3.1-8b-instruct'}]){
        port.engine=async()=>selected;
        for(const [name,html,expected,reason] of [
          ['24h',empty,1],['12h',empty.replace('18:00 a 20:00','6:00 p. m. a 8:00 p. m.'),1],
          ['abstención',empty,1],['incorrecto',empty,1,'unusable'],['timeout',empty,1,'unconfirmed'],
          ['válido',body,0],['ausente',empty.replace('4 horas','Sin confirmar'),0,'no_literal'],
          ['ambiguo',empty.replace('4 horas','4 horas o 6 horas'),0,'no_literal'],
          ['oculto',empty.replace('4 horas','Sin confirmar<span hidden>4 horas</span>'),0,'no_literal'],
          ['duplicado',empty.replace('carga"></dd>','carga">4 horas</dd><dd class="carga">6 horas</dd>'),0,'conflict'],
          ['inválido',empty.replace('carga"></dd>','carga">Pendiente</dd>'),0,'conflict'],
          ['solo agenda',empty.replace('4 horas','Información').replace('18:00','18:15'),0,'no_literal']
        ]){
          let calls=0,request,engine;
          const r=await run('FG2',html,{},async (e,input)=>{
            calls++;request=input;engine=e;
            const result=name==='timeout'?'uncertain':name==='incorrecto'?'unusable':'confirmed';
            return {attempts:[{...e,result}],answer:reason?null:{duration:name==='abstención'?null:'4 horas',mode:null}};
          });
          ok(calls===expected && r.fields.mode==='Virtual' && r.inference?.reason===reason,name+' invocaciones');
          ok(r.fields.duration===(name==='válido'?'6 semanas':['12h','24h'].includes(name)?'4 horas':null),name+' valor');
          if(calls){
            ok(engine===selected && r.inference.model===selected.model && r.inference.provider===selected.provider &&
              request.description==='4 horas' && request.missing.join()==='duration',name+' literal exclusivo');
            ok(r.inference.used===!reason && (reason || r.inference.duration===(name!=='abstención')),name+' acuse');
          }
        }
        // Tampoco confiar en un acuse roto del enlace privado, aunque haya una sola posición.
        const attempt={...selected,result:'confirmed'},answer={duration:'4 horas',mode:null};
        for(const reply of [null,{answer},{answer,attempts:[{...attempt,model:'otro'}]},
          {answer:{...answer,duration:'14 horas'},attempts:[attempt]}]){
          let calls=0,closed=false;
          try{
            await run('FG2',empty,{},async()=>{
              calls++;
              if(!reply)throw Error('Sin acuse');
              return reply;
            });
          }catch(error){closed=error.message==='Sin acuse de extracción privada';}
          ok(closed && calls===1,'cierre sin repetir ni inventar respuesta de Custodia');
        }
        const gap=body.replace('Virtual','').replace('Representación de datos de ensayo.','Modalidad Virtual');
        let sent=[];
        const m=await run('FG2',gap,{},async(e,input)=>{
          sent.push(input);return {attempts:[{...e,result:'confirmed'}],answer:{duration:null,mode:'Virtual'}};
        });
        ok(sent.length===1 && sent[0].description==='Virtual' && sent[0].missing.join()==='mode'
          && m.fields.mode==='Virtual' && m.fields.duration==='6 semanas','modalidad independiente');
        console.log('011 '+selected.provider+' · 13 casos y 4 cierres de Custodia, literal del resumen, conflicto, abstención y fallo sin repetir');
      }
    }
  }
  console.log('011 Worker · 4 perfiles · FG1 y FG2, identidad, fecha, horario y carencias');
}
