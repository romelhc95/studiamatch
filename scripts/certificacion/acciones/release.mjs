import {stagedRead} from './staged-read.mjs';
import {reader} from './release-read.mjs';
import {finishOnly} from './finish-only.mjs';
import {reconcile} from './reconcile.mjs';
import {endpoint,ingress,deposit} from './packet.mjs';
import {Grant} from './grant.mjs';
import {DurableObject,WorkerEntrypoint} from 'cloudflare:workers';
import {resume,runRelease,scheduledRelease,readGate,ready} from './release-control.mjs';

export class ReleaseLedger extends DurableObject {
  #get;
  #read(){return this.#get??=reader(this.env);}
  async deposit(meta,raw){if(this.env.FINAL_ONLY!==undefined)throw Error('Solo cierre');await deposit(this.ctx.storage,this.env,meta,raw);}
  async alarm(info){
    if(this.env.FINAL_ONLY!==undefined)return;
    if(info?.retryCount>0)return;
    try{await resume(this.ctx.storage,this.env,this.#read(),(act,value)=>new Grant(act,value,this.env));}catch{console.error('Entrega detenida. Conciliar el diario.');}
  }
  async process(){
    if(this.env.STAGED_TREE!==undefined||this.env.STAGED_GATEWAY_VERSION!==undefined)return stagedRead(this.ctx.storage,this.env,this.#read());
    if(this.env.FINAL_ONLY!==undefined)return finishOnly(this.ctx.storage,this.env,this.#read());
    if(this.env.SEAL_SHA!==undefined){
      try{
        const claimed=await reconcile(this.ctx.storage,this.env,this.#read());
        console.info('Cierre privado',claimed?'programado':'sin reclamación');
        return claimed;
      }catch(error){console.warn('Cierre privado: comprobación fallida');throw error;}
    }
    if(this.env.BRANCH==='develop'&&(this.env.RECHECK_TREE!==undefined||this.env.RECOVER_SHA!==undefined||this.env.CONTINUE_SHA!==undefined||this.env.CONTINUE_GATEWAY_VERSION!==undefined))return reconcile(this.ctx.storage,this.env,this.#read());
    return runRelease(this.ctx.storage,this.env,this.#read());
  }
  async ready(sha,tree){return ready(this.ctx.storage,this.env,sha,tree);}
}
export class Release extends WorkerEntrypoint {
  async scheduled(event){await scheduledRelease(event,this.env);}
  async fetch(request){
    if(request.url!==endpoint)return readGate(request,this.env);
    try{await ingress(request,this.env);return new Response(null,{status:201});}
    catch{console.warn('Depósito sin confirmar. Verificar el diario.');return new Response(null,{status:403});}
  }
}
export default Release;
