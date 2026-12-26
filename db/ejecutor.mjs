import { createHash } from 'node:crypto';

const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const requireOK = (ok,reason) => { if (!ok) throw new Error('Migraciones: '+reason); };

// Aggregate commitments only. The snapshots are separate from the new version ledger.
export const histories = Object.freeze({
  develop: Object.freeze({
    target:'Free', count:85, last:'20261225020219',
    versions:'d8d3a5642ebdf5646219f58cd383dcfaeb179293e4ba41a54350deae3c81cb58',
    pairs:'d97c2dc8933341edae2599f2a4f2ec9087eca21cfd2c6836ba9acb5013a7395d',
  }),
  main: Object.freeze({
    target:'Pro', count:26, last:'20261223183801',
    versions:'d886a975489f0840ca1d85fe98a31f33243f19eabd23052c27f23ca71fb442f3',
    pairs:'6f6ef70bd3802c3b61780d5694b4bcc04d176163c88ab86b0a0b4722d5d66383',
  }),
});
export function fingerprint(rows) {
  requireOK(Array.isArray(rows) && rows.length > 0,'historial ausente');
  const ids = rows.map(({v,h},i) => {
    requireOK(typeof v === 'string' && /^\d{14}$/.test(v) && (!i || rows[i-1].v < v) &&
      typeof h === 'string' && /^[a-f0-9]{64}$/.test(h),'historial inválido');
    return v;
  });
  return {
    count:ids.length, last:ids.at(-1), versions:digest(ids.join(',')),
    pairs:digest(JSON.stringify(rows.map(({h,v})=>({h,v})))+'\n'),
  };
}

// Only additive tables with an unambiguous, empty predecessor and a simple inverse.
// Unsupported SQL is rejected rather than passed to a second executor.
export function change(entry, up, down) {
  requireOK(typeof entry?.version==='string' && /^\d{14}_[a-z][a-z0-9_]{0,47}$/.test(entry.version),
    'versión inválida');
  const match = /^CREATE TABLE public\.([a-z][a-z0-9_]{0,47})\s*\(([^()]*)\);$/.exec(up.trim());
  requireOK(match && !match[1].startsWith('lab_') && down.trim()==='DROP TABLE public.'+match[1]+';' &&
    digest(up) === entry.up && digest(down) === entry.down,'subida o retorno no verificable');
  const names = new Set();
  const columns = match[2].split(',').map((field,i) => {
    const parts = /^([a-z][a-z0-9_]{0,47})\s+(int|integer|bigint|boolean|uuid)$/.exec(field.trim());
    requireOK(parts && !names.has(parts[1]),'columna no admitida');
    names.add(parts[1]);
    return [i+1,parts[1],parts[2] === 'int' ? 'integer' : parts[2],false,false,'','',false,0,null];
  });
  return {entry,table:match[1],columns,up,down};
}

export function deltaFor(baseline, entries) {
  return digest(JSON.stringify([baseline,entries]));
}

export function versionDelta(scope,index) {
  return deltaFor(scope.baseline,scope.changes.slice(0,index+1).map(item=>item.entry));
}

export function targetPlan(branch, entries) {
  const base = histories[branch];
  requireOK(Object.hasOwn(histories,branch) &&
    entries.every(e=>e.version.slice(0,14)>base.last),'rama o versión anterior al inventario');
  return {target:base.target, count:base.count, baseline:base.pairs, versions:entries.length};
}

export function contract(change, owner) {
  return {
    relation:['public',change.table,'r','p',owner,false,false,false,null,null,0,'heap'],
    columns:change.columns, constraints:[], indexes:[], triggers:[],
  };
}

