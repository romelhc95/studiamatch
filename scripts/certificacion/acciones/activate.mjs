import {WorkerEntrypoint} from 'cloudflare:workers';
import {delivery,scope} from './delivery.mjs';
import {vault,redeem} from './custody-cut.mjs';
import {exact} from './contrato.mjs';

class Activate extends WorkerEntrypoint {
  async activate(ticket){
    const k=vault(this.env,'activate');
    const grant=await redeem(ticket,'activate',k,this.env.CHANNEL);
    exact(grant,['request','profile','pin','until']);
    return delivery(k,scope(this.env,grant.profile)).publish(grant.request,grant.pin,grant.until);
  }
}
export {Activate,Activate as default};
