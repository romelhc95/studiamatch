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
      const operator=await left.prove(pin,raw);
      const verifier=await right.prove(pin,raw);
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
        const cut=await env.CERT_INSPECT.inspect({nonce,digest,institution:id,purpose:env.CERT_PURPOSE,night:pin});
        check(cut.nonce===nonce && cut.digest===digest && cut.purpose===env.CERT_PURPOSE &&
          cut.institution===id && Number.isSafeInteger(cut.measured) && cut.measured>=since &&
          cut.measured<=Date.now() && Date.now()-since<=15000);
        return cut;
      }}).prove(pin,raw);
  }
}
