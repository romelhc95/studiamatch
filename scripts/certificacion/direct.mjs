// Fichas directas, siempre dentro de las semillas de la orden vigente.
import {EvidenceError} from './dmc.mjs';
export const ssr='https://posgrado.utec.edu.pe/cursos/programa-en-python';
export const spa='https://www.educacionit.com/curso-de-python-con-ia';
export const datapath='https://www.datapath.ai/rutas/bootcamp-data-engineer';
export const direct=new Map([[new URL(datapath).origin,datapath],[new URL(ssr).origin,ssr],[new URL(spa).origin,spa]]);
export const stops=new Set(['DIRECT_SCOPE','DIRECT_DOCUMENT','DIRECT_IDENTITY','DIRECT_START','DIRECT_SCHEDULE']);
function need(ok,reason='DIRECT_DOCUMENT'){if(!ok)throw new EvidenceError(reason);}
const clean=text=>text.replace(/\s+/gu,' ').trim();
function one(values,reason){
  need(values.length===1 && values[0],reason);
  return values[0];
}
function iso(value){
  need(typeof value==='string' && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0,10)===value,'DIRECT_START');
  return value;
}
function spanish(value){
  const words=/^(\d{1,2}) de ([a-z]+) de (\d{4})$/i.exec(value);
  need(words,'DIRECT_START');
  const month='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(' ').indexOf(words[2].toLowerCase())+1;
  return iso([words[3],String(month).padStart(2,'0'),words[1].padStart(2,'0')].join('-'));
}

function dataEngineer(rows,name,questions,header){
  const course=one(rows.filter(x=>x['@type']==='Course'),'DIRECT_IDENTITY');
  const faq=one(rows.filter(x=>x['@type']==='FAQPage'),'DIRECT_START');
  const title=s=>typeof s==='string' && /\bdata engineer\b/iu.test(s);
  need(course.url===datapath && title(name) && title(course.name)
    && typeof course.description==='string' && course.description.trim()
    && course.description.length<=1000 && !/[<>]/.test(course.description),'DIRECT_IDENTITY');
  need(Array.isArray(course.hasCourseInstance) && !rows.some(x=>x['@type']==='CourseInstance'),'DIRECT_START');
  const instance=one(course.hasCourseInstance,'DIRECT_START');
  need(instance['@type']==='CourseInstance' && (!('url' in instance)||instance.url===datapath)
    && /^\d{4}-\d\d-\d\d(?:T\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?)?$/.test(instance.startDate)
    && Number.isFinite(Date.parse(instance.startDate)),'DIRECT_START');
  const start=iso(instance.startDate.slice(0,10));
  need(course.timeRequired==='PT120H' && instance.courseWorkload==='PT120H' && /^online$/i.test(instance.courseMode)
    && /\b30\s+sesiones\b/i.test(header) && /\b120\s+horas académicas\b/i.test(header),'DIRECT_SCHEDULE');
  need(Array.isArray(faq.mainEntity),'DIRECT_START');
  const structured=faq.mainEntity.filter(x=>x['@type']==='Question' && x.acceptedAnswer?.['@type']==='Answer')
    .map(x=>({q:x.name,a:x.acceptedAnswer.text}));
  for(const source of [questions,structured]){
    const schedule=one(source.filter(r=>/cuándo.*empieza.*horario/iu.test(r.q)),'DIRECT_START').a;
    const length=one(source.filter(r=>/\bdura\b/iu.test(r.q)),'DIRECT_START').a;
    for(const text of [schedule,length]){
      const dates=text?.match(/\b\d{1,2} de [a-z]+ de \d{4}\b/giu)??[];
      need(spanish(one(dates,'DIRECT_START'))===start,'DIRECT_START');
    }
    need(/inicio/iu.test(schedule) && /online/iu.test(schedule) && /en vivo/iu.test(schedule)
      && one(length.match(/\b\d+ semanas\b/giu)??[],'DIRECT_SCHEDULE')==='10 semanas','DIRECT_SCHEDULE');
  }
  const description_long=clean(course.description)+' · 30 sesiones · 120 horas académicas';
  need(description_long.length<=1000);
  return {name,start,mode:'Online en vivo',duration:'10 semanas',offers:null,description_long};
}

