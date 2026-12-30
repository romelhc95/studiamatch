import {waitClosed} from './wait-close.mjs';
import {defaults} from './production-port.mjs';
import {database} from '../services/https.mjs';
import {productionTarget} from '../../../admin/cloudflare/targets.mjs';
import {check,whole} from './contrato.mjs';
import {perform,stations} from './routine.mjs';

// El enlace de Pro está aislado y debe acreditar el proyecto en cada respuesta.
// No se deriva una conexión de producción de las variables de certificación.
export function store(env){
  if(env.BRANCH==='develop'){
    check(!env.PRODUCTION);
    return database(env,'routine');
  }
  check(env.BRANCH==='main'&&env.PRODUCTION&&!Object.keys(env).some(k=>k.startsWith('CERT_')));
  return {async step(op,args){
    check(['poll','take','finish','watch'].includes(op)&&stations.includes(args.station));
    if(op==='poll')args={...args,defaults:defaults(args.station)};
    const nonce=crypto.randomUUID();
    const response=await env.PRODUCTION.step({project:productionTarget.project,nonce,op,args});
    check(response?.project===productionTarget.project&&response.nonce===nonce&&Object.hasOwn(response,'value'));
    return response.value;
  }};
}
export function source(env){
  // Lista independiente del catálogo. El enlace de salida debe impedir DNS privado.
  const allowed=JSON.parse(env.PUBLIC_ORIGINS);
  check(Array.isArray(allowed)&&allowed.length&&env.PUBLIC_SOURCE);
  return async(url,options)=>{
    check(allowed.includes(new URL(url).origin));
    return env.PUBLIC_SOURCE.fetch(url,options);
  };
}
export function single(db,read,station,run,seq,slot=null){
  return perform({step:(op,a)=>db.step(op,{...a,seq,slot})},station,run,read);
}

// El mismo receptor privado sirve la cola manual y la ventana de cada minuto.
// Ninguna ruta HTTP permite seleccionar el reloj o una reserva del panel.
export async function tick(db,read,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
  const reports=[],claims=[];
  for(const station of stations){
    const claim=await db.step('poll',{station});
    if(claim===null)continue;
    check(whole(claim.run)&&['calendar','admin'].includes(claim.slot));
    claims.push({station,claim});
  }
  // Reservar las coincidencias antes de que el primer origen consuma el minuto.
  for(const {station,claim} of claims){
    if(station==='FG2')await waitClosed(()=>db.step('watch',{station,...claim}),wait);
    for(let i=1;i<=100;i++){
      const row=await single(db,read,station,claim.run,i,claim.slot);
      reports.push({station,state:row.state});
      if(row.state==='idle')break;
      check(i<100&&row.wait<=60);
      await wait(row.wait*1000);
    }
  }
  return reports;
}
export default {
  async scheduled(event,env){
    event.noRetry();
    check(event.cron==='* * * * *');
    await tick(store(env),source(env));
  }
};
