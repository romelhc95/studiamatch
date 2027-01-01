// Herramienta privada de los dos emisores, fuera de los Workers. Cada proceso
// recibe una sola capacidad de firma y su propia política fijada por custodia.
import {createHash,createHmac} from 'node:crypto';
import {instruction} from './services/order.mjs';
import {validApproval} from '../../web/scripts/evidencia-certificacion.mjs';
const sha=text=>createHash('sha256').update(text).digest('hex');
const hex=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
function check(ok){if(!ok)throw Error('Orden o destino sin acreditar');}

export function issuer(policy,key,inspect){
  const {purpose,target,pair,institution,origin,digest,cutoff}=policy;
  check(['operator','verifier'].includes(purpose) && [target,pair,digest].every(hex) &&
    Buffer.isBuffer(key) && key.length===32 && typeof inspect==='function' && Number.isSafeInteger(cutoff));
  return async raw=>{
    check(typeof raw==='string' && Buffer.byteLength(raw)<=32768 && sha(raw)===digest);
    const doc=JSON.parse(raw);
    check(JSON.stringify(doc)===raw);
    const pairOrder=['enable','disable'].includes(doc.action);
    const q=pairOrder?doc:doc.order;
    const begin=pairOrder?Number(doc.since)*1000:doc.since;
    const end=pairOrder?Number(doc.until)*1000:doc.until;
    check(q.institution===institution && q.pair===pair && Number.isSafeInteger(begin) &&
      Number.isSafeInteger(end) && end-begin<=300000 && end<=cutoff);
    if(pairOrder){
      check(q.target===target && q.origin===origin && q.operator!==q.approver);
      if(q.action==='enable')check(hex(q.extractor) && +q.auto_until*1000>=end &&
        +q.auto_until*1000<=Math.min(cutoff,begin+86400000));
    }else{
      check(['run','origin'].includes(doc.kind));
      instruction({CERT_ORIGIN:origin,CERT_INSTITUTION:institution,CERT_PAIR:pair,CERT_ORDER_SHA256:digest},raw,doc.kind);
      if(doc.kind==='origin')check(Date.parse(q.until)<=cutoff);
      if(q.station==='FG3')check(validApproval(doc.grant,Date.now()) &&
        doc.grant.decision.approval===q.approval && doc.grant.url===q.url);
    }
    // Lectura propia, sin aceptar banderas ni política desde el documento.
    const observed=await inspect();
    const suffix=[];
    if(policy.night!==undefined){
      check(hex(policy.night) && observed.night===policy.night && ['20261230053014','20261230093015','20270101020019'].includes(observed.schema));
      suffix.push('night-014/'+policy.night);
    }
    check(['20261230033611','20261230053014','20261230093015','20270101020019'].includes(observed.schema) && observed.target===target && observed.pair===pair &&
      observed.siteClosed===true && observed.manualOnly===true && observed.engineAbsent===true &&
      observed.tlsVerified===true && observed.separated===true && (observed.priorReconciled===true ||
        (doc.action==='disable' && policy.night!==undefined && observed.closureOnly===true &&
          observed.priorReconciled===false && observed.digest===digest && observed.institution===institution)) &&
      begin<=Date.now() && Date.now()<end);
    return createHmac('sha256',key).update(['sm-order-013/'+purpose,target,digest,...suffix].join('\n')).digest('hex');
  };
}