async function read(bytes,url){
  need(bytes.length>0 && bytes.length<=2097152);
  const cleaned=new HTMLRewriter(),reader=new HTMLRewriter(),links=[],headings=[],products=[];
  const questions=[],header=[];
  const titles=[],descriptions=[],facts=[],labels=[],meeting=[],hours=[],modes=[];
  for(const tag of ['[hidden]','template','noscript','style','svg','iframe','script:not([type="application/ld+json"])'])
    cleaned.on(tag,{element:e=>e.remove()});
  function collect(selector,rows,limit=2048){
    let buffer=null;
    reader.on(selector,{
      element(e){
        need(buffer===null);
        buffer='';
        e.onEndTag(()=>{rows.push(clean(buffer));buffer=null;});
      },
      text(t){need(buffer!==null && buffer.length+t.text.length<=limit);buffer+=t.text+(rows===header && t.lastInTextNode?' ':'');}
    });
  }
  reader.on('link[rel~="canonical"]',{element:e=>links.push(e.getAttribute('href'))});
  reader.on('h1',{element:()=>{headings.push(true);}});
  if(url===ssr){
    const head='section.relative > div.template__container > div > ';
    const line=head+'div.flex.flex-col.border-b > div > p';
    collect(head+'h1',titles);
    collect(head+'div.flex.flex-col > p > span',descriptions);
    collect(line,facts);
    collect(line+' > span.font-medium',labels);
    collect('div.border-t > div.flex.flex-col > p.flex.items-center',meeting);
  }else{
    collect('script[type="application/ld+json"]',products,524288);
    if(url===datapath){
      collect('main h1',titles);
      collect('main section.relative > div.relative.mx-auto.text-center > div.flex.flex-wrap.justify-center',header);
      let pair=null;
      reader.on('main section details.group',{element(e){
        need(pair===null);
        pair={q:'',a:''};
        e.onEndTag(()=>{questions.push(pair);pair=null;});
      }});
      for(const [tag,key] of [['summary','q'],['p','a']]){
        reader.on('main section details.group > '+tag,{
          element(){need(pair && !pair[key]);},text(t){need(pair && pair[key].length<8192);pair[key]+=t.text;}
        });
      }
    }else{
      collect('div.it-container > div.grid > div > h1',titles);
      collect('span.font-body-sm > strong.font-title-sm',hours);
      collect('span.text-it-primary-dark',modes);
    }
  }
  const html=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  await reader.transform(cleaned.transform(new Response(html))).arrayBuffer();
  const name=one(titles,'DIRECT_IDENTITY');
  need(one(links,'DIRECT_IDENTITY')===url && headings.length===1 && name.length<=512,'DIRECT_IDENTITY');
  if(url===ssr){
    need(/^programa en python$/iu.test(name),'DIRECT_IDENTITY');
    const field=(label,reason)=>{
      const key=label+':';
      need(labels.filter(l=>l===key).length===1,reason);
      return one(facts.filter(t=>t.startsWith(key)),reason).slice(key.length).trim();
    };
    const start=spanish(field('Inicio','DIRECT_START'));
    const duration=field('Duración'),mode=field('Modalidad');
    need(/^[1-9]\d{0,2} horas lectivas$/iu.test(duration) && /^online en vivo$/iu.test(mode));
    const note=one(meeting.filter(t=>/presencial/i.test(t)),'DIRECT_SCHEDULE');
    need(/^presencial\s/i.test(note) && spanish(note.slice(11))>=start,'DIRECT_SCHEDULE');
    const description_long=one(descriptions)+' · '+note;
    need(description_long.length<=1000);
    return {name,start,duration,mode,description_long,offers:null};
  }
  const rows=products.flatMap(s=>{
    const doc=JSON.parse(s);
    return Array.isArray(doc)?doc:doc['@graph']??[doc];
  });
  if(url===datapath)return dataEngineer(rows,name,questions,one(header,'DIRECT_SCHEDULE'));
  const product=one(rows.filter(r=>r['@type']==='Product'),'DIRECT_IDENTITY');
  need(product.url===url && /^(?:curso de )?python con ia$/iu.test(name)
    && /\bpython con ia\b/iu.test(product.name) && typeof product.description==='string','DIRECT_IDENTITY');
  // El rótulo suelto y las fechas de otras secciones nunca acreditan una edición.
  const instance=product.hasCourseInstance;
  need(instance?.['@type']==='CourseInstance' && instance.url===url &&
    !rows.some(r=>r['@type']==='CourseInstance'||r.startDate!==undefined),'DIRECT_START');
  const start=iso(instance.startDate);
  const duration=one(hours.filter(t=>/^[1-9]\d? semanas$/iu.test(t)));
  const mode=one(modes.filter(t=>/^online en vivo$/iu.test(t)));
  const description_long=clean(product.description);
  need(description_long.length>0 && description_long.length<=1000 && !/[<>]/.test(description_long));
  return {name,start,duration,mode,description_long,offers:null};
}
export async function directDetail(bytes,profile,target,url,institution){
  need((url===spa||url===datapath||url===ssr) && target===url && institution && profile.institution_id===institution
    && profile.site_type===(url===ssr?'traditional_ssr':'spa_js_heavy')
    && Array.isArray(profile.seed_urls) && profile.seed_urls.filter(s=>s===url).length===1
    && profile.max_courses_per_run>0,'DIRECT_SCOPE');
  try{return await read(bytes,url);}
  catch(error){if(error instanceof EvidenceError)throw error;throw new EvidenceError('DIRECT_DOCUMENT');}
}
