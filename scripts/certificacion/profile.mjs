// Solo bytes y configuración revisada. Sin búsqueda, navegación o ejecución de contenido.
import {patterns} from './extraction.mjs';

// Decodificar una vez tras delimitar el DOM. Nunca interpretar texto como HTML.
export function visible(text) {
  return text.replace(/&(#x[0-9a-fA-F]+|#[0-9]+|nbsp|amp|aacute|eacute|iacute|oacute|uacute|ntilde);/g,(_,entity)=>{
    if(entity.startsWith('#')){
      const n=entity[1]==='x'?parseInt(entity.slice(2),16):Number(entity.slice(1));
      requireFact(n>=32 && n<=0x10ffff && !(n>=0xd800 && n<=0xdfff),'TEXTO');
      return String.fromCodePoint(n);
    }
    return {nbsp:' ',amp:'&',aacute:'á',eacute:'é',iacute:'í',oacute:'ó',uacute:'ú',ntilde:'ñ'}[entity];
  }).replace(/\s+/gu,' ').trim();
}

class Revision extends Error {}
function requireFact(ok, code='PERFIL') { if (!ok) throw new Revision(code); }
function exact(obj, fields) {
  requireFact(obj && Object.getPrototypeOf(obj)===Object.prototype &&
    Object.keys(obj).sort().join(',')===fields.split(' ').sort().join(','));
}
function selector(path) {
  requireFact(typeof path==='string' && path.length<=160);
  const parts=path.split(' > ');
  requireFact(parts.length<=6 && parts.every(p=>/^[a-z][a-z0-9]*(?:\.[a-zA-Z][\w-]*)*$/.test(p)));
  return path;
}
function label(s) {
  requireFact(typeof s==='string' && /^[\p{L} ]+:?$/u.test(s) && s.length<=64 && s.trim()===s);
}
function validate(p) {
  exact(p,'version root title description facts date schedule');
  requireFact(p.version===1 && ['es','dmy'].includes(p.date));
  exact(p.facts,'start duration mode');
  for (const f of Object.values(p.facts)) {
    exact(f,'path label');
    selector(f.path);
    if (f.label!=='') label(f.label);
  }
  const h=p.schedule;
  exact(h,'block heading label line exception');
  label(h.label);
  if (h.exception!==null) label(h.exception);
  for (const path of [p.root,p.title,p.description,h.block,h.heading,h.line]) selector(path);
}
const months='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(' ');
function civil(text,format) {
  const m=format==='es' ? /^(\d{1,2}) de ([a-z]+) de (\d{4})$/i.exec(text)
    : /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(text);
  requireFact(m,'FECHA');
  const month=format==='es' ? months.indexOf(m[2].toLowerCase())+1 : Number(m[2]);
  const iso=[m[3],String(month).padStart(2,'0'),m[1].padStart(2,'0')].join('-');
  requireFact(Number.isFinite(Date.parse(iso)) && new Date(iso).toISOString().slice(0,10)===iso,'FECHA');
  return iso;
}
function unique(list,code) {
  requireFact(list.length===1 && list[0],code);
  return list[0];
}
function time(t) {
  const m=/^(\d{1,2}):([0-5]\d)(?: ([ap])\. m\.)?$/.exec(t);
  requireFact(m && (m[3] ? +m[1]>=1 && +m[1]<=12 : +m[1]<24),'HORARIO');
  return 60*(m[3] ? +m[1]%12+(m[3]==='p'?12:0) : +m[1])+Number(m[2]);
}
function timetable(line) {
  const m=/^(.+) de (.+) a (.+)$/iu.exec(line);
  const days=m?.[1].toLowerCase().split(' y ');
  requireFact(days && days.length===new Set(days).size &&
    days.every(d=>/^(lunes|martes|miércoles|jueves|viernes|sábado|domingo)$/.test(d)) &&
    time(m[2])<time(m[3]),'HORARIO');
}
// Solo tipografía acotada en el propio span del resumen. No interpretar CSS
// ni admitir estilos de contenedores, valores arbitrarios o propiedades repetidas.
const typography=/* @__PURE__ */ new Map([
  ['background-color',/^(?:transparent|white|#fff(?:fff)?)$/],
  ['color',/^(?:black|#000|#[0-7][0-9a-f][0-7][0-9a-f][0-7][0-9a-f]|rgb\(0, *0, *0\))$/],
  ['font-family',/^[a-z0-9 '"-]+(?:, *[a-z0-9 '"-]+)*$/],
  ['font-size',/^(?:[89]|[12]\d|3[0-2])(?:\.\d+)?(?:pt|px)$/],
  ['font-style',/^(?:normal|italic)$/],
  ['font-variant',/^(?:normal|small-caps)$/],
  ['font-weight',/^(?:normal|bold|[1-9]00)$/],
  ['text-decoration',/^(?:none|underline)$/],
  ['vertical-align',/^(?:baseline|middle)$/],
  ['white-space',/^(?:normal|pre-wrap)$/]
]);
function summaryStyle(style){
  if(!style || style.length>512)return false;
  const seen=new Map();
  let omit=false;
  // HTMLRewriter conserva el punto y coma de &apos; en el atributo.
  // Resolver solo el par que delimita la familia antes de separar declaraciones.
  const css=style.replace(/(^|;)(\s*font-family\s*:\s*)&apos;([A-Za-z0-9 -]+)&apos;(?=\s*[,;]|$)/g,"$1$2'$3'");
  for(const part of css.trim().toLowerCase().replace(/;$/,'').split(';')){
    const [key,value,...extra]=part.split(':').map(s=>s.trim());
    const white=key==='color' && /^(?:white|#fff(?:fff)?)$/.test(value);
    if(extra.length || seen.has(key) || !value || !(white || typography.get(key)?.test(value)))return false;
    if(white)omit=true;
    seen.set(key,value);
  }
  if(omit)return seen.get('background-color')==='transparent'?'agenda':false;
  return 'text';
}

export async function extract(bytes,p,url) {
  try {
    validate(p);
    requireFact(bytes.length>0 && bytes.length<=2097152,'DOCUMENTO');
    const clean=new HTMLRewriter(), scan=new HTMLRewriter(), urls=[], rows=new Map();
    // Marca interna entre las dos pasadas. Nunca aceptar una marca del documento.
    const summary=p.root+' > '+p.description, omit='data-omit-summary';
    clean.on('['+omit+']',{element:e=>e.removeAttribute(omit)});
    let spans=0;
    clean.on(summary,{element(e){
      spans++;
      const kind=e.tagName==='span' && summaryStyle(e.getAttribute('style'));
      if(kind)e.removeAttribute('style');
      if(kind==='agenda')e.setAttribute(omit,'');
    }});
    clean.on('[style]',{element(e){if(e.hasAttribute('style'))e.remove();}});
    for (const tag of ['script','style','[hidden]','.hidden','.invisible','.sr-only','[inert]','[aria-hidden="true"]','svg','template','noscript','iframe'])
      clean.on(tag,{element:e=>e.remove()});
    scan.on('link[rel~="canonical"]',{element:e=>urls.push(e.getAttribute('href'))});
    const discarded=Symbol();
    let uncertain=0;
    function collect(path) {
      if (rows.has(path)) return rows.get(path);
      const values=[];
      rows.set(path,values);
      let text=null;
      scan.on(path,{
        element(e) {
          requireFact(text===null && values.length<32,'ESTRUCTURA');
          text='';
          const skip=path===summary && e.hasAttribute(omit);
          if(skip)uncertain++;
          e.onEndTag(()=>{
            const value=visible(text);
            values.push(skip && value?discarded:value);
            text=null;
          });
        },
        text(t) {
          requireFact(text!==null && text.length+t.text.length<=2048,'ESTRUCTURA');
          text+=t.text;
        }
      });
      return values;
    }
    let titles=0;
    scan.on('h1',{element(){titles++;}});
    const main=s=>collect(p.root+' > '+s);
    const names=main(p.title),descriptions=main(p.description);
    for(const f of Object.values(p.facts))main(f.path);
    const h=p.schedule,blocks=collect(h.block),headings=collect(h.block+' > '+h.heading),lines=collect(h.block+' > '+h.line);
    const html=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
    await scan.transform(clean.transform(new Response(html))).arrayBuffer();
    requireFact(unique(urls,'CANONICA')===url,'CANONICA');
    requireFact(titles===1,'TITULO');
    const name=unique(names,'TITULO'), description=unique(descriptions.filter(Boolean),'DESCRIPCION');
    const agendaOnly=description===discarded;
    const signals={summary:agendaOnly?null:description};
    function fact(key) {
      const {path,label}=p.facts[key];
      const matches=main(path).filter(t=>!label || t===label || t.startsWith(label+' '));
      if(key==='start')return unique(matches,'FECHA').slice(label.length).trim();
      const value=matches.length===1?matches[0].slice(label.length).trim():'';
      const valid=patterns[key].test(value);
      signals[key]=valid?'valid':matches.length>1 || value?'conflict':'absent';
      return valid?value:null;
    }
    const start=civil(fact('start'),p.date),duration=fact('duration'),mode=fact('mode');
    unique(headings.filter(x=>x===h.label),'HORARIO');
    const block=unique(blocks.filter(x=>x.startsWith(h.label)),'HORARIO');
    requireFact(lines.length===(h.exception===null?1:2) &&
      block.replaceAll(' ','')===[h.label,...lines].join('').replaceAll(' ',''),'HORARIO');
    timetable(lines[0]);
    let activity=null;
    if(h.exception!==null) {
      requireFact(lines[1].startsWith(h.exception+' '),'ACTIVIDAD');
      activity=civil(lines[1].slice(h.exception.length).trim(),p.date);
      requireFact(activity>start,'ACTIVIDAD');
    }
    // No rescatar un resumen ausente, oculto, ambiguo o con estilos mixtos.
    if(agendaOnly)requireFact(uncertain===spans && uncertain===descriptions.length && mode && duration,'DESCRIPCION');
    const description_long=(agendaOnly?lines:[description,...lines]).join(' · ');
    requireFact(name.length<=512 && description_long.length<=1000 && !/[<>\u0000-\u001f]/u.test(name+description_long),'TEXTO');
    return {facts:{name,start,mode,duration,description_long,offers:null,
      ...(!mode || !duration) && {signals}},activity};
  } catch (e) {
    return {review:e instanceof Revision?e.message:'DOCUMENTO'};
  }
}
