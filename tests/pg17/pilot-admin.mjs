// Solo el clúster desechable de free-nueva.sh. Dobles de Auth, sin firma ni conexiones a proveedores.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { membershipSQL, rowReceipt } from '../../db/free-nueva/membresia.mjs';

export function adminBank(sql,sha,denied) {
  const a=randomUUID(), b=randomUUID();
  const factor=randomUUID(), session=randomUUID(), fb=randomUUID(), sb=randomUUID();
  const operator=sha(randomUUID());
  const target=sql(`SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',
    current_setting('cluster_name'),current_database(),'admin_privado.signing_keys'::regclass::oid::text),'UTF8')),'hex')`);
  const users=(id,email,f,s)=>`
    INSERT INTO auth.users VALUES ('${id}','${email}',now()-interval '1 day',NULL,NULL,NULL,false);
    INSERT INTO auth.mfa_factors VALUES ('${f}','${id}','totp','verified');
    INSERT INTO auth.sessions VALUES ('${s}','${id}','${f}','aal2',now()-interval '1 minute',now()+interval '1 hour');
    INSERT INTO auth.mfa_amr_claims VALUES ('${s}','totp',now());`;
  execFileSync('/usr/lib/postgresql/17/bin/psql',['-X','-w','-qAt','-v','ON_ERROR_STOP=1','-d','replay_lab','-U','supabase_admin'],{
    input:`ALTER TABLE auth.users ADD email text, ADD email_confirmed_at timestamptz, ADD email_change text,
      ADD deleted_at timestamptz, ADD banned_until timestamptz, ADD is_anonymous boolean;
      CREATE TABLE auth.mfa_factors(id uuid PRIMARY KEY,user_id uuid,factor_type text,status text);
      CREATE TABLE auth.sessions(id uuid PRIMARY KEY,user_id uuid,factor_id uuid,aal text,created_at timestamptz,not_after timestamptz);
      CREATE TABLE auth.mfa_amr_claims(session_id uuid,authentication_method text,updated_at timestamptz);
      ${users(a,'a@example.invalid',factor,session)}${users(b,'b@example.invalid',fb,sb)}`,timeout:10000});
  const now=()=>Math.floor(Date.now()/1000);
  const row=id=>sql(`SELECT ${rowReceipt} FROM admin_privado.memberships WHERE user_id='${id}'`);
  const state=()=>sql(`SELECT count(*),count(*) FILTER (WHERE active AND role='admin' AND account_status='ready'),
    (SELECT count(*) FROM admin_privado.access_audit WHERE event<>'rol_admin') FROM admin_privado.memberships`);
  const order=(action,id=a)=>({action,subject:sha(id),operator,id:sha(randomUUID()),target,since:now()-10,until:now()+120,
    ...(action==='alta'?{email:sha(id===a?'a@example.invalid':'b@example.invalid'),session:sha(id===a?session:sb),factor:sha(id===a?factor:fb)}
      :{mode:'ordinaria',receipt:row(id),...(action==='suspension'?{successor:sha(b),successor_receipt:row(b),session:sha(sb)}:{})})});
  const query=(o,code=membershipSQL)=>`BEGIN; SET LOCAL sm.membership_order='${JSON.stringify(o)}';
    SET LOCAL sm.approval='${sha(JSON.stringify(o))}'; SET LOCAL sm.expected_target='${target}';
    SET LOCAL sm.operator='${operator}'; ${code} COMMIT;`;
  function apply(o){
    sql(query(o));
    assert.equal(sql(`SELECT count(*) FROM admin_privado.access_audit WHERE event='${o.action}'
      AND order_hash=decode('${o.id}','hex') AND approval_hash=decode('${sha(JSON.stringify(o))}','hex')
      AND subject_hash=decode('${o.subject}','hex') AND operator_hash=decode('${operator}','hex')`),'1');
    assert.equal(sql(`SELECT NOT pg_has_role('sm_admin_reader','SET,USAGE') AND NOT pg_has_role('sm_catalog_owner','SET,USAGE')
      AND NOT has_table_privilege('postgres','admin_privado.memberships','INSERT,UPDATE,DELETE')
      AND NOT has_table_privilege('postgres','admin_privado.access_audit','INSERT,UPDATE,DELETE')`),'t');
  }
  apply(order('alta',b));
  const keep=row(b);
  let n=1;
  function cycle(label,pilot) {
    if(pilot){
      const before=state();
      denied(query(order('alta')),'Se exige invitación');
      denied(query(order('retirada',b)),'Identidad, MFA o fila no acreditada');
      assert.equal(state(),before);
      assert.equal(row(b),keep);
      console.log(label,'alta directa bloqueada y titular protegido');
      return;
    }
    const o=order('alta');
    assert.equal(state(),'1|1|'+n);
    denied(query({...o,factor:sha(fb)}),'Identidad, MFA o fila no acreditada');
    denied(query({...o,operator:sha('otro')}),'Orden no acreditada');
    denied(query(o).replace('BEGIN;', 'BEGIN; ALTER VIEW public.studiamatch_version_certificacion SET (security_barrier=false);'),'Destino incompatible');
    assert.equal(state(),'1|1|'+n);
    apply(o);
    assert.equal(state(),'2|2|'+(++n));
    denied(query(o),'Orden consumida');
    const suspend=order('suspension');
    denied(query({...suspend,successor_receipt:sha('otro')}),'Relevo no acreditado');
    apply(suspend);
    assert.equal(state(),'2|1|'+(++n));
    denied(query(order('retirada',b)),'Identidad, MFA o fila no acreditada');
    apply(order('retirada'));
    assert.equal(state(),'1|1|'+(++n));
    assert.equal(row(a),'');
    assert.equal(row(b),keep);
    console.log(label,'alta, suspensión con relevo y retirada auditadas. Último activo conservado, rechazo de deriva, repetición, MFA y orden ajenas. Eventos',n);
  };
  return {cycle,actor:b};
}
