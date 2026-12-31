import {randomUUID} from 'node:crypto';
import {WorkerEntrypoint} from 'cloudflare:workers';
import {database} from './https.mjs';
import {nextCommand,hash,check,nightIssuer} from '../night.mjs';

// Una transición por señal. La base serializa propuestas concurrentes.
// Sin fetch, parámetros de negocio, temporizador instalado ni cola de reenvío.
export class Night extends WorkerEntrypoint {
  async scheduled(controller){
    controller.noRetry();
    return this.advance();
  }
  async advance(){
    const {CERT_NIGHT:pin,CERT_CUSTODIAN:port,CERT_OPERATOR:left,CERT_VERIFIER:right,
      CERT_STATION_STEP:flow,CERT_ORIGIN_STEP:origin}=this.env;
    if(!/^[0-9a-f]{64}$/.test(pin)||left===right||flow===origin||
      ![port?.read,port?.propose,left?.prove,right?.prove,flow?.dispatch,origin?.dispatch].every(f=>typeof f==='function')||
      !Object.keys(this.env).every(k=>['CERT_NIGHT','CERT_CUSTODIAN','CERT_OPERATOR',
        'CERT_VERIFIER','CERT_STATION_STEP','CERT_ORIGIN_STEP'].includes(k)))return 'DENIED';
    try{
      const plan=await port.read(pin);
      check(plan.digest===pin);
      const doc=nextCommand(plan);
      if(!doc)return plan.history.some(x=>!x.recorded)?'RECONCILE':'IDLE';
      const raw=JSON.stringify(doc),digest=hash(raw);
      const began=Date.now();
      const [operator,verifier]=await Promise.all([left.prove(pin,raw),right.prove(pin,raw)]);
      check(Date.now()-began<30000);
      check(operator!==verifier && [operator,verifier].every(x=>/^[0-9a-f]{64}$/.test(x)));
      check(await port.propose(pin,raw,{operator,verifier})===digest);
      // El alta y el cierre se consumen dentro de la propia propuesta.
      if(!doc.action){
        if(doc.kind==='origin')check(await origin.dispatch(raw)===doc.order.approval);
        else check((await flow.dispatch(raw))?.job===doc.order.job);
      }
      const after=await port.read(pin);
      check(after.digest===pin && after.history.some(x=>x.digest===digest && x.recorded));
      return 'RECORDED';
    }catch{return 'RECONCILE';}
  }
}
export default Night;

// Despliegues excluyentes. El coordinador no recibe enlaces directos a
// las estaciones, ni a Origin, ni a las claves de transporte o de prueba.
function executor(env,only){
  check(Object.keys(env).length===1 && env[only]);
  return env[only];
}
export class StationStep extends WorkerEntrypoint {
  async dispatch(raw){
    check(JSON.parse(raw).kind==='run');
    return executor(this.env,'CERT_FLOW').run(raw);
  }
}
export class OriginStep extends WorkerEntrypoint {
  async dispatch(raw){
    check(JSON.parse(raw).kind==='origin');
    return executor(this.env,'CERT_ORIGIN_APPROVAL').approve(raw);
  }
}
function custody(env,pin){
  check(pin===env.CERT_NIGHT && /^[0-9a-f]{64}$/.test(pin) &&
    Object.keys(env).every(k=>['CERT_NIGHT','CERT_HTTPS_KEY','CERT_DB_WITNESS',
      'CERT_SERVICE','CERT_VERSION','CERT_AUTH_PUBLICABLE'].includes(k)));
  return database(env,'night');
}
export class Custodian extends WorkerEntrypoint {
  read(pin){return custody(this.env,pin).read(pin);}
  propose(pin,raw,proofs){return custody(this.env,pin).propose(pin,raw,proofs);}
}
export class Reader extends WorkerEntrypoint {
  async resolve(pin,digest){
    const plan=await custody(this.env,pin).read(pin);
    const row=plan.history.find(x=>x.digest===digest);
    check(plan.digest===pin && plan.state==='running' && row && !row.consumed && Date.parse(row.expires)>Date.now());
    const item=plan.cases.find(x=>x.institution===row.institution);
    return {CERT_ORIGIN:new URL(JSON.parse(item.recipe)[1].url).origin,
      CERT_ORDER_SHA256:digest,CERT_PAIR:item.pair,CERT_INSTITUTION:item.institution};
  }
}
export class Witness extends WorkerEntrypoint {
  read(pin){return custody(this.env,pin).read(pin);}
}
// Dos instalaciones aisladas. Cada observador puede vetar sin entregar su clave.
export class Prover extends WorkerEntrypoint {
  async prove(pin,raw){
    const env=this.env;
    check(Object.keys(env).every(k=>['CERT_PROOF_KEY','CERT_NIGHT','CERT_ORDER_TARGET','CERT_PURPOSE',
      'CERT_WITNESS','CERT_INSPECT'].includes(k)) &&
      /^[0-9a-f]{64}$/.test(env.CERT_PROOF_KEY) && typeof env.CERT_INSPECT?.inspect==='function');
    return nightIssuer({expected:env.CERT_NIGHT,target:env.CERT_ORDER_TARGET,
      purpose:env.CERT_PURPOSE,key:Buffer.from(env.CERT_PROOF_KEY,'hex'),
      read:p=>env.CERT_WITNESS.read(p),async inspect(id,doc){
        const nonce=randomUUID(),digest=hash(doc),since=Date.now();
        const cut=await env.CERT_INSPECT.inspect({nonce,digest,raw,institution:id,purpose:env.CERT_PURPOSE,night:pin});
        check(cut.nonce===nonce && cut.digest===digest && cut.purpose===env.CERT_PURPOSE &&
          cut.institution===id && Number.isSafeInteger(cut.measured) && cut.measured>=since &&
          cut.measured<=Date.now() && Date.now()-since<15000);
        return cut;
      }}).prove(pin,raw);
  }
}

