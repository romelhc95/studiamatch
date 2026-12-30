// Puerto privado exclusivo. Una reserva SQLite por plan, un único run y un efecto por ordinal.
import {DurableObject,WorkflowEntrypoint} from 'cloudflare:workers';
import {nextCommand,hash} from '../night.mjs';
import {revision,check,whole,actions,schools} from './contrato.mjs';

const slot='pilot-014';
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const types=['ecommerce','spa_js_heavy','traditional_ssr'];
export function tagFor(pin,commit){
  check(hex(pin)&&revision(commit));
  return 'cert-fg-014-'+hash('actions-014/v1\n'+commit+'\n'+pin).slice(0,32);
}
function signal(env,id){
  const names=Object.keys(env).sort().join(',');
  check(['COMMIT,COORDINATOR,IMMEDIATE,NIGHT,ONCE,WITNESS','COMMIT,COORDINATOR,NIGHT,ONCE,WITNESS'].includes(names));
  const match=typeof id==='string'&&/^go014-([a-f0-9]{32})-([1-9][0-9]{0,18})-(0[1-9]|1[0-8])$/.exec(id);
  check(match&&tagFor(env.NIGHT,env.COMMIT).endsWith(match[1])&&whole(match[2]));
  return {run:match[2],n:Number(match[3])};
}
function validate(plan,pin,count){
  // En 014 el modo solo lo fija night_control del Panel firmado con MFA.
  // El testigo no devuelve el JWT ni la firma humana. PG revalida rol al consumir.
  check(plan.digest===pin&&plan.mode==='now'&&['running','closed','revoked','expired'].includes(plan.state)&&
    [plan.human,plan.operator,plan.verifier,plan.target].every(hex)&&
    new Set([plan.human,plan.operator,plan.verifier]).size===3&&
    Date.parse(plan.starts)<=Date.now()&&Date.parse(plan.ends)-Date.parse(plan.starts)===14400000&&
    plan.cases.length===3&&types.every(type=>plan.cases.some(x=>JSON.parse(x.recipe)[1].reader.type===type))&&
    new Set(plan.cases.map(x=>x.institution)).size===3&&
    plan.history.length===count&&plan.steps===count&&plan.history.every(r=>
      r.recorded===true&&r.consumed&&hex(r.digest)&&actions.includes(r.action))&&
    new Set(plan.history.map(x=>x.digest)).size===count);
  return hash(JSON.stringify([pin,plan.target,plan.human,plan.operator,plan.verifier,plan.starts,plan.ends,
    plan.cases.map(x=>[x.institution,x.pair,x.extractor]),
    plan.history.map(x=>[x.ref,x.institution,x.action,x.digest,x.consumed])]));
}

export class Once extends DurableObject {
  async pulse(id){
    const e=this.env,s=this.ctx.storage;
    const {run,n}=signal(e,id);
    check(arguments.length===1&&this.ctx.id.toString()===e.ONCE.idFromName(slot).toString());
    const pin=e.NIGHT;
    const old=s.kv.get(slot);
    check(old?old.pin===pin&&old.run===run&&old.n+1===n&&old.status==='continue':n===1);
    const before=await e.WITNESS.read(pin);
    const previous=validate(before,pin,n-1);
    check(old?previous===old.receipt:before.state==='running'&&before.active===0);
    const doc=nextCommand(before);
    check(doc);
    const institution=doc.action?doc.institution:doc.order.institution;
    const item=before.cases.find(x=>x.institution===institution);
    const school=schools[types.indexOf(JSON.parse(item.recipe)[1].reader.type)];
    const operation=doc.action??(doc.kind==='origin'?'origin':doc.order.station);
    check(school&&actions.includes(operation)&&before.active===(operation==='enable'?0:1)&&
      (operation==='disable'||
      (before.state==='running'&&Date.parse(before.ends)>Date.now())));
    s.transactionSync(()=>{
      const current=s.kv.get(slot);
      check(current?current.run===run&&current.pin===pin&&current.n===n-1&&
        current.status==='continue'&&current.receipt===previous:n===1);
      s.kv.put(slot,{run,pin,n,status:'uncertain'});
    });
    await s.sync();
    check(await e.COORDINATOR.advance()==='RECORDED');
    const after=await e.WITNESS.read(pin);
    const receipt=validate(after,pin,n);
    check(previous===validate({...after,steps:n-1,history:after.history.slice(0,-1)},pin,n-1));
    const last=after.history.at(-1);
    check(last.action===operation&&last.institution===institution&&
      after.active===(operation==='disable'?0:1));
    const complete=after.state==='closed'&&after.active===0&&after.cases.every(c=>
      after.history.some(r=>r.action==='disable'&&r.institution===c.institution));
    // Aún puede corresponder un cierre compensatorio del único par abierto.
    const end=complete?'complete':(after.state==='running'||after.active===1)?'continue':'stopped';
    s.kv.put(slot,{run,pin,n,status:end,receipt});
    await s.sync();
    return {n,school,operation,end};
  }
}
export class Immediate extends WorkflowEntrypoint {
  async run(event,step){
    signal(this.env,event.instanceId);
    const args=event.payload;
    check(args===undefined||(args!==null&&typeof args==='object'&&
      Object.getPrototypeOf(args)===Object.prototype&&Object.keys(args).length===0));
    return step.do('efecto-unico',{retries:{limit:0,delay:'1 second',backoff:'constant'},timeout:'2 minutes'},async ctx=>{
      try{
        check(ctx?.attempt===1);
        return await this.env.ONCE.getByName(slot).pulse(event.instanceId);
      }catch{return {stopped:true};}
    });
  }
}
