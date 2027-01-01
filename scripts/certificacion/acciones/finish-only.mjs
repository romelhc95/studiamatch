// Cron privado. Ningún paso de preparación, reserva ni activación.
import {check,revision} from './contrato.mjs';
import {groups} from './delivery.mjs';
import {complete,consistent} from './prepare.mjs';
import {packet,provenance,currentHead} from './packet.mjs';
import {verified} from './receiver.mjs';
import {components} from './promotion.mjs';

const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const legacy='02cd5f8618ad3fd4e0a9247314878caf2cfa1af8';
async function evidence(tx,pin){
  const {sha,tree,before,hash,versions}=pin;
  check(sha!=='6bfc11f9fe5cf3c9854e5714272dd1986b9a63bc');
  const stage=await tx.get('staging'),receipt=await tx.get('closing'),profile=await tx.get('profile');
  const stop=await tx.get('final-stop:'+sha),ready=await tx.get('ready');
  check(stage?.sha===sha&&stage.tree===tree&&stage.before===before&&stage.parent===before&&
    stage.target==='certification'&&stage.proof.hash===hash&&ready?.sha===before&&ready.target===stage.target&&
    /^[a-f0-9]{64}$/.test(ready.cut)&&revision(ready.tree)&&await tx.get('head')===before&&await tx.get('phase')===undefined&&
    await tx.getAlarm()===null&&await tx.get('continuation:'+sha)===undefined&&await tx.get('confirmation:'+sha)===undefined&&
    ['seal','close'].includes(stop?.phase)&&stop.reason==='github-403'&&stop.step==='head'&&
    stop.retry===false&&Number.isSafeInteger(stop.at)&&stop.at>=pin.from&&stop.at<pin.to);
  const meta=await complete(tx,stage,receipt,stop.phase);
  const cut=profile.CUT_SHA256;
  check(cut===receipt.cut&&Number.isSafeInteger(stage.until));
  let until=stage.until;
  const round=await tx.get('round:'+sha)??0;
  check(Number.isInteger(round)&&round>=0&&round<=3);
  const mandates=[];
  if(stop.phase==='seal'){
    for(let i=0;i<=round;i++){
      const m=await tx.get(i?'window:'+sha+':'+i:'recovery:'+sha);
      check(m?.cut===cut&&same(m.original,stage)&&(m.phase==='promote'||!i&&!round&&m.phase==='preflight')&&
        (m.round??0)===i&&Number.isSafeInteger(m.claimed)&&m.claimed>=until&&m.until===m.claimed+135000);
      until=m.until;
      mandates.push(m);
    }
  }else check(!round&&!await tx.get('recovery:'+sha));
  check(stop.at>=until-135000&&stop.at<until&&Date.now()>until);
  const returns=await tx.get('returns'),{prior,schema,account}=returns,modules={};
  for(const [group,names] of Object.entries(groups)){
    if(!names.length)continue;
    const items=await tx.get('receipt-'+group);
    check(Object.keys(items).length===names.length);
    for(const n of names){
      const item=items[n],base=prior[group][n];
      check(typeof item.version==='string'&&item.worker===base.worker&&item.previous===base.previous&&item.sha256===base.sha256&&
        item.version===versions[n]&&(item.previous!==item.version)===base.changed);
      modules[n]=item;
    }
  }
  const {run,until:original,parent,proof,...release}=stage;
  check(Object.keys(versions).length===6&&profile.CUT===JSON.stringify({...release,account,schema,modules}));
  if(sha===legacy){
    const start=Date.parse('2027-01-01T17:21:27Z');
    const first=await tx.get('read-stop:promote:'+sha),second=await tx.get('read-stop:continue:'+sha);
    for(const [i,fact] of [first,second].entries()){
      check(fact?.format===2+i&&fact.phase===(i?'continue':'promote')&&fact.retry===false&&
        ['github-403','github-forbidden','github-429','github-503'].includes(fact.category)&&
        Number.isSafeInteger(fact.at)&&Number.isSafeInteger(fact.notBefore)&&
        fact.at>=(i?mandates[0].claimed:stage.until-135000)&&fact.at<(i?mandates[0].until:stage.until)&&
        fact.notBefore>fact.at&&fact.notBefore<=mandates[i].claimed);
    }
    check(second.round===0&&second.cut===cut&&await tx.get('read-stop:continue:'+sha+':1')===undefined&&
      await tx.get('final-wait:'+sha)===undefined&&await tx.get('final-read:'+sha)===undefined);
    check(tree==='920588d71d88222705e1ac993451edd5cad9c505'&&before==='dafd9676d761b099e20e6d2e1c1a583a0f615efb'&&
      ready.tree==='ccf7f87fb20129f7ccd7aa7b191c1b32bd651cb6'&&stop.phase==='seal'&&round===1&&
      stop.at>=start&&stop.at<start+7000&&run==='53141092372'&&proof.build===164558782413&&proof.deposit===164559056758&&proof.run==='53141092403'&&proof.event==='push'&&
      hash==='f08b71ddf9b73ecf7c57bfbae39d504e73a1a27d95213ed89be636e9490945e4'&&
      schema.count===19&&schema.version==='20270101020019'&&schema.inventory==='24b47d8060c43695300a40ee4cf2f62f6c1e594a8481607af51e7d4bf31cf1f7'&&
      same(receipt.parts,['flows'])&&Object.entries(modules).every(([n,m])=>
        (m.version!==m.previous)===['routine-gateway','dispatch'].includes(n)));
  }
  return {stage,receipt,profile,stop,ready,mandates,returns,modules,meta};
}

