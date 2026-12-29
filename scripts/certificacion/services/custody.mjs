import {WorkerEntrypoint} from 'cloudflare:workers';
import {custody} from '../custody.mjs';
import {providers} from '../providers.mjs';

function vault(env){
  const key=env.CERT_MASTER;
  return custody(/^[a-f0-9]{64}$/.test(key)?Buffer.from(key,'hex'):null,providers(env));
}
export default class Seal extends WorkerEntrypoint {
  seal(provider,model,key){return vault(this.env).seal(provider,model,key);}
}
export class Engine extends WorkerEntrypoint {
  enrich(config,request){return vault(this.env).enrich(config,request);}
}
export { Seal };
