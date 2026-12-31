// Solo se ejecuta en el clon efímero de la 006 ya verificada por free-nueva.mjs.
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createInterface } from 'node:readline';
import { spawn, execFileSync } from 'node:child_process';
import { createHash, createHmac, randomBytes, randomUUID } from 'node:crypto';
import { lstatSync } from 'node:fs';
import { membershipSQL, rowReceipt } from '../../db/free-nueva/membresia.mjs';
import { guard } from '../../db/free-nueva/perfiles.mjs';

const {PGHOST:host,PGPORT:port}=process.env;
assert.match(host,/^\/tmp\/sm-nueva\.[a-zA-Z0-9]{8}$/);
assert.equal(port,'55391');
assert.equal(process.env.PGDATABASE,'catalog_lab');
assert.ok(process.getuid()>0 && lstatSync(host).uid===process.getuid() &&
  (lstatSync(host).mode & 0o777)===0o700 && lstatSync(host+'/.s.PGSQL.55391').isSocket());

function query(input, user='postgres', error) {
  try {
    const result=execFileSync('/usr/lib/postgresql/17/bin/psql',
      ['-X','-w','-qAt','-d','access_lab','-U',user,'-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose'],
      {input,timeout:10000,encoding:'utf8',stdio:['pipe','pipe','pipe']}).trim();
    assert.ok(!error,'No se produjo el rechazo esperado');
    return result;
  } catch (err) {
    if (!err.stderr) throw err;
    const code=err.stderr.match(/ERROR:\s+(\w+):/)?.[1];
    if (code && error===code) return;
    // No imprimir SQL, cabeceras, entradas ni parámetros.
    throw new Error('CA4 PG17: '+code+' en '+(err.stderr.match(/line (\d+) at/)?.[1]??'consulta'));
  }
}
const fixture=(s,error)=>query(s,'supabase_admin',error);
const sha=value=>createHash('sha256').update(value).digest('hex');
const now=()=>Math.floor(Date.now()/1000);
const a=randomUUID(), b=randomUUID(), factor=randomUUID(), session=randomUUID();
const key=randomBytes(32).toString('hex');
const operator=sha(randomUUID());
const project='qulwlgpjoqkkwzinqsjh';
const members='admin_privado.memberships', audit='admin_privado.access_audit';
assert.equal(query(`SELECT current_setting('cluster_name')='${process.argv[2]}' AND current_database()='access_lab'
  AND current_setting('listen_addresses')='' AND inet_server_addr() IS NULL AND NOT rolsuper
  FROM pg_roles WHERE rolname=current_user`),'t');
const target=query(`SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',
  current_setting('cluster_name'),current_database(),'admin_privado.signing_keys'::regclass::oid::text),'UTF8')),'hex')`);
const authRows=(id,email,f,s)=>`
  INSERT INTO auth.users VALUES ('${id}','${email}',now()-interval '1 day',NULL,NULL,NULL,false);
  INSERT INTO auth.mfa_factors VALUES ('${f}','${id}','totp','verified');
  INSERT INTO auth.sessions VALUES ('${s}','${id}','${f}','aal2',now()-interval '1 minute',now()+interval '1 hour');
  INSERT INTO auth.mfa_amr_claims VALUES ('${s}','totp',now());`;
const fb=randomUUID(),sb=randomUUID();
fixture(`ALTER TABLE auth.users ADD email text, ADD email_confirmed_at timestamptz, ADD email_change text,
    ADD deleted_at timestamptz, ADD banned_until timestamptz, ADD is_anonymous boolean;
  CREATE TABLE auth.mfa_factors(id uuid PRIMARY KEY,user_id uuid,factor_type text,status text);
  CREATE TABLE auth.sessions(id uuid PRIMARY KEY,user_id uuid,factor_id uuid,aal text,created_at timestamptz,not_after timestamptz);
  CREATE TABLE auth.mfa_amr_claims(session_id uuid,authentication_method text,updated_at timestamptz);
  ${authRows(b,'b@example.invalid',fb,sb)}
  ${authRows(a,'a@example.invalid',factor,session)}
  INSERT INTO admin_privado.signing_keys VALUES ('lab','${project}','${key}',now()-interval '1 minute',now()+interval '1 hour');`);
