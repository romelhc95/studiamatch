import { WorkerEntrypoint,DurableObject } from 'cloudflare:workers';
import { createHmac } from 'node:crypto';
import { database } from './https.mjs';
import { editions } from '../editions.mjs';
import { publication } from '../publication.mjs';

// Un único dueño de cuota en el piloto. Contadores por minuto y por HMAC, sin contactos.
export class InquiryQuota extends DurableObject {
  admit(ip,email){
    const key=this.env.CERT_QUOTA_KEY;
    if(!/^[0-9a-f]{64}$/.test(key)||typeof ip!=='string'||!ip||typeof email!=='string'||!email)return false;
    const minute=Math.floor(Date.now()/60000);
    const ids=['ip:'+ip,'email:'+email].map(x=>createHmac('sha256',key).update(minute+':'+x).digest('hex'));
    const {storage}=this.ctx;
    return storage.transactionSync(()=>{
      const sql=storage.sql;
      sql.exec('CREATE TABLE IF NOT EXISTS counters (k TEXT PRIMARY KEY,m INTEGER,n INTEGER)');
      sql.exec('DELETE FROM counters WHERE m<>?',minute);
      if(ids.some(id=>(sql.exec('SELECT n FROM counters WHERE k=?',id).toArray()[0]?.n??0)>=3))return false;
      for(const id of ids)sql.exec('INSERT INTO counters VALUES (?,?,1) ON CONFLICT(k) DO UPDATE SET n=n+1',id,minute);
      return true;
    });
  }
}
function service(env,mode){
  if(mode!==env.CERT_MODE)throw Error('Perfil no admitido');
  const db=database(env,'site');
  const limit=(ip,email)=>{
    const ns=env.CERT_CONTACT_QUOTA;
    return ns.get(ns.idFromName('cert-007')).admit(ip,email);
  };
  const {CERT_PERMIT:raw,CERT_PERMIT_SHA256:pin}=env;
  if(mode==='editions' || mode==='closed-015'){
    if((JSON.parse(raw).mode==='closed-015')!==(mode==='closed-015'))throw Error('Permiso ajeno');
    return editions(db,limit,raw,pin);
  }
  if(env.CERT_MODE==='static')return publication(db,limit,raw,pin).service;
  throw Error('Sin permiso de catálogo');
}
export default class Site extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'site').ready();}
  page(offset,pin){return service(this.env,'editions').page(offset,pin);}
  quota(ip,email){return service(this.env,'editions').quota(ip,email);}
  record(data){return service(this.env,'editions').record(data);}
  claim(data){return service(this.env,'editions').claim(data);}
  finish(data){return service(this.env,'editions').finish(data);}
}

// Enlace exclusivo de Pages tras el cierre. Sin métodos de contacto ni cuota.
export class PilotSite extends WorkerEntrypoint {
  page(offset,pin){return service(this.env,'closed-015').page(offset,pin);}
}

export class StaticSite extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'site').ready();}
  available(refs,pin){return service(this.env,'static').available(refs,pin);}
  quota(ip,email){return service(this.env,'static').quota(ip,email);}
  record(data){return service(this.env,'static').record(data);}
  claim(data){return service(this.env,'static').claim(data);}
  finish(data){return service(this.env,'static').finish(data);}
}

import {probe} from './probe.mjs';
export const Probe=probe('site');

import {servicePage} from '../routine-site.mjs';
export class ServiceSite extends WorkerEntrypoint {
  page(offset,pin){
    if(!['service-016','service-021'].includes(this.env.CERT_MODE)||JSON.parse(this.env.CERT_PERMIT).mode!==this.env.CERT_MODE||pin!==this.env.CERT_PERMIT_SHA256)throw Error('Modo inválido');
    return servicePage(database(this.env,'site'),this.env.CERT_PERMIT,pin,offset);
  }
}
