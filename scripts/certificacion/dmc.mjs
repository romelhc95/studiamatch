// Piloto de una sola ficha. HTMLRewriter analiza HTML sin ejecutar scripts ni cargar recursos.
import {visible} from './profile.mjs';
import {createHash} from 'node:crypto';
const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
export const dmc = {
  origin:'https://dmc.pe',
  index:'https://dmc.pe/categoria-producto/cursos',
  url:'https://dmc.pe/producto/curso-mlops-llmops',
};
export class EvidenceError extends Error {}
export const evidenceStops=new Set(['DMC_SIZE','DMC_STRUCTURE','DMC_FORMAT','DMC_CANONICAL','DMC_LINK',
  'DMC_TITLE','DMC_SEED','DMC_SCOPE','DMC_MAIN','DMC_HOURS','DMC_EDITION_LINK','DMC_EDITION','DMC_DATE']);
function requireFact(ok,code){if(!ok)throw new EvidenceError(code);}
const markers=s=>/\bmlops\b/i.test(s)&&/\bllmops\b/i.test(s);
const clean=visible;

async function scan(bytes,list){
  requireFact(bytes.length>0 && bytes.length<=2097152,'DMC_SIZE');
  let html;
  try{html=new TextDecoder('utf-8',{fatal:true}).decode(bytes);}
  catch{throw new EvidenceError('DMC_FORMAT');}
  const stripped=new HTMLRewriter();
  for(const tag of ['style','template','noscript','svg','iframe','[hidden]','script:not([type="application/ld+json"])'])
    stripped.on(tag,{element:e=>e.remove()});
  const reader=new HTMLRewriter(), canonical=[], types=[], titles=[], lines=[], cards=[];
  const products=[],main=[],attributes=[];
  let current=null, siblings=null, links=0, mains=0;
  function collect(selector,accept,limit=2048){
    let buffer=null;
    reader.on(selector,{
      element(e){
        requireFact(buffer===null,'DMC_STRUCTURE');
        buffer='';
        e.onEndTag(()=>{const s=buffer;buffer=null;accept(s);});
      },
      text(t){
        requireFact(buffer!==null && buffer.length+t.text.length<=limit,'DMC_SIZE');
        buffer+=t.text;
      }
    });
  }
  reader.on('main',{element(){mains++;}});
  reader.on('link[rel~="canonical"]',{element:e=>canonical.push(e.getAttribute('href'))});
  collect('script[type="application/ld+json"]',s=>{
    let json;
    try{json=JSON.parse(s);}catch{types.push(null);return;}
    const rows=Array.isArray(json)?json:(json?.['@graph']??[json]);
    if(!Array.isArray(rows)){types.push(null);return;}
    for(const row of rows){
      types.push(row?.['@type']);
      if(row?.['@type']==='Product')products.push(row);
    }
  },524288);
  if(list){
    const target='a.woocommerce-LoopProduct-link[href="'+dmc.url+'"]';
    reader.on(target,{element(){links++;}});
    collect('main ul.products li.product.type-product.status-publish '+target+' h2.woocommerce-loop-product__title',
      s=>titles.push(clean(s)));
  }else{
    // Texto del cuerpo funcional y atributos con significado. No usar estilos,
    // identificadores generados ni scripts ejecutables como identidad de la oferta.
    collect('main',s=>main.push(clean(s)),2097152);
    reader.on('main *',{element(e){
      const values=['href','itemprop','content','datetime','aria-label','alt','data-product_id','data-price']
        .filter(k=>e.hasAttribute(k)).map(k=>[k,e.getAttribute(k)]);
      if(values.length)attributes.push([e.tagName,values]);
    }});
    collect('main h1.brxe-heading',s=>{if(markers(s))titles.push(clean(s));});
    reader.on('main .brxe-block.card-producto',{element(e){
      requireFact(!current,'DMC_STRUCTURE');
      current={titles:[],links:[],lines:[]};
      e.onEndTag(()=>{cards.push(current);current=null;});
    }});
    reader.on('main .brxe-block.card-producto a[href]',{element(e){
      current.links.push({url:e.getAttribute('href'),more:e.hasAttribute('class') &&
        e.getAttribute('class').split(/\s+/).includes('ver-mas')});
    }});
    collect('main .brxe-block.card-producto h3',s=>current.titles.push(clean(s)));
    collect('main .brxe-block.card-producto p',s=>current.lines.push(clean(s)));
    // No concatenar párrafos de contenedores distintos ni atravesar otro hijo.
    const group='main .brxe-block.box-producto > div.brxe-div > div.brxe-div';
    reader.on(group,{element(e){
      requireFact(!siblings,'DMC_STRUCTURE');
      siblings=[];
      e.onEndTag(()=>{if(!current && siblings.length)lines.push(siblings);siblings=null;});
    }});
    reader.on(group+' > *',{element(){siblings.push(null);}});
    collect(group+' > p.brxe-text-basic',s=>{siblings[siblings.length-1]=clean(s);});
  }
  try{
    await reader.transform(stripped.transform(new Response(html))).arrayBuffer();
  }catch(e){throw e instanceof EvidenceError?e:new EvidenceError('DMC_FORMAT');}
  requireFact(!current && !siblings,'DMC_STRUCTURE');
  // En el índice se comprueba además la URL efectiva de la respuesta antes de leer.
  requireFact((list && !canonical.length) ||
    (canonical.length===1 && canonical[0]===(list?dmc.index:dmc.url)),'DMC_CANONICAL');
  requireFact(!types.includes(null) && types.filter(t=>t===(list?'CollectionPage':'Product')).length===1,'DMC_FORMAT');
  requireFact(mains===1,'DMC_STRUCTURE');
  requireFact(!list || links===1,'DMC_LINK');
  requireFact(titles.length===1 && markers(titles[0]) && titles[0].length<=512 &&
    !/[<>&\u0000-\u001f]/u.test(titles[0]),'DMC_TITLE');
  return {name:titles[0],lines,cards,product:products[0],main,attributes};
}

