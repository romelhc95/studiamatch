// Plan de un solo uso. Esta misma función se calcula en cada emisor sobre su
// lectura independiente y en el coordinador. Nunca se acepta una URL de entrada.
import {randomUUID,createHash} from 'node:crypto';
import {issuer} from './order-proof.mjs';
import {dmc} from './dmc.mjs';
import {validApproval} from '../../web/scripts/evidencia-certificacion.mjs';

export const hash=text=>createHash('sha256').update(text).digest('hex');
export function check(ok){if(!ok)throw Error('Piloto sin acreditar');}

export function nextCommand(plan,second=Math.floor(Date.now()/1000),id=randomUUID()){
  const {state,cases,history,operator,human:approver,target}=plan;
  if(!plan.mode || ['closed','waiting'].includes(state))return null;
  check(cases.length===3 && operator!==approver && plan.verifier!==operator && plan.verifier!==approver);
  const limit=Math.floor(Date.parse(plan.ends)/1000);
  // Los últimos cinco minutos se reservan al cierre. El custodio también
  // puede despertar la compensación después del fin o de una revocación.
  const stopping=state!=='running'||second+300>=limit;
  for(const {institution,pair,recipe,extractor} of cases){
    const [,rule]=JSON.parse(recipe), {url}=rule, origin=new URL(url).origin;
    check(hash(recipe)===extractor && rule.institution===institution);
    const rows=history.filter(x=>x.institution===institution);
    const event=name=>rows.find(x=>x.action===name);
    if(event('disable')?.recorded)continue;
    const first=event('enable');
    if(!first && stopping)continue;
    // Una propuesta sin acuse nunca se vuelve a despachar. Solo se permite
    // compensar un alta acreditada al detener el plan.
    if(rows.some(x=>!x.recorded) && !(stopping && first?.recorded && !event('disable')))return null;
    const common={id,institution,target,operator,approver,pair,origin,site_type:rule.reader.type,
      since:String(second),until:String(second+180)};
    if(!first)return {action:'enable',...common,extractor,auto_until:String(limit),
      ...rule.reader.type==='traditional_ssr'&&{extra_seed:url}};
    const close={action:'disable',...common,previous:first.ref};
    if(stopping)return close;
    const span={since:second*1000,until:(second+180)*1000};
    const run=(station,extra)=>({kind:'run',...span,order:{station,institution,pair,job:id,actor:operator,
      url:station==='FG1'&&origin===dmc.origin?dmc.index:url,...extra},...station!=='FG3'&&{rule}});
    const discovery=event('FG1');
    if(!discovery)return run('FG1',{extractor});
    const source=discovery.source;
    if(!source)return close;
    if(!event('origin'))return {kind:'origin',...span,order:{institution,pair,origin,actor:approver,
      proposal:source,approval:id,until:new Date(limit*1000).toISOString()}};
    const capture=event('FG2');
    if(!capture)return run('FG2',{source,extractor});
    const grant=capture.grant;
    if(!grant||event('FG3')||!validApproval(grant,span.until))return close;
    check(grant.id===rule.course && grant.url===url && grant.edition===rule.edition);
    return {...run('FG3',{source,approval:grant.decision.approval,massFailure:false}),grant};
  }
  return null;
}

const scope=(expected,pin)=>check(/^[0-9a-f]{64}$/.test(expected) && expected===pin);
// Instanciar en dos procesos distintos. Ni el coordinador ni el otro emisor
// reciben la capacidad, la política fija o el acceso a los canales de prueba.
export function nightIssuer({expected,target,purpose,key,read,inspect}){
  return {async prove(pin,raw){
    scope(expected,pin);
    const plan=await read(pin), doc=JSON.parse(raw);
    const second=doc.action?Number(doc.since):doc.since/1000;
    check(plan.target===target && plan.digest===pin && Number.isSafeInteger(second) &&
      Math.abs(second*1000-Date.now())<30000 &&
      JSON.stringify(nextCommand(plan,second,doc.id??doc.order.job??doc.order.approval))===raw);
    const {institution,pair}=doc.order??doc;
    const item=plan.cases.find(x=>x.institution===institution);
    const origin=new URL(JSON.parse(item.recipe)[1].url).origin;
    const cutoff=doc.action==='disable'?Number(doc.until)*1000:Date.parse(plan.ends);
    return issuer({purpose,target,pair,institution,origin,digest:hash(raw),cutoff,night:pin},
      key,()=>inspect(institution,raw))(raw);
  }};
}