const intact=()=>assert.equal(query(`SET search_path=pg_catalog; SELECT ${guard}
  AND NOT pg_has_role('sm_admin_reader','SET,USAGE') AND NOT has_schema_privilege('sm_admin_reader','auth','USAGE')
  AND NOT has_table_privilege('postgres','${members}','INSERT,UPDATE,DELETE')
  AND NOT has_table_privilege('postgres','${audit}','INSERT,UPDATE,DELETE')`),'t');
const row=id=>query(`SELECT ${rowReceipt} FROM ${members} WHERE user_id='${id}'`);
const counts=()=>query(`SELECT (SELECT count(*) FROM ${members}),(SELECT count(*) FROM ${audit}),
  (SELECT count(*) FROM admin_privado.used_nonces)`);
const successor=id=>({successor:sha(id),successor_receipt:row(id)||sha('ausente'),session:sha(id===a?session:sb)});
const order=(action='alta',id=a,mode='ordinaria')=>({action,subject:sha(id),operator,id:sha(randomUUID()),target,
  since:now()-10,until:now()+120,...(action==='alta'?{
    email:sha(id===a?'a@example.invalid':'b@example.invalid'),session:sha(id===a?session:sb),factor:sha(id===a?factor:fb)
  }:{mode,receipt:row(id),...(mode==='ordinaria'?successor(id===a?b:a):{})})});
const admission=req=>query(`SELECT encode(sha256(convert_to(event_id::text,'UTF8')),'hex') FROM ${audit}
  WHERE event='alta' AND order_hash=decode('${req.id}','hex')`);
const activeCount=()=>Number(query(`SELECT count(*) FROM ${members} WHERE active`));
const operation=(req,approval=sha(JSON.stringify(req)))=>`BEGIN; SET LOCAL sm.membership_order='${JSON.stringify(req)}';
  SET LOCAL sm.approval='${approval}'; SET LOCAL sm.expected_target='${target}'; SET LOCAL sm.operator='${operator}';
  ${membershipSQL}`;
function manage(req,error,approval=sha(JSON.stringify(req))) {
  const state=()=>[counts(),row(a),row(b)];
  const before=error&&state();
  query(operation(req,approval)+'COMMIT;','postgres',error);
  if(error) assert.deepEqual(state(),before);
  else assert.equal(query(`SELECT count(*) FROM ${audit} WHERE event='${req.action}'
      AND order_hash=decode('${req.id}','hex') AND approval_hash=decode('${approval}','hex')
      AND subject_hash=decode('${req.subject}','hex') AND operator_hash=decode('${operator}','hex')`),'1');
  intact();
}
intact();
assert.equal(counts(),'0|0|0');
for (const role of ['anon','authenticated','service_role']) {
  query(`SET ROLE ${role}; SELECT * FROM ${audit}`,'postgres','42501');
  query(`SET ROLE ${role}; DELETE FROM ${members}`,'postgres','42501');
  query(`SET ROLE ${role}; ${membershipSQL}`,'postgres','P0001');
}
manage(order(),'P0001','');
for(const patch of [{subject:sha(b)},{factor:sha(fb)},{email:sha('b@example.invalid')},{session:sha(sb)},
  {operator:sha(b)},{target:sha('otro')},{since:now()-120,until:now()-1},{until:now()+500}])
  manage({...order(),...patch},'P0001');
