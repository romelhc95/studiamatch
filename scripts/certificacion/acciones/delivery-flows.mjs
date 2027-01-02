import {inventory} from './cut-stage.mjs';
import {WorkerEntrypoint} from 'cloudflare:workers';
import {delivery,scope} from './delivery.mjs';
class Delivery extends WorkerEntrypoint {
  inspect(order,modules){return inventory(this.env,order,modules);}
  observe(order,modules,version,until){return inventory(this.env,order,modules,false,fetch,undefined,{version,until});}
  preflight(request,profile){return delivery('flows',scope(this.env,profile)).preflight(request);}
  effective(profile){return delivery('flows',scope(this.env,profile)).effective();}
}
export {Delivery,Delivery as default};
