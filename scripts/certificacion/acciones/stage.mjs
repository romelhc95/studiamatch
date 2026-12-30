import {WorkerEntrypoint} from 'cloudflare:workers';
import {inventory} from './cut-stage.mjs';
import {vault,redeem} from './custody-cut.mjs';
import {check,exact} from './contrato.mjs';
import {groups} from './delivery.mjs';

class Stage extends WorkerEntrypoint {
  async stage(ticket){
    const k=vault(this.env,'stage');
    const grant=await redeem(ticket,'stage',k,this.env.CHANNEL);
    exact(grant,['request','modules','prior','until','account']);
    check(grant.account===this.env.ACCOUNT);
    exact(grant.prior,groups[k]);
    return inventory(this.env,grant.request,grant.modules,grant.prior,fetch,grant.until);
  }
}
export {Stage,Stage as default};
