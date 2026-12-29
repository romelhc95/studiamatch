// Se ejecuta sobre el ESM ya compilado. Dobles sin acceso de red.
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
export async function testManual(Manual){
  assert.equal(typeof Manual.prototype.run,'function');
  assert(!('fetch' in Manual.prototype));
  const institution=randomUUID(),pair='1'.repeat(64),job=randomUUID(),origin='https://ejemplo.invalid';
  const since=Date.now(),approval=randomUUID(),proposal=randomUUID();
  const order={job,station:'FG1',actor:'2'.repeat(64),institution,pair,url:origin+'/lista'};
  const envelope=(kind,order)=>JSON.stringify({kind,since,until:since+60000,order});
  const cmd=envelope('run',order);
  const pin=raw=>createHash('sha256').update(raw).digest('hex');
  let calls=0;
  const env={CERT_INSTITUTION:institution,CERT_PAIR:pair,CERT_ORIGIN:origin,CERT_COMMAND:cmd,
    CERT_ORDER_SHA256:pin(cmd),CERT_FLOW:{run(raw){
      calls++;assert.equal(raw,cmd);return {job,status:200,proposal,candidates:[origin+'/ficha']};
    }}};
  function run(config={},instanceId=job,payload,attempt=1){
    return new Manual(null,{...env,...config}).run({instanceId,payload},{do:(_name,options,fn)=>{
      assert.equal(options.retries.limit,0);return fn({attempt});
    }});
  }
  const other={approve:async()=>{calls++;return approval;}};
  for(const test of [run({},randomUUID()),run({},job,'{}'),run({},job,{},2),
    run({CERT_ORDER_SHA256:pin('otra')}),run({CERT_ORIGIN_APPROVAL:other})])
    assert.equal((await test).state,'DENIED');
  assert.equal(calls,0);
  assert.deepEqual(await run(),{state:'PROPOSED',job,status:200,proposal,urls:[pin(origin+'/ficha')]});
  const decision=envelope('origin',{institution,pair,origin,proposal,approval});
  const custody={CERT_COMMAND:decision,CERT_ORDER_SHA256:pin(decision),CERT_FLOW:null,CERT_ORIGIN_APPROVAL:other};
  assert.equal((await run(custody,approval)).state,'APPROVED');
  assert.equal(calls,2);
  assert.equal((await run({CERT_FLOW:{run(){calls++;throw Error('corte');}}})).state,'UNCONFIRMED');
  assert.equal(calls,3);
}
