import { WorkerEntrypoint } from 'cloudflare:workers';
import { database } from './https.mjs';
import { panelPort } from '../ports.mjs';
import { render } from '../../../admin/cloudflare/private-detail.mjs';

export default class Panel extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'panel').ready();}
  ready(){return this.databaseReady();}
  command(body,signature,context){return panelPort(database(this.env,'panel')).command(body,signature,context);}
  render(display,marker){return render(display,marker);}
}

export { Panel };
