import {inventory} from './cut-stage.mjs';
import {WorkerEntrypoint} from 'cloudflare:workers';
import {delivery,scope} from './delivery.mjs';
class Delivery extends WorkerEntrypoint {
  inspect(order,modules){return inventory(this.env,order,modules);}
  stage(order,modules,prior){return inventory(this.env,order,modules,prior);}
  preflight(request,profile){return delivery('services',scope(this.env,profile)).preflight(request);}
  effective(profile){return delivery('services',scope(this.env,profile)).effective();}
  publish(request,pin,profile){return delivery('services',scope(this.env,profile)).publish(request,pin);}
}
export {Delivery,Delivery as default};
