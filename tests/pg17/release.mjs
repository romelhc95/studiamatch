import assert from 'node:assert/strict';
import {createHmac,randomUUID,randomBytes} from 'node:crypto';
import {inventorySQL} from '../../db/free-nueva/perfiles.mjs';

export function metadata(fixture,witness){
  const target=fixture(witness),key=randomBytes(32);
  assert.equal(fixture("SELECT current_database()='weekly_lab' AND current_setting('listen_addresses')='' AND inet_server_addr() IS NULL"),'t');
  const channel=fixture("SELECT pg_get_functiondef('catalogo_privado.https_channel()'::regprocedure)");
  const socket=channel.replace("db='postgres' AND tls","db='weekly_lab' AND inet_server_addr() IS NULL");
  assert.notEqual(channel,socket);
  const before=fixture("SELECT count(*) FROM admin_privado.https_used");
  const signed=(op='ready',scope='release')=>{
    const nonce=randomUUID();
    const body=JSON.stringify({version:'20261229032727',scope,op,args:[],nonce,target,iat:Math.floor(Date.now()/1000)});
    const signature=createHmac('sha256',key).update('sm-https-008-v1\n'+body).digest('hex');
    return {nonce,sql:`BEGIN; SET LOCAL search_path=pg_catalog; ${socket};
      INSERT INTO admin_privado.https_keys VALUES('release',decode('${key.toString('hex')}','hex'),now(),now()+interval '1 hour');
      SELECT ${inventorySQL};
      SET LOCAL SESSION AUTHORIZATION authenticator; SET LOCAL ROLE anon;
      SET LOCAL request.method='POST'; SET LOCAL request.path='/rpc/sm_release';
      SET LOCAL request.headers='{}';SET LOCAL request.jwt.claims='{"role":"anon"}';
      SELECT public.sm_release('${body}','${signature}');
      RESET SESSION AUTHORIZATION; SET LOCAL ROLE NONE;
      SELECT count(*) FROM admin_privado.https_used;ROLLBACK;`};
  };
  const {nonce,sql}=signed();
  const [inventory,result,after]=fixture(sql).split('\n');
  assert.deepEqual(JSON.parse(result),{inventory,nonce,version:'20270101010018'});
  assert.equal(before,after);
  for(const other of [signed('take'),signed('ready','routine'),{sql:sql.replace(nonce,randomUUID())}])
    assert.throws(()=>fixture(other.sql));
  console.log('018 metadatos firmados, inventario exacto, sin uso de negocio ni escritura');
}
