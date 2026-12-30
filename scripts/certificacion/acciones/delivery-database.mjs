import {WorkerEntrypoint} from 'cloudflare:workers';
import {databaseReader,scope,metadata} from './delivery.mjs';
class Delivery extends WorkerEntrypoint {
  observe(){return metadata(this.env);}
  preflight(request,profile){return databaseReader(scope(this.env,profile)).preflight(request);}
  effective(profile){return databaseReader(scope(this.env,profile)).effective();}
}
export {Delivery,Delivery as default};