// Cada instalación recibe una capacidad HTTPS distinta y sus propias referencias.
export class Inspector extends WorkerEntrypoint {
  async inspect(request){
    let timer;
    const stop=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Inspección vencida')),14500);});
    try{return await Promise.race([inspect(this.env,request),stop]);}
    finally{clearTimeout(timer);}
  }
}
async function inspect(e,{nonce,digest,raw,institution,purpose,night}){
    const began=Date.now();
    check(['operator','verifier'].includes(purpose)&&purpose===e.CERT_PURPOSE&&night===e.CERT_NIGHT&&
      /^[a-f0-9]{64}$/.test(night)&&typeof raw==='string'&&raw.length<=32768&&hash(raw)===digest&&
      /^[a-f0-9-]{36}$/.test(nonce)&&Object.keys(e).every(k=>['CERT_PURPOSE','CERT_NIGHT','CERT_ORDER_TARGET',
        'CERT_SERVICE','CERT_VERSION','CERT_HTTPS_KEY','CERT_DB_WITNESS','CERT_AUTH_PUBLICABLE',
        'FLOW','APPROVE','SITE','FLOW_ID','APPROVE_ID','SITE_ID'].includes(k)));
    const roles=['FLOW','APPROVE','SITE'];
    check(new Set(roles.map(k=>e[k+'_ID'])).size===3);
    const doc=JSON.parse(raw),q=doc.order??doc;
    const args=[night,institution,digest,nonce];
    if(doc.action==='disable')args.push(doc.previous);
    const db=database(e,'observe_'+purpose);
    const observations=roles.map(async k=>{
      const pin=e[k+'_ID'], r=await e[k].check(nonce);
      check(/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(pin)&&r.id===pin&&
        r.role===k.toLowerCase()&&r.nonce===nonce&&r.night===(k==='SITE'?null:night)&&
        r.version===db.version&&r.witness===e.CERT_DB_WITNESS);
      return r;
    });
    const [{cut,https},flow,approve,site]=await Promise.all([db.observe(args),...observations]);
    const p=cut.plan;
    const missing=p.history.filter(x=>x.recorded!==true);
    const closureOnly=doc.action==='disable'&&['expired','revoked'].includes(p.state)&&missing.length===1&&
      missing[0].consumed===null&&missing[0].institution===institution&&missing[0].ref===cut.pendingWithoutEffect&&
      ['FG1','origin','FG2','FG3'].includes(missing[0].action)&&
      p.history.some(x=>x.action==='enable'&&x.ref===doc.previous&&x.institution===institution&&x.recorded===true);
    const second=doc.action?Number(doc.since):doc.since/1000;
    check(JSON.stringify(cut.challenge)===JSON.stringify(args)&&cut.schema==='20270101010018'&&
      p.mode==='now'&&p.digest===night&&p.target===e.CERT_ORDER_TARGET&&q.institution===institution&&q.pair===cut.pair&&
      new Set([p.operator,p.verifier,p.human]).size===3&&(missing.length===0||closureOnly)&&
      Number.isSafeInteger(second)&&Math.abs(Date.now()-second*1000)<30000&&Date.now()-began<15000&&
      JSON.stringify(nextCommand(p,second,doc.id??q.job??q.approval))===raw);
    // Solo después de comprobar corte PG, historial, reto, versiones y vínculos.
    return {nonce,digest,purpose,institution,night,measured:Date.now(),schema:cut.schema,target:p.target,pair:cut.pair,
      siteClosed:site.night===null&&site.bindings===6,
      manualOnly:flow.night===night&&approve.night===night&&p.mode==='now',
      engineAbsent:flow.bindings===9&&approve.bindings===8,
      tlsVerified:https&&db.version===site.version&&db.version===flow.version,
      separated:p[purpose]!==p.human&&p.operator!==p.verifier,
      priorReconciled:missing.length===0,closureOnly};
  }
