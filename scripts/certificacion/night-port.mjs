// Solo custodio PostgreSQL privado. transaction(readOnly,fn) entrega un
// query parametrizado y resuelve exclusivamente tras confirmar el COMMIT.
import {nightGuard,proposeSQL,pairSQL,prepareNightSQL} from '../../db/free-nueva/contrato.mjs';
import {hash,check} from './night.mjs';

const scope=(expected,pin)=>check(/^[0-9a-f]{64}$/.test(expected) && expected===pin);
export const prepareNight=(transaction,doc)=>transaction(false,async query=>{
  await query("SELECT set_config('sm.plan',$1,true)",[JSON.stringify(doc)]);
  await query(prepareNightSQL);
});
export function nightPort(transaction,expected){
  async function read(pin){
    scope(expected,pin);
    return transaction(true,async query=>{
      await query('SET LOCAL search_path=pg_catalog');
      const {rows}=await query(`SELECT catalogo_privado.night_read($1) AS plan WHERE ${nightGuard}`,[pin]);
      check(rows.length===1 && rows[0].plan?.digest===pin);
      return rows[0].plan;
    });
  }
  async function resolve(pin,digest){
    const plan=await read(pin);
    const row=plan.history.find(x=>x.digest===digest);
    check(row && !row.consumed && Date.parse(row.expires)>Date.now() &&
      (row.action==='disable'||plan.state==='running'));
    const item=plan.cases.find(x=>x.institution===row.institution);
    return {CERT_ORIGIN:new URL(JSON.parse(item.recipe)[1].url).origin,
      CERT_ORDER_SHA256:digest,CERT_PAIR:item.pair,CERT_INSTITUTION:item.institution};
  }
  async function propose(pin,raw,proofs){
    scope(expected,pin);
    await transaction(false,async query=>{
      await query("SELECT set_config('sm.night',$1,true),set_config('sm.command',$2,true),set_config('sm.proofs',$3,true)",
        [pin,raw,JSON.stringify(proofs)]);
      await query(proposeSQL);
    });
    await resolve(pin,hash(raw));
    return hash(raw);
  }
  async function pair(pin,raw){
    const digest=hash(raw);
    await resolve(pin,digest);
    const q=JSON.parse(raw);
    check(['enable','disable'].includes(q.action));
    await transaction(false,async query=>{
      await query(`SELECT set_config('sm.pair_order',$1,true),set_config('sm.approval',$2,true),
        set_config('sm.expected_target',$3,true),set_config('sm.operator',$4,true),set_config('sm.approver',$5,true)`,
        [raw,digest,q.target,q.operator,q.approver]);
      await query(pairSQL);
    });
  }
  return {read,resolve,propose,pair};
}
