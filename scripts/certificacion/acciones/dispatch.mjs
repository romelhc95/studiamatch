import {defaults} from './production-port.mjs';
import {database,project} from '../services/https.mjs';
import {productionTarget} from '../../../admin/cloudflare/targets.mjs';
import {check,whole} from './contrato.mjs';
import {perform,stations} from './routine.mjs';

// El enlace de Pro está aislado y debe acreditar el proyecto en cada respuesta.
// No se deriva una conexión de producción de las variables de certificación.
export function store(env){
  if(env.BRANCH==='develop'){
    check(!env.PRODUCTION);
    const db=database(env,'routine');
    if(env.CERT_ENGINE)db.enrich=(config,request)=>env.CERT_ENGINE.enrich(config,request);
    return db;
  }
  check(env.BRANCH==='main'&&env.PRODUCTION&&!Object.keys(env).some(k=>k.startsWith('CERT_')));
  return {cost:2,async step(op,args){
    check(['poll','take','finish','watch','park'].includes(op)&&stations.includes(args.station));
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
export function single(db,read,station,run,seq,slot=null,segment=0){
  return perform({enrich:db.enrich,monitor019:db.project===project,step:async(op,a)=>{
    const receipt=await db.step(op,{...a,seq,slot,...segment?{segment}:{}});
    if(op==='finish')check(seq===100?receipt?.closed===true:receipt?.closed===undefined);
    return receipt;
  }},station,run,read);
}

// El mismo receptor privado sirve la cola manual y la ventana de cada minuto.
// Ninguna ruta HTTP permite seleccionar el reloj o una reserva del panel.
export async function tick(db,read,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
  const reports=[],claims=[];
  // Presupuesto agregado. Incluye el enlace privado y su GET, y deja
  // siempre una llamada de traspaso por cada estación aún sin cerrar.
  const cost=db.cost===2?2:1; // Pro pasa por un enlace privado antes del HTTPS.
  let left=47,captures=0,fg1Deferred=false;
  for(const station of stations){
    left-=cost;
    const claim=await db.step('poll',{station});
    if(claim===null)continue;
    const {run,slot,seq=1,segment=0}=claim;
    check(whole(run)&&['calendar','admin'].includes(slot)&&Number.isInteger(seq)&&seq>=1&&seq<=100&&
      Number.isSafeInteger(segment)&&segment>=0&&(segment>0||seq===1));
    claims.push({station,run,slot,seq,segment});
  }
  // Evitar que una rotación larga desplace la vigilancia ya iniciada.
  claims.sort((a,b)=>Number(b.station==='FG3'&&b.segment>0)-Number(a.station==='FG3'&&a.segment>0));
  for(const [index,claim] of claims.entries()){
    const {station,run,slot,segment}=claim;
    const reserve=(claims.length-index)*cost;
    const perCapture=2*cost+2+(station==='FG2'&&db.enrich?4:0);
    const room=()=>left>=reserve+perCapture&&captures<10;
    let ready=station!=='FG2';
    if(!ready&&!fg1Deferred){
      for(let n=0;n<30&&room();n++){
        left-=cost;
        const state=await db.step('watch',{station,run,slot});
        if(state==='closed'){ready=true;break;}
        check(state==='joined');
        if(n<29&&room())await wait(5000);
      }
    }
    let seq=claim.seq,closed=false;
    while(ready&&room()){
      const row=await single(db,read,station,run,seq,slot,segment);
      reports.push({station,state:row.state});
      if(row.state==='idle'){left-=cost;closed=true;break;}
      check(row.state!=='joined');
      left-=perCapture;captures++;
      if(row.closed){closed=true;break;}
      seq++;
      if(row.wait>60||!room()){ready=false;break;}
      await wait(row.wait*1000);
    }
    if(!closed){
      left-=cost;
      const ack=await db.step('park',{station,run,slot,seq,segment});
      check(ack?.parked===true&&ack.run===run&&ack.seq===seq);
      if(station==='FG1')fg1Deferred=true;
      reports.push({station,state:'parked'});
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
