// Puerto privado sin transporte. No se instala en PostgREST ni recibe entradas HTTP.
// El custodio autentica al operador y verifica por canales independientes la orden,
// su aprobación y el destino. Solo se parametrizan huellas, versión y plazo.
import { membershipGuard as guard } from './contrato.mjs';

export const rowReceipt = `encode(sha256(convert_to(concat_ws('|','membership-v1',
  user_id::text,tableoid::text,xmin::text,ctid::text,active::text,account_status,role),'UTF8')),'hex')`;

export const membershipSQL = `
DO $membership$
DECLARE
  raw text := current_setting('sm.membership_order',true);
  req jsonb := raw::jsonb;
  act text := req->>'action';
  mode text := req->>'mode';
  proof text[];
  was_active boolean;
  verified uuid;
  approval text := current_setting('sm.approval',true);
  who uuid;
  stamp timestamptz;
  n int;
  subject text := req->>'subject';
  order_id text := req->>'id';
  op text := req->>'operator';
  witness text;
BEGIN
  SET LOCAL search_path=pg_catalog;
  SET LOCAL lock_timeout='2s';
  IF session_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
     OR current_setting('transaction_isolation')<>'read committed'
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole AND rolbypassrls)
     OR current_setting('server_version_num')::int/10000<>17
  THEN RAISE EXCEPTION 'Operador privado requerido'; END IF;
  witness := encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',
    current_setting('cluster_name'),current_database(),'admin_privado.signing_keys'::regclass::oid::text),'UTF8')),'hex');
  -- El modo forma parte de los bytes aprobados. La retirada de una fila ya
  -- suspendida no necesita relevo. Se verifica su estado tras tomar el bloqueo.
  IF act='alta' AND NOT req ? 'mode' THEN
    proof:=ARRAY['email','factor','session'];
  ELSIF mode='ordinaria' AND act IN ('suspension','retirada') THEN
    proof:=CASE WHEN act='retirada' AND NOT req ? 'successor' THEN ARRAY['receipt']
                ELSE ARRAY['receipt','successor','successor_receipt','session'] END;
  ELSIF mode='emergencia' AND act='suspension' THEN
    proof:=ARRAY['receipt'];
  ELSIF mode='retorno' AND act='retirada' THEN
    proof:=ARRAY['receipt','alta_event'];
  END IF;
  IF (jsonb_typeof(req)='object' AND raw IS JSON OBJECT WITH UNIQUE KEYS
      AND proof IS NOT NULL
      AND req->>'target'=witness AND witness=current_setting('sm.expected_target',true)
      AND op=current_setting('sm.operator',true) AND op<>subject
      AND approval=encode(sha256(convert_to(raw,'UTF8')),'hex')
      AND (req->>'since') ~ '^[0-9]{10}$' AND (req->>'until') ~ '^[0-9]{10}$'
      AND (req->>'until')::bigint-(req->>'since')::bigint BETWEEN 1 AND 300
      AND req-ARRAY['action','mode','id','operator','subject','target','since','until']-proof='{}'::jsonb
      AND NOT EXISTS (SELECT FROM unnest(ARRAY['id','target','operator','subject'] || proof) k
          WHERE (jsonb_typeof(req->k)='string' AND req->>k ~ '^[0-9a-f]{64}$') IS NOT TRUE))
    IS NOT TRUE THEN RAISE EXCEPTION 'Orden no acreditada'; END IF;
  PERFORM pg_advisory_xact_lock_shared(28031406);
  IF (${guard}) IS NOT TRUE THEN RAISE EXCEPTION 'Destino incompatible'; END IF;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_admin_reader;
  LOCK TABLE admin_privado.memberships IN SHARE ROW EXCLUSIVE MODE;
  SET LOCAL ROLE NONE;
  REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
  -- Serializar las órdenes y comprobar de nuevo Auth tras cambiar la fila.
  FOR pass IN 1..2 LOOP
    IF (${guard}) IS NOT TRUE THEN RAISE EXCEPTION 'Destino alterado'; END IF;
    stamp:=clock_timestamp();
    IF stamp<to_timestamp((req->>'since')::bigint)
       OR stamp>=to_timestamp((req->>'until')::bigint)
    THEN RAISE EXCEPTION 'Orden vencida o destino alterado'; END IF;
    IF act<>'alta' AND pass=1 THEN
      SELECT user_id,active INTO STRICT who,was_active FROM admin_privado.memberships m
        WHERE encode(sha256(convert_to(user_id::text,'UTF8')),'hex')=subject
          AND ${rowReceipt}=req->>'receipt' AND role='admin' AND account_status='ready'
          AND (act='retirada' OR active)
          AND (mode<>'ordinaria' OR active=(req ? 'successor'))
          -- El alta y su evento se insertan juntos. Rechazar incluso un evento
          -- auténtico de otra encarnación de la misma cuenta.
          AND (mode<>'retorno' OR (active AND EXISTS (
            SELECT FROM admin_privado.access_audit e WHERE e.event='alta' AND e.xmin=m.xmin
              AND e.subject_hash=decode(subject,'hex')
              AND sha256(convert_to(e.event_id::text,'UTF8'))=decode(req->>'alta_event','hex'))));
    END IF;
    IF act='alta' OR (mode='ordinaria' AND was_active) THEN
      SELECT u.id INTO STRICT verified FROM auth.users u
        JOIN auth.mfa_factors f ON f.user_id=u.id
        JOIN auth.sessions s ON s.user_id=u.id AND s.factor_id=f.id
        JOIN auth.mfa_amr_claims a ON a.session_id=s.id
      WHERE encode(sha256(convert_to(u.id::text,'UTF8')),'hex')=
          CASE WHEN act='alta' THEN subject ELSE req->>'successor' END
        AND btrim(u.email)<>'' AND u.email_confirmed_at<=stamp
        AND u.deleted_at IS NULL AND (u.banned_until IS NULL OR u.banned_until<=stamp)
        AND coalesce(u.email_change,'')='' AND u.is_anonymous IS FALSE
        AND f.factor_type='totp' AND f.status='verified'
        AND encode(sha256(convert_to(s.id::text,'UTF8')),'hex')=req->>'session'
        AND s.aal='aal2' AND (s.not_after IS NULL OR s.not_after>stamp)
        AND a.authentication_method='totp' AND a.updated_at BETWEEN s.created_at AND stamp
        AND (act<>'alta' OR (s.created_at>stamp-interval '5 minutes'
          AND encode(sha256(convert_to(u.email,'UTF8')),'hex')=req->>'email'
          AND encode(sha256(convert_to(f.id::text,'UTF8')),'hex')=req->>'factor'));
      IF act='alta' THEN
        who:=verified;
      ELSIF verified=who OR NOT EXISTS (
        SELECT FROM admin_privado.memberships WHERE user_id=verified
          AND active AND role='admin' AND account_status='ready'
          AND ${rowReceipt}=req->>'successor_receipt')
      THEN RAISE EXCEPTION 'Relevo no acreditado'; END IF;
    END IF;
    IF pass=2 THEN
      SELECT count(*) INTO n FROM admin_privado.memberships WHERE user_id=who
        AND active=(act='alta') AND role='admin' AND account_status='ready';
      IF (act='retirada' AND EXISTS (SELECT FROM admin_privado.memberships WHERE user_id=who))
         OR (act<>'retirada' AND n<>1)
         OR NOT EXISTS(SELECT FROM admin_privado.access_audit WHERE event=act AND order_hash=decode(order_id,'hex')
              AND approval_hash=decode(approval,'hex') AND subject_hash=decode(subject,'hex') AND operator_hash=decode(op,'hex'))
         OR clock_timestamp()>=to_timestamp((req->>'until')::bigint)
      THEN RAISE EXCEPTION 'Operación no confirmada'; END IF;
      EXIT;
    END IF;
    -- La unicidad de orden y aprobación se exige al insertar el evento, en la misma transacción.
    IF act='alta' AND (SELECT version FROM public.studiamatch_version_certificacion) IN ('20261228144341','20261229032727') THEN RAISE EXCEPTION 'Se exige invitación'; END IF;
    IF act='alta' AND EXISTS(SELECT FROM admin_privado.memberships WHERE user_id=who)
      THEN RAISE EXCEPTION 'Orden consumida o membresía previa'; END IF;
    GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_admin_reader;
    IF NOT row_security_active('admin_privado.memberships') OR NOT row_security_active('admin_privado.access_audit')
      THEN RAISE EXCEPTION 'RLS requerida'; END IF;
    PERFORM set_config('sm.target_user',who::text,true);
    IF act='alta' THEN
      CREATE POLICY manage_once ON admin_privado.memberships FOR INSERT TO sm_admin_reader
        WITH CHECK(user_id=current_setting('sm.target_user')::uuid AND active AND account_status='ready' AND role='admin');
      INSERT INTO admin_privado.memberships(user_id,active,account_status,role) VALUES(who,true,'ready','admin');
    ELSIF act='suspension' THEN
      CREATE POLICY manage_once ON admin_privado.memberships FOR UPDATE TO sm_admin_reader
        USING(user_id=current_setting('sm.target_user')::uuid AND active)
        WITH CHECK(user_id=current_setting('sm.target_user')::uuid AND NOT active);
      UPDATE admin_privado.memberships SET active=false WHERE user_id=who AND active;
    ELSE
      CREATE POLICY manage_once ON admin_privado.memberships FOR DELETE TO sm_admin_reader
        USING(user_id=current_setting('sm.target_user')::uuid);
      DELETE FROM admin_privado.memberships WHERE user_id=who;
    END IF;
    GET DIAGNOSTICS n=ROW_COUNT;
    IF n<>1 THEN RAISE EXCEPTION 'Cambio no confirmado'; END IF;
    DROP POLICY manage_once ON admin_privado.memberships;
    CREATE POLICY log_once ON admin_privado.access_audit FOR INSERT TO sm_admin_reader
      WITH CHECK(subject_hash=sha256(convert_to(current_setting('sm.target_user'),'UTF8'))
        AND order_hash=decode(current_setting('sm.membership_order')::jsonb->>'id','hex'));
    INSERT INTO admin_privado.access_audit(event_id,event,subject_hash,operator_hash,order_hash,approval_hash)
      VALUES(gen_random_uuid(),act,decode(subject,'hex'),decode(op,'hex'),decode(order_id,'hex'),decode(approval,'hex'));
    IF NOT FOUND THEN RAISE EXCEPTION 'Cambio sin acuse'; END IF;
    DROP POLICY log_once ON admin_privado.access_audit;
    SET LOCAL ROLE NONE;
    REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
  END LOOP;
EXCEPTION WHEN unique_violation THEN
  RAISE EXCEPTION 'Orden o aprobación consumida';
WHEN no_data_found OR too_many_rows THEN
  RAISE EXCEPTION 'Identidad, MFA o fila no acreditada';
END
$membership$;`;
