import { WorkerEntrypoint } from 'cloudflare:workers';
import { database } from './postgres.mjs';
import { panelPort } from '../ports.mjs';
import { render } from '../../../admin/cloudflare/private-detail.mjs';

export default class Panel extends WorkerEntrypoint {
  ready(){return database(this.env,'panel').ready();}
  command(body,signature){return panelPort(database(this.env,'panel')).command(body,signature);}
  render(display,marker){return render(display,marker);}
}
