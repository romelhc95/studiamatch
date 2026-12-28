import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const requireService=createRequire(new URL('../../scripts/certificacion/services/package.json',import.meta.url));
const pg=requireService('pg');

async function scenario(t,mode){
  const calls=[];
  const pending=new Promise(()=>{});
  class Client {
    constructor(options){
      assert.equal(options.ssl.rejectUnauthorized,true);
      assert.equal(options.connectionTimeoutMillis,5000);
      assert.equal(options.query_timeout,6500);
      this.connection={stream:{destroy:()=>calls.push('destroy')}};
    }
    on(){}
    async connect(){
      calls.push('connect');
      if(mode==='TLS')throw Error();
    }
    async query(sql){
      if(typeof sql==='object'){
        calls.push('operation');
        if(mode==='timeout')throw Error();
        return {rowCount:1,rows:[{value:true}]};
      }
      const command=sql.split(' ')[0];
      calls.push(command);
      if(command==='SELECT')return {rows:[{ok:true}]};
      if(command==='ROLLBACK')return pending;
      if(command==='COMMIT'&&mode==='lost')throw Error();
      return {command:mode==='wrong'?'ROLLBACK':command};
    }
    async end(){
      calls.push('end');
      if(mode!=='normal')return pending;
    }
  }
  const original=pg.Client;
  pg.Client=Client;
  t.after(()=>{pg.Client=original;});
  const {database,version}=await import('../../scripts/certificacion/services/postgres.mjs?'+mode);
  const db=database({CERT_SERVICE:'panel',CERT_VERSION:version,CERT_DB_PASSWORD:'test',CERT_DB_WITNESS:'0'.repeat(64)},'panel');
  if(['normal','confirmed'].includes(mode))assert.equal(await db.ready(),version);
  else await assert.rejects(db.ready(),/^Error: Operación no confirmada$/);
  return calls;
}
for(const [mode,steps] of Object.entries({
  normal:'connect BEGIN SET SELECT operation COMMIT end',
  TLS:'connect end destroy',
  timeout:'connect BEGIN SET SELECT operation ROLLBACK end destroy',
  lost:'connect BEGIN SET SELECT operation COMMIT end destroy',
  wrong:'connect BEGIN SET SELECT operation COMMIT end destroy',
  confirmed:'connect BEGIN SET SELECT operation COMMIT end destroy',
})){
  test('Certificación PG, cierre acotado y sin reenvío · '+mode,{timeout:3000},async t=>{
    assert.deepEqual(await scenario(t,mode),steps.split(' '));
  });
}
