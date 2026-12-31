// Exclusivo del diario privado. El mandato conserva el plazo y fase vencidos.
import {check,revision,whole} from './contrato.mjs';
import {digest,groups} from './delivery.mjs';
import {stored} from './packet.mjs';

async function state(tx,sha,tree){
  const s=await tx.get('staging'),meta=await tx.get('package');
  if((s??meta)?.sha!==sha||(s??meta)?.tree!==tree)return 'unknown';
  if(await tx.get('pending')!==undefined||await tx.get('closing')!==undefined)return 'reserved';
  if(!s)return 'deposit';
  if(await tx.get('phase')!==undefined||Date.now()<s.until)return 'waiting';
  if(await tx.get('recovery:'+sha)!==undefined)return 'held';
  const loading=await tx.get('loading');
  if(!['preflight','promote'].includes(loading))return 'incomplete';
  for(const k of Object.keys(groups).filter(k=>groups[k].length))if(!await tx.get('receipt-'+k))return 'incomplete';
  return loading;
}
const status=(storage,sha,tree)=>storage.transaction(tx=>state(tx,sha,tree));

// Solo si el operador fijó exactamente el SHA. Una única continuación de
// lecturas tras caducar el intento, sin regresar a ninguna fase de carga.
export async function reconcile(storage,env){
  const sha=env.RECOVER_SHA;
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&revision(sha));
  const s=await storage.get('staging');
  if(s?.sha!==sha||await storage.getAlarm()!==null)return;
  const phase=await status(storage,sha,s.tree);
  if(!['preflight','promote'].includes(phase))return;
  const {run,until,parent,proof,...release}=s;
  const meta=await storage.get('package'),ready=await storage.get('ready');
  check(whole(run)&&revision(parent)&&revision(s.tree)&&Number.isSafeInteger(until)&&until>0&&until<=Date.now()&&
    ready?.sha===s.before&&ready.target===env.TARGET&&revision(ready.tree)&&/^[a-f0-9]{64}$/.test(ready.cut)&&
    release.target===env.TARGET&&meta.sha===sha&&meta.tree===s.tree&&meta.before===parent&&
    proof.hash===meta.hash&&proof.run===meta.run&&proof.event===meta.event);
  const packet=await stored(storage,meta);
  check(packet.sha===sha&&packet.tree===s.tree&&packet.run===meta.run&&packet.before===parent);
  const {prior,schema,account}=await storage.get('returns'),modules={};
  for(const [k,names] of Object.entries(groups)){
    if(!names.length)continue;
    const receipt=await storage.get('receipt-'+k);
    check(Object.keys(receipt).length===names.length);
    for(const name of names){
      const item=receipt[name],base=prior[k][name];
      check(item.worker===base.worker&&item.previous===base.previous&&item.sha256===base.sha256&&
        item.sha256===packet.modules[name].sha256&&(item.previous!==item.version)===base.changed);
      modules[name]=item;
    }
  }
  const raw=JSON.stringify({...release,account,schema,modules}),cut=await digest(raw);
  return storage.transaction(async tx=>{
    const profile=await tx.get('profile');
    if(await state(tx,sha,s.tree)!==phase)return;
    check(await tx.get('head')===s.before&&JSON.stringify(await tx.get('staging'))===JSON.stringify(s)&&
      profile.CUT===raw&&profile.CUT_SHA256===cut&&
      (phase==='promote'?await tx.get('checked')===cut:await tx.get('checked')===undefined));
    const claimed=Date.now();
    await tx.put('recovery:'+sha,{original:s,phase,cut,claimed,until:claimed+135000});
    await tx.put('phase','verify');
    await tx.setAlarm(claimed+1000);
    return true;
  });
}