for(const [table,field,bad,good] of [
  ['users','email_confirmed_at','NULL','now()'],['mfa_factors','status',"'unverified'","'verified'"],
  ['sessions','aal',"'aal1'","'aal2'"],['sessions','created_at',"now()-interval '6 minutes'","now()-interval '1 minute'"],
  ['sessions','not_after',"now()-interval '1 second'","now()+interval '1 hour'"],
  ['mfa_amr_claims','authentication_method',"'password'","'totp'"]]){
  const change=value=>fixture(`UPDATE auth.${table} SET ${field}=${value} WHERE ${table==='users'?'id':table==='mfa_amr_claims'?'session_id':'user_id'}='${table==='mfa_amr_claims'?session:a}'`);
  change(bad);manage(order(),'P0001');change(good);
}
console.log('CA4 orden, destinatario, factor, sesión AAL2 reciente y ACL negativas OK');
const initial=order();
manage(initial);
manage(initial,'P0001');
manage(order(),'P0001');
const first=row(a);
assert.match(first,/^[0-9a-f]{64}$/);
assert.equal(counts(),'1|1|0');
console.log('CA4 alta verificada en lectura independiente');
// El fallo del evento revierte la operación incluso si la fila ya cambió.
const rollback={...order('retirada',a,'retorno'),alta_event:admission(initial)};
assert.match(rollback.alta_event,/^[0-9a-f]{64}$/);
manage({...rollback,id:initial.id},'P0001');
assert.equal(row(a),first);
manage({...rollback,receipt:sha('dato ajeno')},'P0001');
manage({...rollback,alta_event:sha('alta ajena')},'P0001');
for(const action of ['retirada','suspension']){
  const req=order(action);
  manage(req,'P0001');
  manage({...req,...successor(a)},'P0001');
  const plain={...req,successor:undefined,successor_receipt:undefined,session:undefined};
  manage(plain,'P0001');
  manage({...plain,mode:undefined},'P0001');
  manage({...plain,mode:'emergencia'},'P0001',sha(JSON.stringify(plain)));
}
manage({...rollback,mode:'ordinaria'},'P0001');
manage(rollback,'P0001',sha(JSON.stringify(order('retirada'))));
assert.equal(activeCount(),1);
console.log('CA4 último activo, sin relevo, autorrelevo, orden anterior sin modo y cambio de finalidad rechazados sin evento');
const auditCounts=()=>query(`SELECT count(*) FROM ${audit} WHERE event='rol_admin'`);
const roleName='admin_current_user_role';
const actorClaims={sub:a,role:'authenticated',iss:'https://'+project+'.supabase.co/auth/v1',aal:'aal2',exp:now()+300};
function request(claims=actorClaims,issued=now(),kid='lab',signer=key) {
  const nonce=randomUUID();
  const fields=[project,'POST','admin_signed_rpc'];
  const suffix=[claims.sub,issued,nonce,kid];
  const message=['studiamatch-admin-rpc-payload-v1',...fields,roleName,...suffix,'{}'].join('\n');
  const sign=text=>createHmac('sha256',signer).update(text).digest('hex');
  const headers={
    'x-studiamatch-admin-rpc-actor':claims.sub, 'x-studiamatch-admin-rpc-key-id':kid,
    'x-studiamatch-admin-rpc-issued-at':String(issued),'x-studiamatch-admin-rpc-nonce':nonce,
    'x-studiamatch-admin-rpc-signature':sign(['studiamatch-admin-rpc-v1',...fields,...suffix].join('\n')),
    'x-studiamatch-admin-rpc-payload-signature':sign(message)
  };
  const body=`SET LOCAL SESSION AUTHORIZATION authenticator;
    SET LOCAL ROLE authenticated;
    SET LOCAL request.method='POST';
    SET LOCAL request.jwt.claims='${JSON.stringify(claims)}';
    SET LOCAL request.headers='${JSON.stringify(headers)}';
    SELECT coalesce(public.admin_signed_rpc('${roleName}','{}','{}'),'null');`;
  return {body,digest:sha(message),nonce,issued};
}
function role(req,expected='null',until) {
  const before=Number(auditCounts());
  assert.equal(fixture('BEGIN;'+req.body+'COMMIT;'),expected);
  assert.equal(Number(auditCounts()),before+(expected==='admin'?1:0));
  if(expected==='admin'){
    assert.equal(query(`SELECT count(*) FROM ${audit} WHERE event='rol_admin' AND subject_hash=decode('${sha(a)}','hex')
      AND request_hash=decode('${req.digest}','hex') AND effective_until=to_timestamp(${until})
      AND num_nonnulls(approval_hash,operator_hash,order_hash)=0`),'1');
  }
}
for(const changes of [{iss:'https://anterior.invalid/auth/v1'},{aal:'aal1'},{exp:1}]) role(request({...actorClaims,...changes}));
role(request(actorClaims,now()-61));
assert.equal(counts(),'1|1|0');
role(request({...actorClaims,sub:b}));
const firstRequest=request();
role(firstRequest,'admin',firstRequest.issued+60);
role(firstRequest);
const exp=now()+21;
role(request({...actorClaims,exp}),'admin',exp);
// Rotación sin coexistencia. El acuse identifica el mensaje efectivo, sin el secreto.
const nextKey=randomBytes(32).toString('hex');
const limit=now()+50;
fixture(`BEGIN; UPDATE admin_privado.signing_keys SET valid_until=clock_timestamp();
  INSERT INTO admin_privado.signing_keys VALUES ('next','${project}','${nextKey}',now(),to_timestamp(${limit}));COMMIT;`);
