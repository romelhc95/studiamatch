import {mandateKey} from './reconcile.mjs';
import {check} from './contrato.mjs';
import {groups,digest} from './delivery.mjs';
import {stored} from './packet.mjs';

const names=['services','flows','admin'];
const group=(packet,k)=>Object.fromEntries(groups[k].map(n=>[n,packet.modules[n]]));

export async function queue(storage,phase){
  await storage.put('phase',phase);
  await storage.setAlarm(Date.now()+1000);
}

// El cron valida el corte e inventaría los seis retornos. Todavía no hay envíos.
export async function prepare(storage,env,release,packet,changes){
  const {schema,account}=await env.DATABASE.observe();
  const prior={};
  for(const k of names){
    const records=await env[k.toUpperCase()].inspect(release,group(packet,k));
    for(const n of groups[k])check(!records[n].changed||changes.includes(k));
    prior[k]=records;
  }
  await storage.put('returns',{prior,schema,account});
  await queue(storage,'services');
}

// Cada alarma consume su fase antes de la primera llamada. Una respuesta dudosa
// no crea otra alarma. El siguiente cron tampoco recupera un corte reservado.
export async function advance(storage,env,readHead,promote,grant){
  const phase=await storage.transaction(async tx=>{
    const next=await tx.get('phase');
    if(!next)return;
    if(['verify','continue','seal'].includes(next)){
      const sha=(await tx.get('staging'))?.sha;
      if(!sha||env.RECOVER_SHA!==sha||!await tx.get(mandateKey(env,sha))||
        Date.now()<(await tx.get('deferred:'+sha)??0))return;
    }else if(env.BRANCH==='develop'){
      if(env.RECOVER_SHA!==undefined||env.CONTINUE_SHA!==undefined)return;
      const sha=(await tx.get('staging'))?.sha;
      if(Date.now()<(await tx.get('normal-wait:'+sha)??0))return;
    }
    check(Boolean(await tx.get('pending'))===(next==='close'||next==='seal'));
    await tx.delete('phase');
    await tx.put('loading',next);
    return next;
  });
  if(!phase)return;
  const stage=await storage.get('staging');
  const {run,until:originalUntil,parent,proof,...release}=stage;
  const recovering=['verify','continue','seal'].includes(phase);
  const mandate=recovering?await storage.get(mandateKey(env,release.sha)):null;
  if(recovering)check(env.RECOVER_SHA===release.sha&&JSON.stringify(mandate.original)===JSON.stringify(stage)&&
    mandate.cut===(await storage.get('profile')).CUT_SHA256);
  const until=recovering?mandate.until:originalUntil;
  check(Date.now()<until&&env.BRANCH==='develop'&&env.TARGET==='certification');
  if(phase==='close'||phase==='seal')return close(storage,env,release,readHead,phase,until);
  if(phase==='promote'||phase==='continue')return promote(run,mandate,stage);
  if(phase==='preflight'||phase==='verify'){
    const profile=await storage.get('profile');
    const parts=['database',...names];
    const cuts=await Promise.all(parts.map(k=>env[k.toUpperCase()].preflight({...release,component:k},profile)));
    check(cuts.every((c,i)=>c.component===parts[i]&&c.target===release.target&&c.sha===release.sha&&
      c.tree===release.tree&&c.cut===profile.CUT_SHA256));
    if(recovering)return storage.transaction(async tx=>{
      check(await tx.get('loading')==='verify'&&await tx.get('pending')===undefined&&
        await tx.get('phase')===undefined&&Date.now()<until);
      await tx.put('checked',profile.CUT_SHA256);
      await queue(tx,'continue');
    });
    await storage.put('checked',profile.CUT_SHA256);
    return queue(storage,'promote');
  }
  check(names.includes(phase)&&await readHead()===release.sha);
  const packet=await stored(storage,await storage.get('package'));
  const {prior,schema,account}=await storage.get('returns');
  const request={...release,component:phase};
  const modulesForStage=group(packet,phase);
  const result=await env['STAGE_'+phase.toUpperCase()].stage(grant('stage',{
    request,modules:modulesForStage,prior:prior[phase],until,account
  }));
  for(const n of groups[phase]){
    const base=prior[phase][n],item=result[n];
    check(item.worker===base.worker&&item.previous===base.previous&&item.sha256===modulesForStage[n].sha256&&
      (item.previous!==item.version)===base.changed);
  }
  await storage.put('receipt-'+phase,result);
  const next=names[names.indexOf(phase)+1];
  if(next)return queue(storage,next);
  const modules={};
  for(const k of names)Object.assign(modules,await storage.get('receipt-'+k));
  const CUT=JSON.stringify({...release,account,schema,modules});
  await storage.put('profile',{CUT,CUT_SHA256:await digest(CUT)});
  await queue(storage,'preflight');
}

// La misma prueba de corte completo protege el cierre y cada lectura de Pages.
export async function consistent(env,receipt,profile){
  if(!profile||profile.CUT_SHA256!==receipt.cut||await digest(profile.CUT)!==receipt.cut)return false;
  for(const component of ['database',...names]){
    const live=await env[component.toUpperCase()].effective(profile);
    if(live?.component!==component||live.target!==receipt.target||live.sha!==receipt.sha||
      live.tree!==receipt.tree||live.cut!==receipt.cut||(component==='flows'&&live.gatewaySha!==receipt.sha))return false;
  }
  return true;
}

async function close(storage,env,release,readHead,phase,until){
  const {sha,tree,before,target}=release;
  const receipt=await storage.get('closing');
  check(receipt.sha===sha&&receipt.tree===tree&&receipt.target===target&&target===env.TARGET&&
    receipt.cut===await storage.get('checked'));
  check(await consistent(env,receipt,await storage.get('profile')));
  check(await readHead()===sha);
  await storage.transaction(async tx=>{
    const p=await tx.get('pending'),meta=await tx.get('package'),stage=await tx.get('staging');
    check(((await tx.get('head'))??env.INITIAL_HEAD)===before&&p?.sha===sha&&p.tree===tree&&p.sent===null&&
      JSON.stringify(p.done)===JSON.stringify(receipt.parts)&&stage.sha===sha&&Date.now()<until&&
      receipt.proof.run===meta.run&&receipt.proof.hash===meta.hash&&
      meta.sha===sha&&meta.tree===tree&&meta.before===stage.parent&&await tx.get('loading')===phase&&
      (await tx.get('profile')).CUT_SHA256===receipt.cut);
    await tx.put('ready',receipt);
    await tx.put('head',sha);
    for(let i=0;i<meta.count;i++)await tx.delete('bytes'+i);
    for(const key of ['pending','package','loading','staging','closing'])await tx.delete(key);
  });
}
