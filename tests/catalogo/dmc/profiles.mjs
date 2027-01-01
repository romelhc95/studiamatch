import {custody} from "../../../scripts/certificacion/custody.mjs";
import {Rejected} from "../../../scripts/certificacion/providers.mjs";
import {perform} from '../../../scripts/certificacion/acciones/routine.mjs';
import vectors from '../../pg17/profiles011.json';
import {dmc} from '../../../scripts/certificacion/dmc.mjs';
import {courseReader,discover,extractorPin} from '../../../scripts/certificacion/course.mjs';
import {instruction} from '../../../scripts/certificacion/services/order.mjs';
import {runStation} from '../../../scripts/certificacion/station.mjs';
import facts from '../../../scripts/certificacion/profiles/facts-es.json';
import faq from '../../../scripts/certificacion/profiles/course-faq.json';
import fourth from './cuarta.json';
import one from './utec.html';
import agenda from './agenda.html';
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
    const observe=async(station,html,options={})=>{
      let data;
      const step=async(op,args)=>{
        if(op==='take')return {job:'demo',origin,url,rule,profile,spacing:2,...options.task};
        data=args.data;
        return {job:'demo',state:'recorded'};
      };
      await perform({step,enrich:options.enrich},station,'1',async()=>Object.defineProperty(new Response(html),'url',{value:url}));
      return data;
    };
    const baseDoc=await observe('FG2',body),sameDoc=await observe('FG3',body);
    ok(baseDoc.document && baseDoc.document===sameDoc.document && sameDoc.hash===baseDoc.hash,'019 lectura idéntica '+format);
    if(format==='course-faq'){
      const flight=(id,cut=24,change=s=>s)=>{
        const data=change('0:["$","main",null,{"detail":"$L'+id+'","again":"$'+id+'"}]\n'+
          id+':{"price":100,"slots":4,"status":"open","start":"2027-01-16","schedule":"$b"}\nb:["sábado","lunes"]\n');
        const push=s=>'<script>self.__next_f.push([1,'+JSON.stringify(s)+'])</script>';
        return body.replace('</body>','<script>(self.__next_f=self.__next_f||[]).push([0])</script>'+push(data.slice(0,cut))+push(data.slice(cut))+'</body>');
      };
      const parts=(stream,cuts=[])=>{
        const push=v=>'<script>self.__next_f.push('+JSON.stringify(v)+')</script>';
        let pos=0;
        const chunks=[...cuts,stream.length].map(end=>{
          const part=push([1,stream.slice(pos,end)]);pos=end;return part;
        });
        return body.replace('</body>',()=>'<script>const previous=1</script>'+push([0])+chunks.join('')+'</body>');
      };
      const linked=(a,b,x)=>'0:{"x":"$1","y":"$'+a+'","z":"$'+b+'"}\n1:"$'+x+'"\n'+a+':{"price":10}\n'+b+':{"price":20}\n';
      const graph=linked(2,3,2),renamed=linked('a','f','a');
      const permute=s=>s.trimEnd().split('\n').reverse().join('\n')+'\n';
      const initial=await observe('FG2',parts(graph,[9,33]));
      const compare=async(html,match)=>{
        const next=await observe('FG3',html);
        ok(initial.document&&next.document&&initial.hash!==next.hash&&
          (initial.document===next.document)===match&&Object.keys(next.fields).length===15&&
          JSON.stringify(initial.fields)===JSON.stringify(next.fields),'019 equivalencia de grafo '+match);
      };
      for(const value of [parts(graph),parts(permute(graph)),parts(renamed),parts(permute(renamed),[2,4,11,57])])
        await compare(value,true);
      for(const value of [parts(linked(3,2,2)),parts(graph,[0]),parts(graph).replace('previous=1','previous=2'),
        parts(graph).replace('self.__next_f.push([0])','(self.__next_f=self.__next_f||[]).push([0])')])
        await compare(value,false);
      const mixed=':HL["/app.css","style"]\n0:["$","$L1",null,{"price":100}]\n1:I[456,["app.js"],"default"]\n';
      const mod=await observe('FG2',parts(mixed));
      for(const flow of [mixed,mixed.replace('456','457'),mixed.replace('100','101'),mixed.replace('css','png')]){
        const next=await observe('FG3',parts(flow,[3,32,48]));
        ok(mod.document&&next.document&&mod.hash!==next.hash&&(mod.document===next.document)===(flow===mixed),'019 módulo literal');
      }
      const a1=await observe('FG2',flight('a'));
      for(const html of [flight('a',9),flight('12',71),flight('3')]){
        const r=await observe('FG3',html);
        ok(a1.document&&a1.document===r.document&&a1.terms===r.terms&&a1.hash!==r.hash&&
           JSON.stringify(a1.fields)===JSON.stringify(baseDoc.fields)&&JSON.stringify(r.fields)===JSON.stringify(a1.fields),'019 Flight equivalente');
      }
      const assigned='<script>window.course={"price":100,"enrollmentOpen":true}</script>';
      for(const inert of ['<!-- # -->','<template>#</template>','<noscript>#</noscript>',
          '<pre><code>#</code></pre>','<div inert>#</div>','<div hidden>#</div>',
          '<script type="text/plain">window.course={"price":100}</script>',
          '<script>window.ads={"price":100}</script>', '<script>window.course={"url":"https://otro.invalid","price":100}</script>']){
        const page=body.replace('</body>',inert.replace('#',assigned)+'</body>');
        const left=await observe('FG2',page),right=await observe('FG3',page.replace('price":100','price":200'));
        ok(left.document&&right.document&&left.document!==right.document&&!left.terms&&!right.terms,'021 contexto no atribuible');
      }
      const referenced=(price,open,other)=>parts('0:["$","main",null,'+
        (other?'{"more":"$2","detail":"$1"}':'{"detail":"$1","more":"$2"}')+']\n'+
        '1:{"price":"$3","enrollmentOpen":"$4"}\n2:"extra"\n3:'+price+'\n4:'+open+'\n');
      const refBase=await observe('FG2',referenced(100,true,false));
      for(const [price,open,material] of [[100,true,false],[200,true,true],[100,false,true]]){
        const next=await observe('FG3',referenced(price,open,true));
        ok(refBase.terms&&next.terms&&refBase.document!==next.document&&
           (refBase.terms!==next.terms)===material,'021 referencia Flight resuelta');
      }
      const embedded=(price,open,id)=>body.replace('</body>',
        '<script>window.course='+JSON.stringify({price,enrollmentOpen:open,buildId:id})+'</script></body>');
      const original=await observe('FG2',embedded(100,true,'a'));
      for(const [price,open,material] of [[100,true,false],[101,true,true],[100,false,true]]){
        const update=await observe('FG3',embedded(price,open,'b'));
        ok(update.document!==original.document && JSON.stringify(update.fields)===JSON.stringify(original.fields)
          && !!original.terms && (update.terms!==original.terms)===material,'021 ruido y oferta embebida DataPath');
      }
      for(const [from,to] of [['100','101'],[':4',':0'],['open','closed'],['01-16','01-17'],
          ['sábado','domingo'],['$La','$Lb'],['$a','$c'],['$a','$La'],['"again"','"other"'],['b:[','a:[']]){
        const r=await observe('FG3',flight('a',24,s=>s.replace(from,to)));
        if(['100',':4','open','01-16'].includes(from))ok(r.terms!==a1.terms,'021 oferta Flight '+from);
        ok(r.document&&r.document!==a1.document&&JSON.stringify(r.fields)===JSON.stringify(a1.fields),'019 Flight cambio '+from);
      }
      for(const wrap of [s=>s.replaceAll('<script>','<script defer>'),s=>s.replace('</main>','</main><!--').replace('</body>','--></body>'),
        s=>s.replaceAll('push([1','push([2'),s=>s.replaceAll('])</script>',']);other()</script>')]){
        const x=await observe('FG2',wrap(flight('a'))),y=await observe('FG3',wrap(flight('3')));
        ok(x.document&&x.document!==y.document,'019 Flight contexto estricto');
      }
      for(const html of [body+'\n',body.replaceAll('\n','\r\n').replace('<!doctype html>','<!DOCTYPE HTML>')]){
        const after=await observe('FG3',html);
        ok(after.hash!==baseDoc.hash && after.document===baseDoc.document &&
          JSON.stringify(after.fields)===JSON.stringify(baseDoc.fields),'019 presentación equivalente');
      }
      const spacing=body.replace('<html lang="es"><head>','<html   lang = "es"  ><head >');
      const spaced=await observe('FG3',spacing);
      ok(spaced.hash!==baseDoc.hash && spaced.document===baseDoc.document &&
        JSON.stringify(spaced.fields)===JSON.stringify(baseDoc.fields),'019 espacios sintácticos del prólogo');
      for(const material of [spacing.replace('"es"','"en"'),spacing.replace('</head>','<script>let aviso="baja"</script></head>')]){
        const changed=await observe('FG3',material);
        ok(changed.document!==baseDoc.document && JSON.stringify(changed.fields)===JSON.stringify(baseDoc.fields),'019 conserva idioma y scripts');
      }
      const stamped=stamp=>body.replace('<head>','<head><meta name="build-timestamp" content="'+stamp+'">');
      const a=await observe('FG2',stamped('2026-12-20T01:00:00Z'));
      const b=await observe('FG3',stamped('2026-12-21T01:00:00Z'));
      ok(a.document && a.hash!==b.hash && a.document===b.document,'019 metadato técnico');
      ok(a.document!==(await observe('FG3',stamped('UTC'))).document,'019 marca no acreditada');
      for(const change of ['Inscripciones cerradas','Oferta modificada','Nueva actividad los sábados']){
        const after=await observe('FG3',body.replace('</main>','<p>'+change+'</p></main>'));
        ok(after.document!==baseDoc.document && JSON.stringify(after.fields)===JSON.stringify(baseDoc.fields),'019 cambio fuera de campos');
      }
      ok((await observe('FG3',body.replace('16 de enero','17 de enero'))).issue==='evidence','019 contradicción');
      ok((await observe('FG3',body.replaceAll('16 de enero','17 de enero').replaceAll('01-16','01-17'))).fields.start==='2027-01-17','019 cambio de fecha');
    }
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
    if(body===one || body===two){
      const same=async html=>{
        ok((await run('FG1',html)).candidate===url,'descubrimiento inequívoco '+format);
        const result=await run('FG2',html);
        ok(JSON.stringify(result.fields)===JSON.stringify(f) && result.raw!==capture.raw,
          'mismos campos con huella nueva '+format);
      };
      const blocked=async (html,reason)=>{
        for(const stage of ['FG1','FG2'])ok((await run(stage,html)).blocked===reason,stage+' '+reason+' '+format);
      };
      if(body===two){
        const titleCase=body.replace('30 sesiones','30 Sesiones').replace('120 horas','120 Horas');
        await same(titleCase);
        await same(titleCase.replaceAll('10 semanas','10 SEMANAS'));
        for(const bad of [
          titleCase.replace('30 Sesiones','29 Sesiones'),
          titleCase.replace('120 Horas','120 Horas académicas y 90 Horas'),
          titleCase.replace('30 Sesiones','30 Sesiones y 30 sesiones'),
          titleCase.replace('10 semanas','11 Semanas'),
          titleCase.replace('<div>30 Sesiones','<div hidden>30 Sesiones')
        ])await blocked(bad,'schedule');
        await blocked(titleCase.replace('16 de enero','17 de enero'),'date');
      }else{
        // Estructura de editor enriquecido. Valores tipográficos de ensayo.
        const type='background-color:transparent;color:#000000;font-family:Arial,sans-serif;font-size:11pt;'+
          'font-style:normal;font-variant:normal;font-weight:400;text-decoration:none;vertical-align:baseline;white-space:pre-wrap;';
        const rich=body.replaceAll('<span>','<span style="'+type+'">');
        await same(rich);
        await same(rich.replaceAll('<span style','<span data-omit-summary style'));
        await same(rich.replace('color:#000000','color:rgb(0, 0, 0)'));
        for(const extra of ['display:none','opacity:0','visibility:hidden','font-size:0','color:transparent',
          'position:absolute','color:#000000','unknown:x'])await blocked(rich.replace(type,type+extra),'evidence');
        for(const bad of [
          rich.replace('11pt','0pt'),rich.replace('#000000','#ffffff'),
          rich.replace('<span style','<span aria-hidden="true" style'),
          rich.replace('<span style','<span class="hidden" style'),
          rich.replace('<p><span style','<p style="font-weight:bold"><span style'),
          rich.replace('&nbsp;','Otra descripción')
        ])await blocked(bad,'evidence');
        await blocked(rich.replace('22 de mayo','12 de enero'),'schedule');
        await blocked(rich.replace('Inicio:','Otro:'),'date');
        // Texto de contraste indeterminado. Nunca se usa como evidencia.
        const note='Lunes y Miércoles de 7:30 p. m. a 10:00 p. m. · Sesión presencial: 22 de mayo de 2027';
        const bait=agenda.replace('Descripción de ensayo del programa en Python.',
          'Inicio: 1 de enero de 2029. Presencial, 4 horas. Precio 900.');
        let calls=0;
        port.engine=async()=>({provider:'cloudflare',model:'llama-3.1-8b-instruct'});
        const encoded=agenda.replace("'Space Grotesk'",'&apos;Space Grotesk&apos;');
        for(const html of [agenda,bait,encoded,encoded.replace('Descripción de ensayo del programa en Python.','Virtual, 4 horas.')]){
          ok((await run('FG1',html)).candidate===url,'agenda con identidad única');
          const result=await run('FG2',html,{},async()=>{calls++;});
          ok(JSON.stringify(result.fields)===JSON.stringify({...f,description_long:note}),'solo horario y actividad');
          ok(!result.inference && !result.outputs.join('').includes('Precio 900') && !calls,'sin resumen ni IA');
        }
        for(const bad of [
          encoded.replace('&apos;','&amp;apos;'),encoded.replace('&apos;',''),
          encoded.replace('Grotesk','Grotesk;display:none'),
          encoded.replace('transparent','white'),encoded.replace('transparent','transparent;opacity:0'),
          encoded.replace('<span style','<span hidden style'),encoded.replace('94 horas lectivas',''),
          encoded.replace('Online en vivo',''),encoded.replace('&nbsp;','Duplicado'),
          bait.replace('transparent','#fff'),bait.replace('transparent','white'),
          bait.replace('transparent','transparent;display:none'),
          bait.replace('transparent','transparent;unknown:value'),
          bait.replace('transparent','transparent;opacity:0'),
          bait.replace('transparent','transparent;color:white'),
          bait.replace('Arial,sans-serif','Arial;display:none'),
          bait.replace('<p><span style','<p hidden><span style'),
          bait.replace('<span style','<span hidden style'),
          bait.replace('<span style','<span aria-hidden="true" style'),
          bait.replace('<p><span style','<p class="hidden"><span style'),
          bait.replace('&nbsp;','Otro resumen'),bait.replace('94 horas lectivas',''),
          bait.replace('Online en vivo',''),bait.replace('94 horas lectivas','Pendiente'),
          bait.replace('Duración:','Modalidad:'),bait.replace('Online en vivo','Online en vivo</p><p>Modalidad: Virtual')
        ])await blocked(bad,'evidence');
        await blocked(bait.replace('15 de febrero','31 de febrero'),'date');
        await blocked(bait.replace('22 de mayo','12 de enero'),'schedule');
        await blocked(bait.replace('7:30 p. m.','11:30 p. m.'),'schedule');
        await blocked(bait.replace('7:30 p. m.','7:30 p. m. UTC'),'schedule');
        await blocked(bait.replace('Programa en Python</h1>','Otra oferta</h1>'),'identity');
        await blocked(bait.replace(url,url+'/otra'),'identity');
        ok(!calls,'ninguna llamada en la vía de agenda');
        console.log('facts · resumen blanco sobre transparente descartado, agenda y actividad acreditadas, cero consultas');
        port.engine=async()=>null;
      }
    }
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
      const engine=[{provider:'openai',model:'gpt-4.1-nano'},{provider:'cloudflare',model:'llama-3.1-8b-instruct'}];
      let hits=0;
      const vault=custody(Buffer.alloc(32,1),new Map([
        ['openai',{extract:async()=>{throw new Rejected();}}],
        ['cloudflare',{extract:async({request:req,secret})=>{
          hits++;
          ok(!secret&&req.description==='4 horas'&&req.missing.join()==='duration','020 solo literal');
          return {duration:'4 horas',mode:null};
        }}]
      ]));
      engine[0]=vault.seal('openai',engine[0].model,'prueba-local');
      const options={task:{engine,enginePin:'1'.repeat(64)},enrich:vault.enrich};
      const filled=await observe('FG2',empty,options);
      ok(filled.fields.duration==='4 horas'&&filled.inference.provider==='cloudflare'&&filled.inference.attempts[0].result==='rejected'&&!JSON.stringify(filled).includes('cipher'),'020 segundo proveedor');
      const replay={document:filled.document,duration:'4 horas',mode:null};
      const watch=html=>observe('FG3',html,{...options,task:{replay}});
      ok((await watch(empty)).fields.duration==='4 horas'&&(await watch(empty.replace('4 horas','5 horas'))).fields.duration===null,'020 seguimiento sin motor');
      for(const page of [body,empty.replace('4 horas','4 horas o 6 horas'),empty.replace('carga"></dd>','carga">Inválido</dd>')])
        await observe('FG2',page,options);
      ok(hits===1,'020 no repetir ni inferir contradicciones');
      const failed=await observe('FG2',empty,{...options,enrich:async()=>{throw Error();}});
      ok(failed.fields.duration===null&&failed.inference.reason==='unconfirmed','020 acuse perdido a revisión');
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