role(request());
const fresh=()=>request(actorClaims,now(),'next',nextKey);
role(fresh(),'admin',limit);
console.log('CA4 AAL1, origen, JWT, otra identidad, repetición, rotación sin solape y tres límites de plazo OK');
// Fallo de escritura de auditoría en una copia transaccional de ensayo. Ningún INSERT manual de evidencia.
const rejected=fresh(), frozen=counts();
const fault=`BEGIN; ALTER TABLE ${audit} ADD CONSTRAINT abort_event CHECK(false) NOT VALID;`;
fixture(fault+rejected.body+'COMMIT;','23514');
assert.equal(counts(),frozen);
assert.equal(query(`SELECT count(*) FROM admin_privado.used_nonces WHERE nonce='${rejected.nonce}'`),'0');
intact();
manage(rollback);
assert.equal(row(a),'');
assert.equal(activeCount(),0);
role(fresh());
manage(initial,'P0001');
assert.equal(row(a),'');
const second=order();
manage(second);
manage({...rollback,id:sha(randomUUID()),receipt:row(a)},'P0001');
manage({...order('retirada',a,'retorno'),alta_event:admission(second),receipt:first},'P0001');
assert.equal(activeCount(),1);
console.log('CA4 retorno de alta exacto y rechazo del evento anterior aun con recibo de la nueva fila');
const backup=order('alta',b);
manage(backup);
const other=row(b);
const suspend=order('suspension');
manage({...suspend,receipt:first},'P0001');
manage({...suspend,successor_receipt:first},'P0001');
manage({...suspend,session:sha(session)},'P0001');
manage({...order('retirada',a,'retorno'),alta_event:admission(backup)},'P0001');
for(const [table,field,bad,good] of [
  ['users','email_confirmed_at','NULL','now()'],['users','deleted_at','now()','NULL'],
  ['users','banned_until',"now()+interval '1 hour'",'NULL'],['users','is_anonymous','true','false'],
  ['mfa_factors','status',"'unverified'","'verified'"],['sessions','aal',"'aal1'","'aal2'"],
  ['sessions','not_after',"now()-interval '1 second'","now()+interval '1 hour'"],
  ['mfa_amr_claims','authentication_method',"'password'","'totp'"]]){
  const set=value=>fixture(`UPDATE auth.${table} SET ${field}=${value} WHERE ${table==='users'?'id':table==='mfa_amr_claims'?'session_id':'user_id'}='${table==='mfa_amr_claims'?sb:b}'`);
  set(bad); manage(suspend,'P0001'); set(good);
}
console.log('CA4 denegado relevo de otra sesión, recibo ajeno, correo pendiente, baja, bloqueo, anónimo, factor, AAL1, plazo y AMR');
// Una retirada ordinaria de una fila activa con relevo también es válida.
// Conservar ambas para probar luego dos órdenes competidoras.
const ordinary=order('retirada');
assert.equal(query(operation(ordinary)+`SELECT count(*) FROM ${members} WHERE active;
  SELECT count(*) FROM ${audit} WHERE order_hash=decode('${ordinary.id}','hex'); ROLLBACK;`),'1\n1');