export function forecast(scope, state) {
  const {branch,base,changes,owner} = scope;
  requireOK(Object.hasOwn(histories,branch) &&
    (scope.mode==='PG17-LAB' || (scope.mode==='protected' && same(base,histories[branch]))) &&
    /^[a-f0-9]{64}$/.test(scope.baseline) && changes.every((item,i)=>
      item.entry.version.slice(0,14)>(i===0 ? base.last : changes[i-1].entry.version.slice(0,14))) &&
    new Set(changes.map(item=>item.table)).size===changes.length &&
    typeof owner==='string' && owner.length>0 && changes.every(item=>same(change(item.entry,item.up,item.down),item)) &&
    scope.delta===deltaFor(scope.baseline,changes.map(item=>item.entry)), 'plan alterado');
  const actual = fingerprint(state.history);
  requireOK(state.target === base.target && histories[branch].target === base.target &&
    Object.keys(actual).every(key=>actual[key]===base[key]),'deriva histórica o de destino');
  const active = state.versions.length;
  requireOK(active<=changes.length && state.objects.length===changes.length,'registro incompleto');
  const events = [];
  for (const [i, item] of changes.entries()) {
    const {entry} = item;
    const object = state.objects[i];
    if (i < active) {
      requireOK(same(state.versions[i],[entry.version,entry.up,entry.down]) &&
        object.identity && same(object.identity,object.bound) &&
        same(object.contract,contract(item,owner)),'deriva de esquema, identidad o versión');
      events.push(['apply',entry.version,versionDelta(scope,i),base.pairs]);
    } else {
      requireOK(object.contract === null && object.identity === null,'objeto imprevisto');
    }
  }
  const returned = state.events.length>active;
  if (returned) {
    // Return in reverse order. The retained audit prevents a new application.
    const total = (state.events.length+active)/2;
    requireOK(Number.isInteger(total) && total<=changes.length,'retorno incompleto');
    for (let i=active;i<total;i++) {
      requireOK(state.objects[i].bound,'identidad de retorno ausente');
      events.push(['apply',changes[i].entry.version,versionDelta(scope,i),base.pairs]);
    }
    for (let i=total-1;i>=active;i--) events.push(['revert',changes[i].entry.version,versionDelta(scope,i),base.pairs]);
  }
  requireOK(same(events,state.events) && state.objects.slice((state.events.length+active)/2)
    .every(obj=>obj.bound===null),'deriva de recibo');
  return {target:base.target, active, pending:changes.length-active,
    status:returned?'reverted':active===changes.length?'omit':'pending'};
}

// A protected caller owns both the authorization pin and the transaction port.
// This module has no provider client, credentials, CLI or workflow write entry.
export function execute(scope, port, request, trust, now) {
  const {branch,base,changes,delta} = scope;
  const {action,version,authorization} = request;
  const apply = action==='apply';
  requireOK((apply || action==='revert') && authorization && trust &&
    (scope.mode==='PG17-LAB' || (scope.mode==='protected' && trust.protected === true)) &&
    trust.exclusive === true && trust.mode===scope.mode && authorization.mode===scope.mode &&
    trust.pin === digest(JSON.stringify(authorization)) &&
    authorization.phase==='write' && authorization.approved===true &&
    authorization.branch===branch && authorization.target===base.target &&
    authorization.action===action && authorization.version===version && authorization.owner===scope.owner &&
    authorization.delta===delta && authorization.baseline===base.pairs &&
    Number.isSafeInteger(now) && Number.isSafeInteger(authorization.issuedAt) &&
    Number.isSafeInteger(authorization.expiresAt) && authorization.issuedAt<=now &&
    now<authorization.expiresAt,'autorización ausente, ajena o caducada');
  const before = port.read(scope);
  const prior = forecast(scope,before);
  const index = apply ? prior.active : prior.active-1;
  const item = changes[index];
  requireOK(item && item.entry.version===version && (!apply || prior.status==='pending'),
    'versión duplicada, fuera de orden o revertida');
  if ((apply && branch==='main') || (!apply && branch==='develop')) {
    const other = port.other(scope);
    requireOK(other.branch===(apply?'develop':'main') && other.delta===delta && other.mode===scope.mode &&
      same(other.changes,changes),'destino asociado discordante');
    const proof = forecast(other,port.read(other));
    requireOK(apply ? proof.status==='omit' : proof.active===0,'falta Free o retorno previo de Pro');
  }
  let ack = 'confirmed';
  try {
    port.transact(scope,before,index,action);
  } catch (error) {
    if (error.code!=='EPIPE' && error.code!=='ETIMEDOUT') throw error;
    ack = 'reconciled';
  }
  const fresh = port.read(scope);
  const result = forecast(scope,fresh);
  requireOK(result.active===prior.active+(apply?1:-1) && fresh.events.length===before.events.length+1 &&
    same(fresh.events.slice(0,-1),before.events) &&
    fresh.objects.every((obj,i)=>i===index || same(obj,before.objects[i])) &&
    (apply || same(fresh.objects[index].bound,before.objects[index].bound)), 'recibo inconcluso');
  return {...result,action,ack};
}
