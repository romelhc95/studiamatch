import {WorkerEntrypoint} from 'cloudflare:workers';
import {approvalPort} from '../ports.mjs';
import {database} from './postgres.mjs';
import {instruction} from './order.mjs';

export default class Approve extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'approve').ready();}
  admit(raw){
    const {order}=instruction(this.env,raw,'run');
    return approvalPort(database(this.env,'approve')).admit(order);
  }
}

export class Origin extends WorkerEntrypoint {
  approve(raw){
    const {order}=instruction(this.env,raw,'origin');
    return approvalPort(database(this.env,'approve')).approve(order);
  }
}
