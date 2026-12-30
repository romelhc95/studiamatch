import {RpcTarget} from 'cloudflare:workers';
import {check} from './contrato.mjs';
import {channelKey,proof} from './mandate.mjs';

// Capacidad efímera. No hay entrada para solicitarla desde HTTP ni desde
// los lectores. El diario ya consumió la fase antes de construirla.
export class Grant extends RpcTarget {
  #value;
  #act;
  #key;
  constructor(act,value,env){
    super();
    this.#act=act;
    this.#value=value;
    this.#key=channelKey(env,act,value.request.component);
  }
  take(act,component,nonce){
    const value=this.#value;
    this.#value=null;
    check(value&&act===this.#act&&component===value.request.component&&Date.now()<value.until);
    const body=JSON.stringify(value);
    return {body,mac:proof(this.#key,act,component,nonce,body)};
  }
}
