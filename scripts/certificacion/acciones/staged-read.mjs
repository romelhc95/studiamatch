// Solo lectura del montaje. Nunca recibe un Grant ni llama a Stage o Activate.
import {check,revision,whole,exact} from './contrato.mjs';
import {groups,digest} from './delivery.mjs';
import {packet,provenance,currentHead} from './packet.mjs';
import {verified} from './receiver.mjs';

const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const gateway='routine-gateway';
async function snapshot(tx,sha){
  check(await tx.get('loading')==='flows'&&await tx.getAlarm()===null);
  for(const key of ['phase','pending','closing','checked','receipt-flows','receipt-admin',
    ...['recovery','continuation','confirmation','round','normal-wait','deferred','final-stop','final-wait',
      'read-stop:promote','read-stop:continue'].map(k=>k+':'+sha)])check(await tx.get(key)===undefined);
  const result={};
  for(const k of ['head','ready','profile','staging','package','returns','receipt-services']){
    result[k]=await tx.get(k);check(result[k]);
  }
  return result;
}

export async function stagedRead(storage,env,read){
  const {RECOVER_SHA:sha,STAGED_TREE:tree,STAGED_GATEWAY_VERSION:version}=env;
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&revision(sha)&&revision(tree)&&
    typeof version==='string'&&['CONTINUE_SHA','CONTINUE_GATEWAY_VERSION','RECHECK_TREE','SEAL_SHA','FINAL_ONLY']
      .every(k=>env[k]===undefined));
  const key='recovery:'+sha;
  if(await storage.get(key)||await storage.getAlarm()!==null)return;
  const first=await storage.transaction(tx=>snapshot(tx,sha));
  const {head,ready,profile,staging:s,returns:{prior,account,schema}}=first;
  const {run,until,parent,proof,...order}=s;
  check(s.sha===sha&&s.tree===tree&&s.target===env.TARGET&&revision(head)&&s.before===head&&parent===head&&
    whole(run)&&Number.isSafeInteger(until)&&until>0&&until<=Date.now()&&ready.sha===head&&
    ready.target===s.target&&revision(ready.tree)&&ready.cut===profile.CUT_SHA256&&await digest(profile.CUT)===ready.cut);
  const old=JSON.parse(profile.CUT);
  check(old.account===account&&old.target===s.target&&old.sha===head&&old.tree===ready.tree);
  exact(old.modules,Object.values(groups).flat());
  const item=await packet(storage,read);
  check(item?.sha===sha&&item.tree===tree&&item.before===head&&same(item.proof,proof)&&proof.event==='push');
  await provenance(item,env.PIPELINE_SHA256,read);
  const {commit,r}=await verified(run,env,read,head,null);
  check(commit.sha===sha&&commit.tree.sha===tree);
  const live=await env.DATABASE.observe();
  check(live.account===account&&/^[a-f0-9]{64}$/.test(schema.observation)&&
    same({...live.schema,observation:schema.observation},schema));
  const modules={};
  let candidate;
  exact(prior,['services','flows','admin']);
  for(const k of ['services','flows','admin']){
    const port=env[k.toUpperCase()],names=groups[k];
    const artifacts=Object.fromEntries(names.map(n=>[n,item.modules[n]]));
    const result=k==='flows'?await port.observe(order,artifacts,version,until):{records:await port.inspect(order,artifacts)};
    check(same(result.records,prior[k]));
    if(k==='flows')candidate=result.candidate;
    for(const name of names){
      const {worker,previous,changed,oldHash,sha256}=result.records[name],base=old.modules[name];
      check(worker===base.worker&&previous===base.version&&oldHash===base.sha256&&
        sha256===item.modules[name].sha256&&changed===(name===gateway)&&sha256===oldHash);
      modules[name]={worker,previous,version:changed?version:previous,sha256,settings:changed?candidate.settings:base.settings};
    }
  }
  check(same(first['receipt-services'],{panel:modules.panel,site:modules.site})&&await currentHead(read)===sha);
  const CUT=JSON.stringify({...order,account,schema,modules}),cut=await digest(CUT);
  return storage.transaction(async tx=>{
    if(await tx.get(key))return;
    check(same(first,await snapshot(tx,sha)));
    const claimed=Date.now();
    await tx.put(key,{original:s,phase:'flows',cut,claimed,until:claimed+135000,attempt:r.run_attempt,
      candidate,version,previous:profile});
    await tx.put('profile',{CUT,CUT_SHA256:cut});
    await tx.put('phase','verify');
    await tx.setAlarm(claimed+1000);
    return true;
  });
}
