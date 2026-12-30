import {DurableObject,WorkerEntrypoint} from 'cloudflare:workers';
import {runRelease,scheduledRelease,readGate,ready} from './release-control.mjs';

export class ReleaseLedger extends DurableObject {
  async process(){return runRelease(this.ctx.storage,this.env);}
  async ready(sha,tree){return ready(this.ctx.storage,this.env,sha,tree);}
}
export class Release extends WorkerEntrypoint {
  async scheduled(event){await scheduledRelease(event,this.env);}
  async fetch(request){return readGate(request,this.env);}
}
export default Release;
