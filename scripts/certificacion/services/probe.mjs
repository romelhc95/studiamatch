// Entrada separada del ejecutor. No ofrece métodos de negocio.
import {WorkerEntrypoint} from 'cloudflare:workers';
import {database} from './https.mjs';
const base=['CERT_SERVICE','CERT_VERSION','CERT_AUTH_PUBLICABLE','CERT_HTTPS_KEY','CERT_DB_WITNESS'];
const extra={flow:['CERT_NIGHT','CERT_NIGHT_READ','CERT_APPROVER'],approve:['CERT_NIGHT','CERT_NIGHT_READ'],site:[]};
export function probe(role){
  return class Probe extends WorkerEntrypoint {
    check(nonce){
      const e=this.env, allowed=[...base,...extra[role],'CF_VERSION_METADATA'];
      if(!/^[a-f0-9-]{36}$/.test(nonce)||Object.keys(e).length!==allowed.length||
        !allowed.every(k=>e[k])||role!=='site'&&typeof e.CERT_NIGHT_READ.resolve!=='function'||
        role==='flow'&&typeof e.CERT_APPROVER.admit!=='function')throw Error('Vínculos incompatibles');
      const db=database(e,role);
      return {nonce,role,bindings:Object.keys(e).length,id:e.CF_VERSION_METADATA.id,night:e.CERT_NIGHT??null,
        witness:e.CERT_DB_WITNESS,version:db.version};
    }
  };
}
