import {EvidenceError} from '../dmc.mjs';
import {WorkerEntrypoint} from 'cloudflare:workers';
import {flowPort} from '../ports.mjs';
import {runStation} from '../station.mjs';
import {courseReader,discover,monitorFor} from '../course.mjs';
import {database} from './https.mjs';
import {instruction,resolveOrder} from './order.mjs';

export default class Flow extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'flow').ready();}
  async run(raw){
    const env=this.env;
    if('CERT_ENGINE' in env)throw Error('El piloto 013 requiere aislamiento de IA');
    const pins=await resolveOrder(env,raw);
    const {order,rule,grant}=instruction(pins,raw,'run');
    const port=flowPort(database(env,'flow'));
    return runStation(port,order,{
      discover:(body,ctx,url)=>discover(body,ctx,url,rule),
      harvester:order.station==='FG2'?courseReader(rule):undefined,
      verify:order.station==='FG3'?monitorFor(grant):undefined,
      approveRun:()=>env.CERT_APPROVER.admit(raw),
      enrich:()=>{throw Error('Inferencia deshabilitada');},
      read:(url,options)=>{
        instruction(pins,raw,'run');
        return fetch(url,options);
      }
    }).catch(error=>{
      // La admisión previa puede haber consumido el lote. Nunca simular un recibo.
      if(error instanceof EvidenceError)return {job:order.job,blocked:error.message};
      throw error;
    });
  }
}

export { Flow };

import {probe} from './probe.mjs';
export const Probe=probe('flow');
