import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash,createHmac,randomBytes,randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {certificationTarget} from '../../admin/cloudflare/targets.mjs';
import {database as strict,version,project} from '../../scripts/certificacion/services/https.mjs';
import {certificationVersion,transportVersion} from '../../db/free-nueva.mjs';
import {panelPort,enrolPort,sitePort} from '../../scripts/certificacion/ports.mjs';

const source=new URL('../../scripts/certificacion/services/https.mjs',import.meta.url);
const hash=s=>createHash('sha256').update(s).digest('hex');
const apikey='sb_publishable_'+randomBytes(24).toString('base64url');
// La copia en memoria fija solo el pin sintético. El cliente conserva la ruta de destino.
const fixture=readFileSync(source,'utf8').replace("'./identity.mjs'","'"+new URL('./identity.mjs',source).href+"'")
  .replace("'../../../admin/cloudflare/targets.mjs'","'"+new URL('../../../admin/cloudflare/targets.mjs',source).href+"'")
  .replace('certificationTarget.keyPin',JSON.stringify(hash(apikey)));
const {database}=await import('data:text/javascript;base64,'+Buffer.from(fixture).toString('base64'));
const config=scope=>({CERT_SERVICE:scope,CERT_VERSION:version,CERT_AUTH_PUBLICABLE:apikey,
  CERT_HTTPS_KEY:randomBytes(32).toString('hex'),CERT_DB_WITNESS:randomBytes(32).toString('hex')});
