import {WorkerEntrypoint} from 'cloudflare:workers';
import {custody} from '../custody.mjs';

function vault(env){
  const {CERT_MASTER:key,CERT_PROVIDER:provider,CERT_MODEL:model}=env;
  if(!provider||!model||!/^[a-f0-9]{64}$/.test(key))throw Error('Custodia no configurada');
  return custody(Buffer.from(key,'hex'),new Map([[provider,{models:[model],
    extract:input=>env.CERT_EXTRACTOR.extract(input)}]]));
}
export default class Seal extends WorkerEntrypoint {
  seal(provider,model,key){return vault(this.env).seal(provider,model,key);}
}
export class Engine extends WorkerEntrypoint {
  enrich(config,fields){return vault(this.env).enrich(config,fields);}
}