export async function finishOnly(storage,env,read=fetch){
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&
    ['SEAL_SHA','CONTINUE_SHA','CONTINUE_GATEWAY_VERSION','RECOVER_SHA','RECHECK_TREE'].every(k=>env[k]===undefined));
  const pin=JSON.parse(env.FINAL_ONLY),{sha,tree,before,from,to,expires}=pin;
  const key='final-only:'+sha;
  const now=Date.now();
  check([sha,tree,before].every(revision)&&[from,to,expires].every(Number.isSafeInteger)&&
    from<to&&to-from<=10000&&to<=now&&expires<=now+86400000);
  const claim=await storage.transaction(async tx=>{
    const prev=await tx.get(key);
    if(now>=expires||prev&&(prev.state!=='wait'||prev.next>now||prev.pin!==env.FINAL_ONLY))return;
    const snapshot=await evidence(tx,pin);
    const ticket={pin:env.FINAL_ONLY,state:'checking',attempt:(prev?.attempt??0)+1,cut:snapshot.receipt.cut};
    check(!prev||prev.cut===ticket.cut);
    await tx.put(key,ticket);
    return {ticket,snapshot};
  });
  if(!claim)return;
  const {ticket,snapshot}=claim,{stage,receipt,profile,modules,meta}=snapshot;
  let next;
  const get=async(url,opts)=>{
    check(url.startsWith('https://api.github.com/')&&(opts.method??'GET')==='GET');
    const r=await read(url,opts);
    if(r.status===403&&r.headers.get('x-ratelimit-remaining')==='0'){
      next=Math.max(Date.now()+180000,Date.now()+1000*Number(r.headers.get('retry-after')??0),
        1000*Number(r.headers.get('x-ratelimit-reset')??0)+1000);
      throw Error('Cuota');
    }
    return r;
  };
  try{
    const item=await packet(storage,get);
    check(item?.sha===sha&&item.tree===tree&&item.before===before&&same(item.proof,stage.proof)&&
      Object.keys(modules).every(n=>modules[n].sha256===item.modules[n].sha256));
    await provenance(item,env.PIPELINE_SHA256,get);
    const chain=await verified(stage.run,env,get,before);
    const {commit,pr,r,files}=chain;
    check(commit.sha===sha&&commit.tree.sha===tree&&chain.before===before&&r.run_attempt===1&&
      pr.head.repo.full_name===r.repository.full_name&&commit.parents.length===2&&pr.base.sha===before&&pr.head.sha===commit.parents[1].sha&&
      (sha!==legacy||pr.number===57&&pr.head.sha==='fabf463fa118b9d043ea345a8b7ae8642007db36')&&
      same(components('develop',files.flatMap(f=>f.previous_filename?[f.previous_filename,f.filename]:[f.filename]))
        .filter(k=>k!=='pages'),receipt.parts));
    check(await consistent(env,receipt,profile)&&await currentHead(get)===sha);
  }catch{
    const wait=Number.isSafeInteger(next)&&next<expires&&ticket.attempt<4;
    await storage.transaction(async tx=>{
      check(same(await tx.get(key),ticket));
      await tx.put(key,wait?{...ticket,state:'wait',next}:{...ticket,state:'held'});
    });
    console.warn('Cierre privado',wait?'cuota':'detenido');
    return;
  }
  await storage.transaction(async tx=>{
    check(same(await tx.get(key),ticket)&&same(snapshot,await evidence(tx,pin))&&Date.now()<expires);
    await tx.put(key,{...ticket,state:'done',at:Date.now()});
    await tx.put('ready',receipt);
    await tx.put('head',sha);
    for(let i=0;i<meta.count;i++)await tx.delete('bytes'+i);
    for(const k of ['pending','package','loading','staging','closing'])await tx.delete(k);
  });
}