const scopes=['enrol','panel','approve','flow','site','night'];
const addr='https://'+certificationTarget.project+'.supabase.co/rest/v1/rpc/sm_';
function mock(t,send){
  const original=globalThis.fetch;
  t.after(()=>{globalThis.fetch=original;});
  globalThis.fetch=send;
}
function ack(url,q,patch={},options={}){
  const r=Response.json({nonce:q.nonce,version,scope:q.scope,value:true,...patch},options);
  Object.defineProperty(r,'url',{value:url});
  return r;
}
test('008 montaje limitado, cierre sin credenciales y sin transporte alternativo',t=>{
  let calls=0;
  mock(t,()=>{calls++;throw Error();});
  const e=config('site');
  assert.equal(version,transportVersion);
  assert.notEqual(version,certificationVersion);
  assert.throws(()=>strict(e,'site'));
  for(const patch of [{CERT_SERVICE:'flow'},{CERT_VERSION:'20261228144341'},{CERT_HTTPS_KEY:null},
    {CERT_AUTH_PUBLICABLE:''},{CERT_DB_WITNESS:''},{CERT_DB_POLICY:{}},{CERT_HYPERDRIVE_SITE:{}},
    {CERT_HTTPS_URL:'https://otro.invalid'},{PGHOST:'localhost'},{DATABASE_URL:'otro'}])
    assert.throws(()=>database({...e,...patch},'site'));
  assert.equal(calls,0);
});
test('seis sondas, ámbito y firma propia sin JWT anónimo ni SQL transportado',async t=>{
  const seen=new Set();
  let reply;
  mock(t,(url,init)=>reply(url,init));
  for(const scope of scopes){
    const e=config(scope);
    reply=async(url,init)=>{
      assert.equal(url,addr+scope);
      assert.equal(init.method,'POST');
      assert.equal(init.redirect,'error');
      assert.equal(init.cache,'no-store');
      assert.equal(init.credentials,'omit');
      assert.ok(init.signal instanceof AbortSignal);
      assert.deepEqual(init.headers,{apikey,'Content-Type':'application/json','Content-Profile':'public',Accept:'application/json'});
      const {body,signature}=JSON.parse(init.body),q=JSON.parse(body);
      assert.equal(signature,createHmac('sha256',Buffer.from(e.CERT_HTTPS_KEY,'hex')).update('sm-https-008-v1\n'+body).digest('hex'));
      assert.deepEqual(q,{op:'ready',version,scope,target:e.CERT_DB_WITNESS,nonce:q.nonce,iat:q.iat,args:[]});
      seen.add(q.nonce);
      return ack(url,q);
    };
    const db=database(e,scope);
    assert.equal(await db.ready(),version);
    await assert.rejects(db.query('SELECT 1',[]));
  }
  assert.equal(seen.size,6);
});
test('usuario verificado por llamada, sesión, sujeto y MFA en Panel y complete',async t=>{
  const subject=randomUUID(),session=randomUUID(),now=Math.floor(Date.now()/1000);
  const context=patch=>({session,subject,token:'test.'+Buffer.from(JSON.stringify({iss:'https://'+project+'.supabase.co/auth/v1',
    sub:subject,session_id:session,aud:'authenticated',role:'authenticated',aal:'aal2',exp:now+60,
    amr:[{method:'totp',timestamp:now}],...patch})).toString('base64url')+'.test'});
  const valid=context({}),received=[];
  mock(t,async(url,init)=>{
    const q=JSON.parse(JSON.parse(init.body).body);
    assert.ok(!init.body.includes(valid.token));
    if(q.args[0]==='sent'){
      assert.equal(init.headers.Authorization,undefined);
      assert.equal(q.session,undefined);
    }else{
      assert.equal(init.headers.Authorization,'Bearer '+valid.token);
      assert.equal(q.session,hash(session));
    }
    received.push(q.op);
    return ack(url,q);
  });
  const panel=panelPort(database(config('panel'),'panel'));
  const enrol=enrolPort(database(config('enrol'),'enrol'));
  const action=ctx=>panel.command(JSON.stringify({actor:subject,sessionProof:hash(session)}),'test',ctx);
  for(const bad of [undefined,context({sub:randomUUID()}),context({session_id:randomUUID()}),context({aal:'aal1'}),
    context({exp:now-1}),context({amr:[]}),context({iss:'https://otro.invalid'})]){
    await assert.rejects(action(bad));
    await assert.rejects(enrol('complete',{subject},bad));
  }
  await action(valid);
  await enrol('complete',{subject},valid);
  await enrol('sent',{subject});
  assert.deepEqual(received,['panel_command','enrol','enrol']);
});
test('Panel conserva AAL2 después de cinco minutos, el alta requiere TOTP reciente',async t=>{
  const subject=randomUUID(),session=randomUUID(),now=Math.floor(Date.now()/1000);
  const panel=panelPort(database(config('panel'),'panel'));
  const enrol=enrolPort(database(config('enrol'),'enrol'));
  const ops=[];
  mock(t,async(url,init)=>{
    const q=JSON.parse(JSON.parse(init.body).body);
    ops.push(q.op);
    return ack(url,q);
  });
  for(const age of [290,301,600,-60]){
    const timestamp=now-age;
    const claims={iss:'https://'+project+'.supabase.co/auth/v1',sub:subject,session_id:session,
      role:'authenticated',aud:'authenticated',aal:'aal2',exp:now+600,amr:[{method:'totp',timestamp}]};
    const ctx={session,subject,token:'test.'+Buffer.from(JSON.stringify(claims)).toString('base64url')+'.test'};
    const command=panel.command(JSON.stringify({actor:subject,sessionProof:hash(session)}),'test',ctx);
    if(age<0)await assert.rejects(command);else await command;
    const complete=enrol('complete',{subject,verified:timestamp},ctx);
    if(age===290)await complete;else await assert.rejects(complete);
  }
  assert.deepEqual(ops,['panel_command','enrol','panel_command','panel_command']);
});
test('un POST aunque falte el acuse, cambie destino, versión, forma o tamaño',async t=>{
  const db=database(config('site'),'site');
  let calls=0,answer;
  mock(t,(url,init)=>{calls++;return answer(url,JSON.parse(JSON.parse(init.body).body));});
  for(answer of [
    ()=>{throw Error('texto externo');},(url,q)=>ack(url+'x',q),(url,q)=>ack(url,q,{scope:'flow'}),
    (url,q)=>ack(url,q,{nonce:randomUUID()}),(url,q)=>ack(url,q,{extra:1}),(url,q)=>ack(url,q,{version:'007'}),
    (url,q)=>ack(url,q,{value:'x'.repeat(1050000)}),(url,q)=>ack(url,q,{},{status:503}),
    (url,q)=>ack(url,q,{},{headers:{'Preference-Applied':'tx=rollback'}}),
    (url,q)=>ack(url,q,{},{headers:{location:url}})]){
    const before=calls;
    await assert.rejects(sitePort(db).current(randomUUID()),/sin confirmar/);
    assert.equal(calls,before+1);
  }
  const before=calls;
  await assert.rejects(sitePort(db).current('x'.repeat(65536)));
  assert.equal(calls,before);
});