assert.equal(activeCount(),2);
assert.equal(row(a),suspend.receipt);
role(fresh(),'admin',limit);
await concurrent(suspend,order('retirada',b));
assert.equal(activeCount(),1);
manage(order('retirada',b),'P0001');
manage(order('suspension',b),'P0001');
const inactive=row(a);
assert.ok(inactive && inactive!==suspend.receipt);
assert.equal(query(`SELECT active FROM ${members} WHERE user_id='${a}'`),'f');
// Las mismas claims siguen siendo válidas. Solo cambia el nonce de la nueva llamada.
assert.ok(now()<Math.min(actorClaims.exp,limit));
role(fresh());
fixture(`UPDATE auth.users SET deleted_at=clock_timestamp() WHERE id='${a}'`);
role(fresh());
assert.equal(row(b),other);
manage(suspend,'P0001');
console.log('CA4 baja operativa antes de Auth, JWT anterior con nonce fresco denegado, fila ajena intacta');
// Rechazar un borrado anidado si el padre todavía existe.
fixture(`BEGIN; CREATE FUNCTION pg_temp.nested() RETURNS trigger LANGUAGE plpgsql AS $$
  BEGIN DELETE FROM ${members} WHERE user_id=OLD.id; RETURN NEW; END $$;
  CREATE TRIGGER nested AFTER UPDATE ON auth.users FOR EACH ROW EXECUTE FUNCTION pg_temp.nested();
  UPDATE auth.users SET deleted_at=NULL WHERE id='${a}'; COMMIT;`,'P0001');
assert.equal(row(a),inactive);
const remove=`DELETE FROM auth.users WHERE id='${a}';`;
fixture(fault+remove+'COMMIT;','23514');
assert.equal(row(a),inactive);
assert.equal(query(`SELECT count(*) FROM auth.users WHERE id='${a}'`),'1');
const history=()=>query(`SELECT encode(sha256(convert_to(jsonb_agg(to_jsonb(e) ORDER BY event_id)::text,'UTF8')),'hex') FROM ${audit} e WHERE event<>'baja_auth'`);
const prior=history();
fixture(remove);
assert.equal(row(a),'');
assert.equal(row(b),other);
assert.equal(history(),prior);
assert.equal(query(`SELECT count(*) FROM ${audit} WHERE event='baja_auth' AND subject_hash=decode('${sha(a)}','hex')
 AND num_nonnulls(operator_hash,order_hash,approval_hash,request_hash,effective_until)=0`),'1');
role(fresh());
intact();
assert.equal(query(`SELECT string_agg(event||'='||n,',' ORDER BY event) FROM
  (SELECT event,count(*) n FROM ${audit} GROUP BY event) t`),
  'alta=3,baja_auth=1,retirada=1,rol_admin=4,suspension=1');
console.log('CA4 cierre atómico de gestión, nonce y cascada, 10 eventos autónomos, historial y segundo sujeto preservados');

