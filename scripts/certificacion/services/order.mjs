import {extractorPin} from '../course.mjs';
import {direct} from '../direct.mjs';
// Una autorización externa fija todos los bytes, incluyendo clasificación o evidencia.
// La admisión PG de un job es de uso único, incluso si falla el GET posterior.
import {dmc} from '../dmc.mjs';
import {createHash} from 'node:crypto';
export function instruction(env,raw,kind){
  function check(v){if(!v)throw Error('Orden fuera de alcance');}
  check(typeof raw==='string' && raw.length<=32768 && createHash('sha256').update(raw).digest('hex')===env.CERT_ORDER_SHA256);
  const item=JSON.parse(raw), {since,until,order}=item, now=Date.now();
  check(JSON.stringify(item)===raw && item.kind===kind && Number.isSafeInteger(since)
    && Number.isSafeInteger(until) && since<=now && now<until && until-since<=300000);
  const host=new URL(env.CERT_ORIGIN);
  check(host.origin===env.CERT_ORIGIN && host.protocol==='https:' && !host.port &&
    /^[a-z0-9.-]+\.[a-z]{2,}$/.test(host.hostname) && order.institution===env.CERT_INSTITUTION
    && order.pair===env.CERT_PAIR && order.scheduled===undefined);
  if(kind==='origin')check(order.origin===host.origin);
  else{
    if(host.origin===dmc.origin){
      check(order.url===(order.station==='FG1'?dmc.index:dmc.url));
      if(order.station==='FG2')check(item.rule?.url===order.url && item.rule.institution===order.institution);
    }
    if(direct.has(host.origin)){
      check(order.url===direct.get(host.origin));
      if(order.station==='FG2')check(item.rule?.url===order.url && item.rule.institution===order.institution);
    }
    if(item.rule?.reader || order.extractor!==undefined){
      check(['FG1','FG2'].includes(order.station) && item.rule?.reader &&
        item.rule.institution===order.institution && new URL(item.rule.url).origin===host.origin &&
        (order.station==='FG1'||item.rule.url===order.url) && order.extractor===extractorPin(item.rule));
    }
    const u=new URL(order.url);
    check(u.href===order.url && u.origin===host.origin && !u.username && !u.password && !u.hash && !u.search
      && ['FG1','FG2','FG3'].includes(order.station));
  }
  return item;
}

// El enlace de lectura solo resuelve la huella de una propuesta vigente.
// Sin montaje nocturno se mantiene la fijación manual de 013.
export async function resolveOrder(env,raw){
  if(!('CERT_NIGHT' in env || 'CERT_NIGHT_READ' in env))return env;
  if(typeof raw!=='string'||raw.length>32768||!/^[0-9a-f]{64}$/.test(env.CERT_NIGHT)||
    ['CERT_COMMAND','CERT_ORDER_SHA256','CERT_ORIGIN','CERT_PAIR','CERT_INSTITUTION','CERT_ENGINE','AI'].some(k=>k in env))
    throw Error('Montaje incompatible');
  const hash=createHash('sha256').update(raw).digest('hex');
  const pins=await env.CERT_NIGHT_READ.resolve(env.CERT_NIGHT,hash);
  if(pins?.CERT_ORDER_SHA256!==hash)throw Error('Orden desconocida');
  return pins;
}