test('014 solo custodia lee y propone por HTTPS, sin SQL o reenvío ante pérdida',async t=>{
  const night=database(config('night'),'night'),pin=hash(randomUUID());
  for(const role of scopes.filter(x=>x!=='night')){
    const db=database(config(role),role);
    assert.equal(db.read,undefined);
    assert.equal(db.propose,undefined);
  }
  const seen=[];
  mock(t,(url,init)=>{
    assert.equal(url,addr+'night');
    const q=JSON.parse(JSON.parse(init.body).body);
    assert.equal(q.scope,'night');
    assert.equal(q.args[0],pin);
    seen.push(q.op);
    if(q.op==='read')return ack(url,q,{value:{digest:pin}});
    throw Error('Corte de ensayo');
  });
  assert.deepEqual(await night.read(pin),{digest:pin});
  await assert.rejects(night.propose(pin,'{}',{}),/sin confirmar/);
  await assert.rejects(night.query('SELECT 1',[]));
  assert.deepEqual(seen,['read','propose']);
});

test('015 Pages exige enlace exclusivo, permiso coincidente y solo lectura',async()=>{
  const {createDetailWorker}=await import('../../web/scripts/pages-detalle.mjs');
  const scope=hash('permiso'),lease={pin:hash('base'),version:'2',from:1,until:9000,deadline:8000};
  const manifest={mode:'free',pilot:'015',assets:{},scope,lease};
  const worker=createDetailWorker(manifest,hash(JSON.stringify(manifest)),()=>5000);
  const empty={total:0,rows:[],until:7500};
  let calls=0;
  const service={async page(offset,pin){assert.equal(offset,0);assert.equal(pin,scope);calls++;return empty;}};
  const env={CERT_PERIMETRO:'verificado',CERTIFICACION_MODO:'free',CERT_NUEVA_VERSION:'2',
    CERT_NUEVA_PERMISO_SHA256:lease.pin,CERT_NUEVA_EDICIONES_SHA256:scope,CERT_NUEVA_PILOTO:'015',PILOT_SITE:service};
  const origin='https://certificacion.studiamatch.com';
  const read=delta=>worker.fetch(new Request(origin+'/catalog/editions?offset=0'),{...env,...delta});
  assert.deepEqual(await (await read()).json(),empty);
  for(const delta of [{PILOT_SITE:undefined},{INFORMATION:service},{CERT_NUEVA_PILOTO:undefined},
    {CERT_NUEVA_EDICIONES_SHA256:hash('distinto')},{PILOT_SITE:{page:()=>({...empty,rows:['{}']})}}])
    assert.equal((await read(delta)).status,503);
  assert.equal((await worker.fetch(new Request(origin+'/api/informacion',{method:'POST'}),env)).status,403);
  assert.equal(calls,1);
});

test('016 dos ámbitos independientes, sin ruta de escritura, cruce ni reenvío',async t=>{
  const args=[hash(randomUUID()),randomUUID(),hash(randomUUID()),randomUUID()];
  let calls=0;
  mock(t,(url,init)=>{
    const q=JSON.parse(JSON.parse(init.body).body);
    assert.equal(url,addr+q.scope);
    assert.equal(q.op,'observe');
    assert.deepEqual(q.args,args);
    calls++;
    if(calls===3)return ack(url,q,{scope:'observe_operator'});
    if(calls===4)throw Error('acuse perdido');
    return ack(url,q,{value:{challenge:q.args}});
  });
  const left=config('observe_operator'),right=config('observe_verifier');
  assert.throws(()=>database(left,right.CERT_SERVICE));
  for(const e of [left,right]){
    const client=database(e,e.CERT_SERVICE);
    assert.equal(client.propose,undefined);
    assert.equal(client.read,undefined);
    await assert.rejects(client.query('SELECT 1',[]));
    assert.deepEqual(await client.observe(args),{cut:{challenge:args},https:true});
  }
  for(const role of scopes)assert.equal(database(config(role),role).observe,undefined);
  const other=database(right,right.CERT_SERVICE);
  await assert.rejects(other.observe(args),/sin confirmar/);
  await assert.rejects(other.observe(args),/sin confirmar/);
  assert.equal(calls,4);
});
