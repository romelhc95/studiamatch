import {WorkerEntrypoint} from 'cloudflare:workers';
import {productionTarget} from '../../../admin/cloudflare/targets.mjs';
import {check} from './contrato.mjs';
import {production} from './production-port.mjs';

export class Production extends WorkerEntrypoint {
  async step({project,nonce,op,args}){
    check(project===productionTarget.project&&typeof nonce==='string');
    return {project,nonce,value:await production(this.env,'routine',op,[args])};
  }
}
export class ProductionSchedule extends WorkerEntrypoint {
  command(body,signature,context){
    return production(this.env,'panel','panel_command',[body,signature],context);
  }
}
export default Production;
