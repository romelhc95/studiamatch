// Solo en el clúster desechable del banco de 007. Roles sin password y sin TCP.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {identity,connection} from './identity007.mjs';
import {grants} from '../../scripts/certificacion/services/identity.mjs';
import {serviceScope} from '../../db/free-nueva/contrato.mjs';

export function clients(sql,inspect,witness){
  const scopes=['enrol','panel','approve','flow','site'];
  assert.equal(sql("SELECT session_user='postgres' AND rolcreaterole AND NOT rolsuper AND current_setting('listen_addresses')='' AND current_database()='replay_lab' FROM pg_roles WHERE rolname=session_user"),'t');
  assert.match(witness,/^[0-9a-f]{64}$/);
  const origin=sql("SELECT md5(string_agg(m::text,'|' ORDER BY oid)) FROM pg_auth_members m");
  const group=s=>'sm_cert_'+s;
  const user=s=>group(s)+'_client';
  function check(scope,expected=true,who=scope,proof=witness){
    const fns=grants[scope].map(fn=>"'"+fn+"'").join(',');
    // El peer local ya está limitado al usuario del banco. La sesión de prueba
    // toma la identidad del cliente antes de comenzar la transacción de lectura.
    const input=`SET SESSION AUTHORIZATION ${user(scope)};
      BEGIN ISOLATION LEVEL READ COMMITTED READ ONLY;
      SET LOCAL search_path=pg_catalog;
      PREPARE transport(text) AS ${connection};
      EXECUTE transport('${user(who)}');
      SET LOCAL ROLE ${group(scope)};
      PREPARE guard(text,text,text,text[]) AS ${identity};
      EXECUTE guard('${user(who)}','${group(scope)}','${proof}',ARRAY[${fns}]);
      ROLLBACK;`;
    const out=execFileSync('/usr/lib/postgresql/17/bin/psql',
      ['-X','-w','-qAt','-U','supabase_admin','-d','replay_lab','-v','ON_ERROR_STOP=1'],
      {input,encoding:'utf8',timeout:10000,stdio:['pipe','pipe','pipe']});
    // Este socket Unix y esta base NO deben superar la comprobación TLS/destino.
    assert.equal(out.trim(),(who===scope?'t':'f')+'|replay_lab|f\n'+(expected?'t':'f'));
  }
  for(const s of scopes){
    sql(`BEGIN; CREATE ROLE ${user(s)} LOGIN NOINHERIT;
      GRANT ${group(s)} TO ${user(s)} WITH SET TRUE, INHERIT FALSE, ADMIN FALSE GRANTED BY postgres; COMMIT;`);
    assert.equal(sql('SELECT '+serviceScope),'t');
    check(s);
  }
  assert.equal(inspect().state,'partial');
  check('panel',false,'flow');
  check('panel',false,'panel','0'.repeat(64));
  for(const [role,member] of [['sm_cert_panel_client','postgres'],['sm_cert_flow','sm_cert_panel_client']]){
    sql(`GRANT ${role} TO ${member} WITH SET TRUE, INHERIT FALSE, ADMIN FALSE GRANTED BY postgres;`);
    assert.equal(sql('SELECT '+serviceScope),'f');
    check('panel',false);
    sql(`REVOKE ${role} FROM ${member} GRANTED BY postgres;`);
  }
  for(const s of scopes){
    sql(`BEGIN; ALTER ROLE ${user(s)} NOLOGIN;
      REVOKE ${group(s)} FROM ${user(s)} GRANTED BY postgres; DROP ROLE ${user(s)}; COMMIT;`);
  }
  assert.equal(sql("SELECT md5(string_agg(m::text,'|' ORDER BY oid)) FROM pg_auth_members m"),origin);
  assert.equal(inspect().state,'partial');
  console.log('007 clientes PG17, cinco SET ROLE con ADMIN automático, sujeto, testigo, cruce y delegación rechazados, baja íntegra');
}
