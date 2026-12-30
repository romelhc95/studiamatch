import {WorkerEntrypoint} from 'cloudflare:workers';
import {approvalPort} from '../ports.mjs';
import {database} from './https.mjs';
import {instruction,resolveOrder} from './order.mjs';

export default class Approve extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'approve').ready();}
  async admit(raw){
    instruction(await resolveOrder(this.env,raw),raw,'run');
    return approvalPort(database(this.env,'approve')).admit({command:raw});
  }
}

export class Origin extends WorkerEntrypoint {
  async approve(raw){
    const {order}=instruction(await resolveOrder(this.env,raw),raw,'origin');
    return approvalPort(database(this.env,'approve')).approve(order,raw);
  }
}

import {probe} from './probe.mjs';
export const Probe=probe('approve');