// Sin relevo, solo una orden específica de emergencia permite suspender.
const emergency=order('suspension',b,'emergencia');
manage({...emergency,mode:'ordinaria'},'P0001');
manage({...emergency,action:'retirada'},'P0001');
manage({...emergency,id:backup.id},'P0001');
manage(emergency,'P0001',sha(JSON.stringify({...emergency,mode:'ordinaria'})));
assert.equal(activeCount(),1);
manage(emergency);
assert.equal(activeCount(),0);
manage(emergency,'P0001');
const cleanup={...order('retirada',b),successor:undefined,successor_receipt:undefined,session:undefined};
assert.ok(cleanup.receipt && cleanup.receipt!==other);
manage({...cleanup,receipt:other},'P0001');
manage(cleanup);
assert.equal(row(b),'');
assert.equal(activeCount(),0);
manage(order('alta',b));
assert.equal(activeCount(),1);
assert.equal(query(`SELECT count(*) FROM ${audit} WHERE order_hash=decode('${emergency.id}','hex')`),'1');
console.log('CA4 emergencia expresa del último, rechazo de repetición, retirada de inactivo por recibo nuevo y nueva alta');
// El propietario de Auth conserva la facultad de eliminar al último usuario.
fixture(`DELETE FROM auth.users WHERE id='${b}'`);
assert.equal(activeCount(),0);
assert.equal(query(`SELECT count(*) FROM ${audit} WHERE event='baja_auth' AND subject_hash=decode('${sha(b)}','hex')`),'1');
assert.equal(query(`SELECT count(*) FROM ${audit}`),'14');
intact();
console.log('CA4 cascada Auth externa del último permitida y auditada, 14 eventos, sin permisos residuales');

// La segunda conexión intenta retirar al relevo mientras la primera todavía
// no confirmó su suspensión. Exigir contención observada y nueva lectura.
async function concurrent(left,right) {
  const client=()=>{
    const pg=spawn('/usr/lib/postgresql/17/bin/psql',
      ['-X','-w','-qAt','-d','access_lab','-U','postgres','-v','ON_ERROR_STOP=1','-v','VERBOSITY=sqlstate'],
      {timeout:12000,stdio:['pipe','pipe','pipe']});
    const closed=once(pg,'close');
    const lines=createInterface({input:pg.stdout})[Symbol.asyncIterator]();
    let denied=false;
    pg.stderr.on('data',bytes=>{ if(bytes.includes('P0001')) denied=true; });
    pg.stdin.write('SELECT pg_backend_pid();\n');
    return {pg,closed,line:async()=>(await lines.next()).value,denied:()=>denied};
  };
  const x=client(), y=client();
  try {
    const firstPid=Number(await x.line()), secondPid=Number(await y.line());
    assert.ok(firstPid>0 && secondPid>0 && firstPid!==secondPid);
    x.pg.stdin.write(operation(left)+"\nSELECT 'preparada';\n");
    assert.equal(await x.line(),'preparada');
    // Esperar el vaciado del contrato completo antes de sondear con execFileSync.
    const flushed=once(y.pg.stdin,'finish');
    y.pg.stdin.end(operation(right)+'COMMIT;\n');
    await flushed;
    const start=performance.now();
    while (fixture(`SELECT ${firstPid}=ANY(pg_blocking_pids(${secondPid}))`)!=='t') {
      assert.ok(performance.now()-start<1500,'Sin contención verificable');
    }
    x.pg.stdin.end('COMMIT;\n');
    assert.equal((await x.closed)[0],0);
    assert.equal((await y.closed)[0],3);
    assert.ok(y.denied());
    assert.equal(query(`SELECT count(*) FROM ${audit} WHERE order_hash=decode('${left.id}','hex')
      AND approval_hash=decode('${sha(JSON.stringify(left))}','hex')`),'1');
    assert.equal(query(`SELECT count(*) FROM ${audit} WHERE order_hash=decode('${right.id}','hex')`),'0');
    intact();
    console.log('CA4 dos conexiones en contención confirmada, suspensión aceptada, retirada denegada y solo un evento');
  } finally {
    for(const c of [x,y]) if(c.pg.exitCode===null)c.pg.kill();
  }
}
