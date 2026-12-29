import {courseReader,discover} from '../../../scripts/certificacion/course.mjs';
import path from './datapath.html';
import {ssr,spa,datapath} from '../../../scripts/certificacion/direct.mjs';
import utec from './ssr.html';
import it from './spa.html';

// DOM sintético. Los href son identificadores. El banco no dispone de salida a Internet.
export async function directCases(ok,deny,rule){
  const institution=rule.institution;
  for(const url of [ssr,spa]){
    const profile={institution_id:institution,site_type:url===ssr?'traditional_ssr':'spa_js_heavy',
      seed_urls:[url],max_courses_per_run:1};
    const ctx={origin:new URL(url).origin,profile,seeds:[url]};
    const reader=courseReader({...rule,url});
    const bytes=s=>new TextEncoder().encode(s);
    const detail=(html,p=profile)=>reader.normalized(bytes(html),p,url);
    const list=html=>discover(bytes(html),ctx,url);
    const instance={'@type':'CourseInstance',url,startDate:'2099-02-18'};
    const withInstance=i=>it.replace('"description":','"hasCourseInstance":'+JSON.stringify(i)+',"description":');
    const html=url===spa?withInstance(instance):utec;
    ok(JSON.stringify(await list(html))===JSON.stringify([url]),'origen y ficha únicos');
    const row=reader.classified(reader.enriched(await detail(html)));
    ok(row.price_pen===null && row.mode==='Online en vivo','sin precio supuesto');
    await deny(()=>detail(html,{...profile,seed_urls:[]}), 'DIRECT_SCOPE');
    await deny(()=>detail(html,{...profile,site_type:'ecommerce'}), 'DIRECT_SCOPE');
    await deny(()=>detail(html.replace(url,url+'/')), 'DIRECT_IDENTITY');
    await deny(()=>detail(html+'<h1>Otro curso</h1>'), 'DIRECT_IDENTITY');
    if(url===ssr){
      ok(row.start==='2027-02-15' && row.duration==='94 horas lectivas','edición SSR');
      ok(row.description_long.endsWith('Presencial 22 de mayo de 2027'),'salvedad presencial');
      await deny(()=>detail(html.replace('Inicio:', 'Fecha:')), 'DIRECT_START');
      await deny(()=>detail(html.replace('15 de febrero','31 de febrero')), 'DIRECT_START');
      await deny(()=>detail(html.replace('Duración:', 'Inicio:')), 'DIRECT_START');
      await deny(()=>detail(html.replace('Presencial','Otra fecha')), 'DIRECT_SCHEDULE');
    }else{
      await deny(()=>list(it),'DIRECT_START');
      await deny(()=>detail(it),'DIRECT_START');
      await deny(()=>detail(withInstance({...instance,url:ssr})),'DIRECT_START');
      await deny(()=>detail(withInstance([instance,instance])),'DIRECT_START');
      ok(row.start===instance.startDate && row.duration==='5 semanas','solo instancia SPA controlada');
    }
  }
  const profile={institution_id:institution,site_type:'spa_js_heavy',seed_urls:[datapath],max_courses_per_run:1};
  const reader=courseReader({...rule,url:datapath});
  const body=html=>new TextEncoder().encode(html);
  const detail=html=>reader.normalized(body(html),profile,datapath);
  const list=await discover(body(path),{origin:new URL(datapath).origin,profile},datapath);
  ok(list.length===1 && list[0]===datapath,'DataPath directa');
  const row=await detail(path.replace('14 mar 2026','15 mar 2026').replace('2027-01-16','2027-01-16T23:50:00-05:00'));
  ok(row.start==='2027-01-16' && row.mode==='Online en vivo' && row.duration==='10 semanas'
    && row.description_long.includes('30 sesiones · 120 horas académicas'),'DataPath edición y carga');
  await deny(()=>detail(path.replace('16 de enero','15 de enero')),'DIRECT_START');
  await deny(()=>detail(path.replace('2027-01-16','2027-01-17')),'DIRECT_START');
  await deny(()=>detail(path.replace('Cuándo empieza','Cuándo acaba')),'DIRECT_START');
  await deny(()=>detail(path.replace('10 semanas de clases en vivo desde el 16','10 semanas de clases en vivo desde el 17')),'DIRECT_START');
  await deny(()=>detail(path.replace('PT120H','PT80H')),'DIRECT_SCHEDULE');
  await deny(()=>detail(path.replace('30 sesiones','10 sesiones')),'DIRECT_SCHEDULE');
  await deny(()=>detail(path.replace(datapath,datapath+'/')),'DIRECT_IDENTITY');
  console.log('DataPath SPA. Fecha civil acreditada en CourseInstance y cuatro respuestas, 10 semanas, 30 sesiones y 120 horas académicas.');
  console.log('SSR inicio y horario separados. SPA sin fecha bloqueada, solo instancia sintética vinculada admitida.');
}
