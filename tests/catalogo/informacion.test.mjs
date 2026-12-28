import test from 'node:test';
import assert from 'node:assert/strict';
import { requestInformation, dispatchInformation } from '../../web/scripts/informacion.mjs';
import { informationQueue } from '../../admin/cloudflare/information-queue.mjs';

const origin='https://ensayo.invalid';
const reference='ab'.repeat(32);
const data={reference,email:'visita@example.invalid',consent:'informacion-v1'};
const make=(body=data, headers={})=>new Request(origin+'/api/informacion',{
  method:'POST',body:typeof body==='string'?body:JSON.stringify(body),
  headers:{origin,'Content-Type':'application/json','CF-Connecting-IP':'127.0.0.1',...headers},
});
function lab() {
  let id, committed=false;
  const calls=[];
  const results={};
  const port={
    quota:async()=>true,
    async record(input) {
      assert.deepEqual(input.offer,{reference});
      assert.equal(input.email,data.email);
      assert.equal(input.consent,data.consent);
      committed=true;
      return id ??= input.id;
    },
    async claim(k) {
      if (results[k.audience]) return;
      results[k.audience]='sending';
      return {...k,received:100,until:200,...k.audience==='requester'?{email:data.email}:{}};
    },
    async finish(k) {
      assert.equal(k.id,id);
      assert.equal(results[k.audience],'sending');
      assert.equal(k.ack===null,k.delivery==='uncertain');
      results[k.audience]=k.delivery;
    },
  };
  const env={INFORMATION:port,RESEND_API_KEY:'ejemplo-aislado',INFORMATION_FROM:'aviso@example.invalid',
    INFORMATION_ADMIN:'cola@example.invalid'};
  const transport=async (url,opts)=>{
    assert.equal(committed,true);
    assert.equal(url,'https://api.resend.com/emails');
    assert.equal(opts.method,'POST');
    assert.equal(opts.redirect,'error');
    assert.equal(opts.credentials,'omit');
    assert.equal(opts.headers.Authorization,'Bearer '+env.RESEND_API_KEY);
    const key=opts.headers['Idempotency-Key'];
    const admin=key.endsWith('/admin');
    assert.equal(key,'information/'+id+(admin?'/admin':'/requester'));
    assert.ok(!calls.includes(key));
    assert.deepEqual(JSON.parse(opts.body),{from:env.INFORMATION_FROM,subject:'Solicitud de información',
      to:[admin?env.INFORMATION_ADMIN:data.email],text:admin?'Hay una nueva solicitud de información en cola':
        'Recibimos tu solicitud de información. Un asesor se pondrá en contacto contigo'});
    calls.push(key);
    return Response.json({id:crypto.randomUUID()});
  };
  return {env,port,transport,calls,results,
    post:(req=make(),send=transport)=>requestInformation(req,env,x=>x===reference?{reference}:null,send,()=>110),
    resume:(time=130)=>dispatchInformation(env,id,transport,()=>time)};
}

test('dos clics, registro confirmado y un POST aislado por destinatario',async()=>{
  const l=lab();
  const replies=await Promise.all([l.post(),l.post()]);
  for (const r of replies) {
    assert.equal(r.status,201);
    assert.match(r.headers.get('cache-control'),/no-store/);
    assert.deepEqual(await r.json(),{registered:true});
  }
  await l.resume();
  assert.equal(l.calls.length,2);
  assert.deepEqual(l.results,{admin:'accepted',requester:'accepted'});
});
test('sin configuración, autorización, cuota, referencia o COMMIT no hay correos',async()=>{
  const l=lab();
  const missing=make();
  missing.headers.delete('origin');
  assert.equal((await l.post(missing)).status,403);
  for(const h of [{origin:'null'},{origin:'https://otro.invalid'},{cookie:'x'},{authorization:'x'},{'sec-fetch-site':'cross-site'}])
    assert.equal((await l.post(make(data,h))).status,403);
  for (const b of [{email:'a,b@c.test'},{email:'a@x.test\r\nb@x.test'},{email:'a'.repeat(1100)},
    {consent:false},{consent:null},{message:'x'},{reference:1},{to:'otro@example.invalid'}])
    assert.equal((await l.post(make({...data,...b}))).status,400);
  assert.equal((await l.post(make('{"email":"a",'+JSON.stringify(data).slice(1)))).status,400);
  assert.equal((await l.post(make({...data,reference:'a'.repeat(64)}))).status,409);
  l.port.record=()=>{throw Error('Sin confirmación');};
  assert.equal((await l.post()).status,503);
  l.port.quota=async()=>false;
  assert.equal((await l.post()).status,429);
  delete l.env.RESEND_API_KEY;
  assert.equal((await l.post()).status,503);
  assert.equal(l.calls.length,0);
});
test('fallo de reserva parcial permite reclamar solo queued, sin repetir el aceptado',async()=>{
  const l=lab(), claim=l.port.claim;
  l.port.claim=async k=>{if(k.audience==='admin')throw Error();return claim(k);};
  assert.equal((await l.post()).status,201);
  assert.deepEqual(l.results,{requester:'accepted'});
  l.port.claim=claim;
  await l.resume();
  assert.equal(l.calls.length,2);
  assert.deepEqual(l.results,{requester:'accepted',admin:'accepted'});
});
test('pérdida de acuse, fuera de ventana o intento vencido nunca reenvían',async()=>{
  const l=lab();
  await l.post(make(),async (...args)=>{await l.transport(...args);throw Error();});
  assert.deepEqual(l.results,{admin:'uncertain',requester:'uncertain'});
  await l.resume(); await l.resume(86400100);
  assert.equal(l.calls.length,2);
  for(const now of [200,86400100]) {
    const run=lab(), claim=run.port.claim;
    run.port.claim=async()=>null;
    await run.post();
    run.port.claim=claim;
    await run.resume(now);
    assert.equal(run.calls.length,0);
  }
});
test('Admin exige MFA, rol y continuidad de sesión y filtra los datos de salida',async()=>{
  const auth={role:'admin',subject:'a',session:'s',aal:'aal2'};
  let count=0;
  const read=async()=>{count++;return [{course:'<curso>',email:data.email,internal:'privado'}];};
  for(const change of [{role:'reader'},{aal:'aal1'},{subject:''},{session:''}])
    await assert.rejects(informationQueue(()=>({...auth,...change}),read));
  assert.equal(count,0);
  for(const change of [{role:'reader'},{subject:'b'},{session:'otra'},{aal:'aal1'}]){
    let first=true;
    await assert.rejects(informationQueue(()=>first?(first=false,auth):{...auth,...change},read));
  }
  const view=await informationQueue(()=>auth,read);
  assert.ok(view.includes('&lt;curso&gt;') && view.includes(data.email) && !view.includes('privado'));
});
