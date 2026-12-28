import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

import {bindingName,validOrigin,verifyDeployment} from '../../scripts/certificacion/services/hyperdrive.mjs';
import {certificationTarget} from '../../admin/cloudflare/targets.mjs';
const scopes=['enrol','panel','flow','approve','site'];
const caId='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
function policy(scope){
  return {id:String(scopes.indexOf(scope)+1).repeat(32),caId,host:'db.'+certificationTarget.project+'.supabase.co',
    port:5432,database:'postgres',user:'sm_cert_'+scope+'_client',sslmode:'verify-full',cacheDisabled:true,maxSize:5};
}
const virtualHost='c'.repeat(32)+'.hyperdrive.local';
function config(scope){
  return {CERT_SERVICE:scope,CERT_VERSION:'20261228144341',CERT_DB_WITNESS:'0'.repeat(64),CERT_DB_POLICY:policy(scope),
    [bindingName(scope)]:{connect(){throw Error();},host:virtualHost,port:5432,user:'virtual',password:'test',database:'virtual'}};
}

const requireService=createRequire(new URL('../../scripts/certificacion/services/package.json',import.meta.url));
const pg=requireService('pg');

async function scenario(t,mode,scope='panel'){
  const calls=[];
  const pending=new Promise(()=>{});
  class Client {
    constructor(options){
      assert.equal(options.host,virtualHost);
      assert.equal(options.user,'virtual');
      assert.equal(options.database,'virtual');
      assert.equal(options.port,5432);
      assert.equal(options.connectionString,undefined);
      assert.equal(options.connectionTimeoutMillis,5000);
      assert.equal(options.query_timeout,6500);
      this.connection={stream:{destroy:()=>calls.push('destroy')}};
    }
    on(){}
    async connect(){
      calls.push('connect');
      if(mode==='TLS')throw Error();
    }
    async query(sql,args){
      if(typeof sql==='object'){
        calls.push('operation');
        if(mode==='timeout')throw Error();
        return {rowCount:1,rows:[{value:true}]};
      }
      const command=sql.split(' ')[0];
      calls.push(command);
      if(command==='BEGIN')assert.match(sql,/ READ ONLY$/);
      if(sql.startsWith('SET LOCAL ROLE'))assert.ok(sql.endsWith('SET LOCAL ROLE sm_cert_'+scope));
      if(command==='SELECT'&&args.length===1){
        assert.equal(args[0],'sm_cert_'+scope+'_client');
        return {rows:[{login:mode!=='cross',db:mode==='other'?'unknown':'postgres',tls:mode!=='insecure'}]};
      }
      if(command==='SELECT'){
        assert.deepEqual(args.slice(0,3),['sm_cert_'+scope+'_client','sm_cert_'+scope,'0'.repeat(64)]);
        return {rows:[{ok:mode!=='identity'}]};
      }
      if(command==='ROLLBACK'&&mode==='timeout')return pending;
      if(command==='COMMIT'&&mode==='lost')throw Error();
      return {command:mode==='wrong'?'ROLLBACK':command};
    }
    async end(){
      calls.push('end');
      if(!['normal','identity','cross','other','insecure'].includes(mode))return pending;
    }
  }
  const original=pg.Client;
  pg.Client=Client;
  t.after(()=>{pg.Client=original;});
  const {database,version}=await import('../../scripts/certificacion/services/postgres.mjs?'+mode+scope);
  const db=database(config(scope),scope);
  if(['normal','confirmed'].includes(mode))assert.equal(await db.ready(),version);
  else await assert.rejects(db.ready(),/^Error: Operación no confirmada$/);
  return calls;
}
for(const [mode,steps] of Object.entries({
  identity:'connect BEGIN SET SELECT SET SELECT ROLLBACK end',
  cross:'connect BEGIN SET SELECT ROLLBACK end',
  other:'connect BEGIN SET SELECT ROLLBACK end',
  insecure:'connect BEGIN SET SELECT ROLLBACK end',
  TLS:'connect end destroy',
  timeout:'connect BEGIN SET SELECT SET SELECT operation ROLLBACK end destroy',
  lost:'connect BEGIN SET SELECT SET SELECT operation COMMIT end destroy',
  wrong:'connect BEGIN SET SELECT SET SELECT operation COMMIT end destroy',
  confirmed:'connect BEGIN SET SELECT SET SELECT operation COMMIT end destroy',
})){
  test('Certificación PG, cierre acotado y sin reenvío · '+mode,{timeout:3000},async t=>{
    assert.deepEqual(await scenario(t,mode),steps.split(' '));
  });
}
for(const scope of scopes){
  test('Sonda privada sin negocio · '+scope,async t=>{
    assert.deepEqual(await scenario(t,'normal',scope),['connect','BEGIN','SET','SELECT','SET','SELECT','operation','COMMIT','end']);
  });
}
test('Un enlace por servicio y origen directo verificado, cinco configuraciones distintas',()=>{
  const rows=scopes.map(service=>({service,binding:bindingName(service),bindingId:policy(service).id,origin:policy(service)}));
  assert.equal(verifyDeployment(rows),true);
  for(const mutate of [
    r=>r.pop(), r=>r.push(r[0]),r=>{r[0].binding=r[1].binding;},
    r=>{r[0].bindingId=r[1].bindingId;},r=>{r[0].origin.id=r[0].bindingId=r[1].bindingId;},
    ...[{user:'postgres'},{user:policy('panel').user},{host:'db.example.invalid'},{port:6543},{database:'test'},
        {sslmode:'require'},{sslmode:'verify-ca'},{caId:''},{cacheDisabled:false},{maxSize:6},{extra:true}]
      .map(change=>r=>Object.assign(r[0].origin,change))
  ]){
    const changed=structuredClone(rows);
    mutate(changed);
    assert.throws(()=>verifyDeployment(changed),/Montaje/);
  }
});
test('CA común en UUID canónico y configuración propia en 32 hexadecimales',()=>{
  const rows=scopes.map(service=>({service,binding:bindingName(service),bindingId:policy(service).id,origin:policy(service)}));
  const other=structuredClone(rows);
  other[0].origin.caId='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
  assert.equal(validOrigin(other[0].service,other[0].origin),true);
  assert.throws(()=>verifyDeployment(other),/Montaje/);
  for(const invalid of [caId.replaceAll('-',''),caId.replace('-',''),caId.replace('a-','-a'),
      caId.slice(1),caId+'a',caId.toUpperCase(),caId.replace('a','z')]){
    const changed=structuredClone(rows);
    for(const row of changed)row.origin.caId=invalid;
    assert.throws(()=>verifyDeployment(changed),/Montaje/);
  }
  for(const invalid of [caId,'a'.repeat(31),'a'.repeat(33),'A'.repeat(32),'g'.repeat(32)]){
    const changed=structuredClone(rows);
    changed[0].bindingId=changed[0].origin.id=invalid;
    assert.throws(()=>verifyDeployment(changed),/Montaje/);
  }
});
test('Configuración ausente o contradictoria cierra antes de abrir el socket',async t=>{
  const original=pg.Client;
  let clients=0;
  pg.Client=class{constructor(){clients++;throw Error();}};
  t.after(()=>{pg.Client=original;});
  const {database}=await import('../../scripts/certificacion/services/postgres.mjs?closed');
  for(const patch of [
    {CERT_HYPERDRIVE_PANEL:undefined},{CERT_DB_PASSWORD:'test'},{CERT_DB_POLICY:undefined},
    {CERT_DB_POLICY:policy('site')},{CERT_DB_POLICY:{...policy('panel'),sslmode:'require'}},
    {CERT_DB_POLICY:{...policy('panel'),caId:caId.replaceAll('-','')}},
    {CERT_SERVICE:'flow'},{CERT_DB_WITNESS:''},{CERT_VERSION:'0'},{CERT_HYPERDRIVE_FLOW:{}},
    ...[{host:'localhost'},{host:policy('panel').host},{host:'x.hyperdrive.local'},{port:6543},
        {user:''},{password:''},{database:''},{connect:null}]
      .map(fields=>({CERT_HYPERDRIVE_PANEL:{...config('panel').CERT_HYPERDRIVE_PANEL,...fields}}))
  ]){
    await assert.rejects(async()=>database({...config('panel'),...patch},'panel').ready(),/Cliente no configurado/);
  }
  assert.equal(clients,0);
});