export async function listing(bytes,ctx,target){
  requireFact(ctx.origin===dmc.origin && target===dmc.index &&
    ctx.profile.seed_urls.includes(target) && ctx.profile.max_courses_per_run>=1,'DMC_SEED');
  await scan(bytes,true);
  return [dmc.url];
}

export async function detail(bytes,profile,target,rule){
  requireFact(target===dmc.url && rule.url===target && profile.institution_id===rule.institution &&
    profile.seed_urls.includes(dmc.index) && typeof rule.topic==='string' && markers(rule.topic),'DMC_SCOPE');
  const facts=await dmcFacts(bytes);
  return {name:facts.name,start:facts.start,duration:facts.duration,description_long:null,mode:null,offers:null,dmc:facts};
}

// Mismo lector para captura y vigilancia. Conservar la oferta como evidencia,
// sin transformar importes ambiguos en un precio o modalidad de catálogo.
export async function dmcFacts(bytes){
  const {name,lines,cards,product,main,attributes}=await scan(bytes,false);
  const {start,duration}=editionFacts(lines,cards);
  const linked=cards.find(c=>c.links.some(a=>a.url===dmc.url));
  requireFact(main.length===1 && main[0] && product &&
    (!Object.hasOwn(product,'url') || product.url===dmc.url) &&
    (!Object.hasOwn(product,'name') || (typeof product.name==='string' && markers(product.name))),'DMC_SCOPE');
  return {version:'dmc-v1',url:dmc.url,name,start,duration,mode:null,description_long:null,
    course_type:'course',price_pen:null,price_status:'consultar',
    product:digest(product),offer:digest([product.offers??null,linked]),content:digest([main,lines,attributes])};
}

// Fecha completa en los párrafos hermanos y confirmación por la tarjeta del mismo destino.
export function editionFacts(lines,cards){
  const starts=new Set(),hours=new Set();
  for(const group of lines){
    for(const [i,text] of group.entries()){
      if(/^inicio del programa\s*:?$/i.test(text))starts.add(group[i+1]);
      if(/^\d{1,3} horas(?: académicas)?$/i.test(text))hours.add(text.toLowerCase());
    }
  }
  const main=starts.size===1 && /^(\d{1,2}) de ([a-z]+), (\d{4})$/.exec([...starts][0]?.toLowerCase());
  requireFact(main,'DMC_MAIN');
  const same=cards.filter(c=>c.titles.some(markers)||c.links.some(a=>a.url===dmc.url));
  requireFact(same.length===1 && same[0].titles.length===1 && markers(same[0].titles[0]) &&
    same[0].links.length===1 && same[0].links[0].url===dmc.url && same[0].links[0].more,'DMC_EDITION_LINK');
  const card=same[0].lines;
  const dates=card.map(s=>/^(\d{2})\/(\d{2})\/(\d{4})$/.exec(s)).filter(Boolean);
  const match=dates.length===1 && dates[0];
  const lengths=card.filter(s=>/\b(?:hrs|horas)\b/i.test(s));
  const length=lengths.length===1 && /^([1-9]\d{0,2}) hrs$/i.exec(lengths[0]);
  requireFact(match && length,'DMC_EDITION');
  requireFact(hours.size===1 && [...hours][0].split(' ')[0]===length[1],'DMC_HOURS');
  const [,day,month,year]=match;
  const iso=year+'-'+month+'-'+day;
  const months='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(' ');
  requireFact(+main[1]===+day && months[+month-1]===main[2] && main[3]===year &&
    Number.isFinite(Date.parse(iso)) && new Date(iso).toISOString().slice(0,10)===iso,'DMC_DATE');
  return {start:iso,duration:[...hours][0]};
}
