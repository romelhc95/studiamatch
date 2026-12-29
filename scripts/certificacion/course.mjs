// Fichas JSON-LD directas o embebidas en HTML. Sin ejecutar
// contenido de la fuente. La taxonomía y la zona proceden del revisor del perfil.
import {direct,directDetail} from './direct.mjs';
import {dmc,listing,detail,dmcFacts,EvidenceError} from './dmc.mjs';
import {createHash} from 'node:crypto';
const hash=data=>createHash('sha256').update(data).digest('hex');
function check(ok){if(!ok) throw Error('Ficha fuera del contrato');}
function label(text){
  check(typeof text==='string' && text.trim() && text.length<=1000 && !/[<>\u0000-\u001f]/u.test(text));
  return text.trim();
}
function parse(bytes){
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes).trim();
  if (!text.startsWith('<')) return JSON.parse(text);
  // Perfil reducido. Ninguna etiqueta, script, URL o contexto se ejecuta.
  const found=[];
  for(const match of text.matchAll(/<script\b([^>]{1,1024})>([\s\S]*?)<\/script\s*>/gi)){
    if(!/^\s*type\s*=\s*(["'])application\/ld\+json\1\s*$/i.test(match[1]))continue;
    const doc=JSON.parse(match[2]);
    const rows=Array.isArray(doc)?doc:(doc?.['@graph']??[doc]);
    check(Array.isArray(rows));
    found.push(...rows.filter(x=>['Course','ItemList'].includes(x?.['@type'])));
  }
  check(found.length===1);
  return found[0];
}

export function discover(bytes,ctx,target){
  if(ctx.origin===dmc.origin)return listing(bytes,ctx,target);
  if(direct.has(ctx.origin)){
    return directDetail(bytes,ctx.profile,target,direct.get(ctx.origin),ctx.profile.institution_id).then(()=>[target]);
  }
  const list=parse(bytes);
  check(list['@type']==='ItemList' && Array.isArray(list.itemListElement));
  const urls=new Set();
  for(const entry of list.itemListElement) {
    const item=entry?.['@type']==='ListItem'?entry.item:entry;
    if(item?.['@type']!=='Course' || typeof item.url!=='string') continue;
    const u=new URL(item.url);
    if(u.origin===ctx.origin && !u.username && !u.password && !u.hash && !u.search && u.href===item.url) urls.add(u.href);
    if(urls.size===ctx.profile.max_courses_per_run || urls.size>=100) break;
  }
  check(urls.size>0);
  return [...urls];
}

export function courseReader(rule){
  const {course,slug,category,category_name,edition,topic,authority,zone,institution,url}=rule;
  check(/^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug) && /^[1-9][0-9]*$/.test(edition));
  function normalized(body,profile,target){
    if(url===dmc.url)return detail(body,profile,target,rule);
    if(direct.has(new URL(target).origin))return directDetail(body,profile,target,url,institution);
    const row=parse(body);
    check(profile.institution_id===institution && target===url && row.url===target && row['@type']==='Course'
      && row.about===topic && typeof topic==='string' && topic.trim()
      && /^\d{4}-\d{2}-\d{2}$/.test(row.startDate) && !row.is_mock_data);
    return {name:label(row.name),start:row.startDate,description_long:row.description==null?null:label(row.description),
      mode:row.courseMode==null?null:label(row.courseMode),duration:row.timeRequired==null?null:label(row.timeRequired),
      offers:row.offers??null};
  }
  function enriched({offers,dmc:proof,...core}){
    if(offers!==null) check(offers.priceCurrency==='PEN' && Number.isFinite(offers.price) && offers.price>=0
       && /^[0-9]{1,10}(\.[0-9]{1,2})?$/.test(String(offers.price)));
    return {...core,price_pen:offers?.price??null,price_status:offers?'known':'consultar'};
  }
  function classified(core){
    return {...core,course,category,category_name:label(category_name),edition,slug,zone:label(zone),
      authority:label(authority),course_type:'course'};
  }
  return {normalized,enriched,classified};
}

// No convertir un HTTP 200 con contenido distinto en verificación de la revisión.
export function monitorFor(grant){
  const {initial,decision,start,url}=grant;
  if(url===dmc.url)return async (body,order)=>{
    if(order.url!==url || order.approval!==decision.approval || initial.round!==decision.round)
      return {matched:false};
    try{
      const facts=await dmcFacts(body);
      // Solo PG puede acreditar la equivalencia con la captura de la revisión.
      return {matched:false,dmc:facts,date:facts.start,digest:decision.digest,
        baseline:{course:grant.id,edition:grant.edition,revision:grant.revision,round:initial.round,
          capture:initial.capture,raw:initial.rawHash,zone:grant.zone,start}};
    }catch(error){
      if(error instanceof EvidenceError)return {matched:false};
      throw error;
    }
  };
  return (body,order)=>{
    const matched=order.approval===decision.approval && order.url===url
      && initial.round===decision.round && hash(body)===initial.rawHash;
    return matched ? {matched:true,digest:decision.digest,date:start} : {matched:false};
  };
}
