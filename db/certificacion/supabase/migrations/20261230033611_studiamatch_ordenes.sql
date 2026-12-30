DO $certificacion$
DECLARE
  actual text;
  definition text;
  original text;
  replacement text;
  before_roles pg_auth_members[];
  marker oid:='public.studiamatch_version_certificacion'::regclass;
  original_acl aclitem[]:=(SELECT relacl FROM pg_class WHERE oid=marker);
BEGIN
  SET LOCAL search_path=pg_catalog;
  SET LOCAL lock_timeout='2s';
  IF current_setting('server_version_num')::int/10000<>17 OR session_user<>'postgres' OR current_user<>session_user
    OR current_setting('role')<>'none' OR current_setting('transaction_isolation')<>'read committed'
    OR NOT EXISTS(SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole AND rolbypassrls)
    OR current_setting('createrole_self_grant')<>''
  THEN RAISE EXCEPTION 'Instalador no compatible'; END IF;
  PERFORM pg_advisory_xact_lock(28031406);
  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  IF (((SELECT count(*)=5 AND bool_and(
  NOT (r.rolsuper OR r.rolbypassrls OR r.rolcanlogin OR r.rolinherit OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication)
  AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid)
  AND NOT EXISTS(SELECT FROM pg_auth_members m JOIN pg_roles u ON m.member=u.oid WHERE m.roleid=r.oid
    AND NOT (u.rolname='postgres' AND m.admin_option AND NOT m.inherit_option AND NOT m.set_option)
    AND NOT (u.rolname=r.rolname||'_client' AND m.grantor='postgres'::regrole AND NOT m.admin_option
      AND NOT m.inherit_option AND m.set_option AND u.rolcanlogin AND NOT u.rolinherit
      AND NOT (u.rolsuper OR u.rolbypassrls OR u.rolcreaterole OR u.rolcreatedb OR u.rolreplication)
      AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=u.oid AND roleid<>r.oid)
      AND (SELECT count(*)=1 AND bool_and(a.grantor=10 AND a.member='postgres'::regrole
            AND a.admin_option AND NOT a.inherit_option AND NOT a.set_option)
           FROM pg_auth_members a WHERE a.roleid=u.oid)))
  AND NOT has_schema_privilege(r.oid,'catalogo_privado','CREATE')
  AND NOT has_schema_privilege(r.oid,'admin_privado','USAGE,CREATE')
  AND NOT EXISTS(SELECT FROM pg_class t WHERE t.relkind='r' AND t.relnamespace IN
    (to_regnamespace('admin_privado'),to_regnamespace('catalogo_privado')) AND
      has_any_column_privilege(r.oid,t.oid,'SELECT,UPDATE,INSERT,REFERENCES')))
 FROM pg_roles r WHERE r.rolname IN ('sm_cert_site','sm_cert_panel','sm_cert_flow','sm_cert_approve','sm_cert_enrol')) AND (SELECT count(*)=5 AND bool_and(
  (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT inherit_option AND NOT set_option)
   FROM pg_auth_members WHERE roleid=r.oid))
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol','sm_cert_panel','sm_cert_site','sm_cert_flow','sm_cert_approve'))
 AND (SELECT count(*) IN (0,5) AND coalesce(bool_and(NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)
   AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
   AND (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT set_option AND NOT inherit_option)
        FROM pg_auth_members WHERE roleid=r.oid)),true)
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol_client','sm_cert_panel_client','sm_cert_site_client','sm_cert_flow_client','sm_cert_approve_client'))) AND (WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
 r AS (SELECT c.*,n.nspname||'.'||c.relname AS label FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.oid IN (SELECT oid FROM ns) OR n.nspname='public'),
 roles AS (SELECT * FROM pg_roles WHERE rolname IN ('sm_catalog_owner','sm_admin_reader')),
 api AS (SELECT oid,rolname,rolsuper FROM pg_roles WHERE rolname IN ('postgres','anon','authenticated','service_role',
   'supabase_storage_admin','supabase_realtime_admin','authenticator')),
 items(x) AS (
 SELECT jsonb_build_array('ns',nspname,pg_get_userbyid(nspowner),nspacl::text) FROM ns
 UNION ALL SELECT jsonb_build_array('role',rolname,rolsuper,rolcanlogin,rolbypassrls,rolinherit,rolcreaterole,rolcreatedb,rolreplication) FROM roles
 UNION ALL SELECT jsonb_build_array('grant',pg_get_userbyid(roleid),pg_get_userbyid(member),CASE WHEN roleid IN (SELECT oid FROM roles) THEN grantor=10 ELSE grantor='supabase_admin'::regrole END,
   admin_option,inherit_option,set_option)
   FROM pg_auth_members WHERE roleid IN (SELECT oid FROM roles) OR member IN (SELECT oid FROM roles)
    OR roleid IN (SELECT oid FROM api WHERE rolname<>'postgres')
    OR (roleid IN ('pg_read_all_data'::regrole,'pg_write_all_data'::regrole) AND member='postgres'::regrole)
 UNION ALL SELECT jsonb_build_array('api',a.rolname,a.rolsuper,
   has_schema_privilege(a.oid,'public','USAGE'),
   pg_has_role(a.oid,'pg_read_all_data','MEMBER'),
   pg_has_role(a.oid,'pg_write_all_data','MEMBER'),pg_has_role(a.oid,'authenticated','USAGE'),
   pg_has_role(a.oid,'authenticated','SET'),has_function_privilege(a.oid,to_regprocedure('public.admin_signed_rpc(text,jsonb,text)'),'EXECUTE'),
   EXISTS(SELECT FROM ns WHERE has_schema_privilege(a.oid,ns.oid,'USAGE,CREATE')),
   ARRAY(SELECT label FROM r WHERE relkind IN ('r','v') AND has_table_privilege(a.oid,r.oid,'SELECT') ORDER BY label COLLATE "C"))
 FROM api a
 UNION ALL SELECT jsonb_build_array('owner',oid::regrole::text,has_schema_privilege(oid,'public','CREATE'),
    has_schema_privilege(oid,'extensions','USAGE,CREATE'),has_database_privilege(oid,current_database(),'CREATE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE WITH GRANT OPTION')) FROM roles
 UNION ALL SELECT jsonb_build_array('rel',label,relkind,pg_get_userbyid(relowner),relacl::text,reloptions,relrowsecurity,relforcerowsecurity,
   CASE WHEN relkind='v' THEN pg_get_viewdef(oid,false) WHEN relkind='i' THEN pg_get_indexdef(oid) END) FROM r
 UNION ALL SELECT jsonb_build_array('att',label,attnum,attname,format_type(atttypid,atttypmod),attnotnull,
    attacl::text,attgenerated,attidentity,pg_get_expr(adbin,adrelid)) FROM r JOIN pg_attribute ON attrelid=r.oid
    LEFT JOIN pg_attrdef ON adrelid=attrelid AND adnum=attnum WHERE attnum>0
 UNION ALL SELECT jsonb_build_array('chk',label,conname,convalidated,pg_get_constraintdef(c.oid)) FROM r JOIN pg_constraint c ON conrelid=r.oid
 UNION ALL SELECT jsonb_build_array('trg',label,tgenabled,CASE WHEN NOT tgisinternal THEN pg_get_triggerdef(t.oid) END)
   FROM r JOIN pg_trigger t ON tgrelid=r.oid
 UNION ALL SELECT jsonb_build_array('rule',label,rulename,ev_enabled,pg_get_ruledef(w.oid)) FROM r JOIN pg_rewrite w ON ev_class=r.oid
   WHERE rulename<>'_RETURN'
 UNION ALL SELECT jsonb_build_array('rls',label,polname,polcmd,polpermissive,
   ARRAY(SELECT pg_get_userbyid(u) FROM unnest(polroles) u),pg_get_expr(polqual,polrelid),pg_get_expr(polwithcheck,polrelid))
   FROM r JOIN pg_policy ON polrelid=r.oid
 UNION ALL SELECT jsonb_build_array('fn',pg_get_functiondef(p.oid),pg_get_userbyid(proowner),proacl::text)
   FROM pg_proc p WHERE pronamespace IN (SELECT oid FROM ns) OR pronamespace='public'::regnamespace
)
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='eec6858af324d5aeb93384724899cda57868b43220ec1ed8ecdcd92d11c9ce99' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941')
       AND right(statements[1],15)=('$certifica'||'cion$') THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 012 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  -- El custodio de instalación no concede login ni acceso de aplicación.
  IF EXISTS(SELECT FROM catalogo_privado.pair_event) OR EXISTS(SELECT FROM catalogo_privado.flow_batch)
    OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
         ON i.id=p.institution_id WHERE NOT i.is_active AND NOT p.is_active)<>28
  THEN RAISE EXCEPTION 'Se requiere el piloto sin iniciar'; END IF;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  GRANT CREATE ON SCHEMA catalogo_privado TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  CREATE TABLE admin_privado.order_keys (
    purpose text PRIMARY KEY CHECK(purpose IN ('operator','verifier')),
    principal bytea NOT NULL UNIQUE CHECK(octet_length(principal)=32),
    k bytea NOT NULL UNIQUE CHECK(octet_length(k)=32),
    expires timestamptz NOT NULL CHECK(isfinite(expires))
  );
  ALTER TABLE admin_privado.order_keys ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.order_keys FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON admin_privado.order_keys FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY inspect ON admin_privado.order_keys FOR SELECT TO sm_admin_reader USING(true);
  CREATE POLICY provision ON admin_privado.order_keys TO sm_admin_reader
    USING(session_user='postgres') WITH CHECK(session_user='postgres');

  -- La firma de servicio no acredita a una persona. No devolver material de firma.
  CREATE FUNCTION catalogo_privado.order_proof(payload text, signatures jsonb, human bytea)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
  DECLARE krow order_keys; result jsonb:='{}'; member text;
  BEGIN
    LOCK TABLE memberships,order_keys IN SHARE MODE;
    SELECT coalesce(generation::text,'legacy') INTO STRICT member FROM memberships
      WHERE active AND role='admin' AND account_status='ready' AND sha256(convert_to(user_id::text,'UTF8'))=human;
    FOR krow IN SELECT * FROM order_keys WHERE expires>clock_timestamp() LOOP
      IF human=krow.principal OR sha256(hmac_sha256(convert_to('sm-order-013/'||krow.purpose||chr(10)||payload,'UTF8'),krow.k))
         IS DISTINCT FROM decode(signatures->>krow.purpose,'hex')
      THEN RAISE EXCEPTION 'Prueba independiente inválida'; END IF;
      result:=result||jsonb_build_object(krow.purpose,encode(krow.principal,'hex'));
    END LOOP;
    IF NOT result ?& ARRAY['operator','verifier'] THEN RAISE EXCEPTION 'Falta separación'; END IF;
    RETURN result||jsonb_build_object('generation',member);
  END $fn$;
  REVOKE ALL ON FUNCTION catalogo_privado.order_proof(text,jsonb,bytea) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.order_proof(text,jsonb,bytea) TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  REVOKE CREATE ON SCHEMA catalogo_privado FROM sm_admin_reader;
  SET LOCAL ROLE NONE;
  REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  CREATE TABLE catalogo_privado.pilot_order (
    ref uuid PRIMARY KEY, fingerprint bytea NOT NULL UNIQUE CHECK(octet_length(fingerprint)=32),
    target text NOT NULL, institution uuid NOT NULL REFERENCES institutions, address text NOT NULL,
    operation text NOT NULL CHECK(operation IN ('enable','disable','FG1','FG2','FG3','origin')),
    rule_hash text NOT NULL, pair_hash text NOT NULL, human bytea NOT NULL, principals jsonb NOT NULL,
    proofs jsonb NOT NULL, proposed timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires timestamptz NOT NULL, horizon timestamptz NOT NULL, source_until timestamptz,
    confirmed timestamptz, reason text, panel_request uuid UNIQUE, role_proof text,
    consumed timestamptz, transaction_id xid8 UNIQUE,
    CHECK(expires>proposed AND expires<=proposed+interval '300 seconds'),
    CHECK(confirmed IS NULL OR (confirmed>=proposed AND confirmed<expires AND reason IS NOT NULL
      AND panel_request IS NOT NULL AND role_proof IS NOT NULL)),
    CHECK(consumed IS NULL OR (confirmed IS NOT NULL AND consumed>=confirmed AND consumed<expires AND transaction_id IS NOT NULL))
  );
  ALTER TABLE pilot_order ENABLE ROW LEVEL SECURITY;
  ALTER TABLE pilot_order FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON pilot_order FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY orders_read ON pilot_order FOR SELECT TO sm_catalog_owner USING(true);
  CREATE POLICY orders_submit ON pilot_order FOR INSERT TO sm_catalog_owner WITH CHECK(session_user='postgres');
  CREATE POLICY orders_advance ON pilot_order FOR UPDATE TO sm_catalog_owner
    USING(consumed IS NULL) WITH CHECK(confirmed IS NOT NULL);

  -- Testigo calculado por el servidor. El sobre se firma sin volver a serializar la orden.
  CREATE FUNCTION catalogo_privado.order_target() RETURNS text LANGUAGE sql STABLE SET search_path=pg_catalog AS $fn$
    SELECT encode(sha256(convert_to(concat_ws('|','sm-pair-v1',current_setting('cluster_name'),
      current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),'UTF8')),'hex')
  $fn$;
  CREATE FUNCTION catalogo_privado.propose_order(raw text, signatures jsonb) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE
    item jsonb:=raw::jsonb; pair_op boolean:=item?'action'; q jsonb:=CASE WHEN pair_op THEN item ELSE item->'order' END;
    op text:=CASE WHEN pair_op THEN q->>'action' WHEN item->>'kind'='origin' THEN 'origin' ELSE q->>'station' END;
    who uuid:=(q->>'institution')::uuid; id uuid; address text; source_end timestamptz;
    rule text; base text; subject bytea; policy pair_event; approval jsonb; cap timestamptz;
    unit int:=CASE WHEN pair_op THEN 1 ELSE 1000 END;
    starts timestamptz:=to_timestamp((item->>'since')::bigint::float8/unit);
    finish timestamptz:=to_timestamp((item->>'until')::bigint::float8/unit);
    pin bytea:=sha256(convert_to(raw,'UTF8')); target text:=order_target();
  BEGIN
    PERFORM pg_advisory_xact_lock_shared(28031406);
    PERFORM pg_advisory_xact_lock(28031407);
    IF (session_user='postgres' AND raw IS JSON OBJECT WITH UNIQUE KEYS AND octet_length(raw)<=32768
      AND signatures-ARRAY['operator','verifier']='{}' AND signatures->>'operator' ~ '^[0-9a-f]{64}$'
      AND signatures->>'verifier' ~ '^[0-9a-f]{64}$' AND starts<=clock_timestamp() AND clock_timestamp()<finish
      AND finish-starts<=interval '300 seconds' AND NOT q?'scheduled' AND who::text=q->>'institution'
      AND (pair_op AND op IN ('enable','disable') AND q->>'target'=target
        OR NOT pair_op AND (item->>'kind'='origin' OR (item->>'kind'='run' AND op IN ('FG1','FG2','FG3')))))
      IS NOT TRUE THEN RAISE EXCEPTION 'Propuesta inválida'; END IF;
    IF EXISTS(SELECT FROM pilot_order x WHERE x.institution=who AND x.consumed IS NULL AND x.expires>clock_timestamp())
      THEN RAISE EXCEPTION 'Orden pendiente'; END IF;
    SELECT i.website_url INTO STRICT base FROM institutions i JOIN institution_profiles p ON i.id=p.institution_id
      WHERE i.id=who AND i.is_active=(op<>'enable') AND i.is_active=p.is_active
        AND encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex')=q->>'pair';
    base:=substring(base FROM '^https://[^/]+');
    address:=CASE base WHEN 'https://dmc.pe' THEN base||'/producto/curso-mlops-llmops'
      WHEN 'https://www.datapath.ai' THEN base||'/rutas/bootcamp-data-engineer'
      WHEN 'https://posgrado.utec.edu.pe' THEN base||'/cursos/programa-en-python' END;
    IF address IS NULL THEN RAISE EXCEPTION 'Fuente fuera del piloto'; END IF;
    IF op='enable' THEN
      cap:=to_timestamp((q->>'auto_until')::bigint);
      rule:=q->>'extractor';
      IF (cap>=finish AND cap<=starts+interval '24 hours' AND rule ~ '^[a-f0-9]{64}$'
        AND NOT EXISTS(SELECT FROM pair_event p WHERE p.institution_id=who OR p.site_type=q->>'site_type')) IS NOT TRUE
        THEN RAISE EXCEPTION 'Ventana de calidad inválida'; END IF;
    ELSE
      SELECT * INTO STRICT policy FROM pair_event p WHERE p.institution_id=who AND p.active
        AND p.origin=base AND encode(p.pair_hash,'hex')=q->>'pair';
      cap:=policy.auto_until; rule:=encode(policy.extractor,'hex');
      IF op<>'disable' AND (finish>cap OR EXISTS(SELECT FROM flow_batch b WHERE b.institution_id=who AND b.phase<>'done'))
        THEN RAISE EXCEPTION 'Plazo o recibo pendiente'; END IF;
    END IF;
    IF pair_op THEN
      id:=(q->>'id')::uuid; subject:=decode(q->>'approver','hex');
      IF q->>'origin' IS DISTINCT FROM base OR (op='disable' AND (q->>'previous')::uuid IS DISTINCT FROM policy.order_id)
        THEN RAISE EXCEPTION 'Destino de par inválido'; END IF;
    ELSE
      subject:=policy.approver_hash;
      IF op='origin' THEN
        id:=(q->>'approval')::uuid; source_end:=(q->>'until')::timestamptz;
        IF (q->>'origin'=base AND decode(q->>'actor','hex')=subject AND source_end<=cap AND source_end>=finish
          AND EXISTS(SELECT FROM source_proposal p JOIN flow_batch b USING(batch)
            JOIN flow_receipt r ON r.batch=b.batch AND r.item=p.item
            WHERE p.source_id=(q->>'proposal')::uuid AND p.institution_id=who AND p.approval_id IS NULL
            AND p.detail_url=address AND b.phase='done' AND b.operator_hash<>subject AND r.outcome='recorded'))
          IS NOT TRUE THEN RAISE EXCEPTION 'Origen no acreditado'; END IF;
      ELSE
        id:=(q->>'job')::uuid;
        IF op='FG1' AND base='https://dmc.pe' THEN address:=base||'/categoria-producto/cursos'; END IF;
        IF (q->>'url'=address AND (op='FG3' OR q->>'extractor'=rule)
          AND (op='FG1' OR EXISTS(SELECT FROM source_proposal p WHERE p.source_id=(q->>'source')::uuid
            AND p.institution_id=who AND p.detail_url=address AND p.approval_id IS NOT NULL AND p.valid_until>=finish))
          AND (op<>'FG3' OR EXISTS(SELECT FROM decision d JOIN course_state c USING(course_id)
            WHERE d.request_id=(q->>'approval')::uuid AND d.request_id=agreed(d.edition_id) AND d.valid_until>=finish
            AND c.institution_id=who AND c.url=address))) IS NOT TRUE THEN RAISE EXCEPTION 'Ficha no acreditada'; END IF;
      END IF;
    END IF;
    signatures:=jsonb_build_object('operator',encode(sha256(decode(signatures->>'operator','hex')),'hex'),
                           'verifier',encode(sha256(decode(signatures->>'verifier','hex')),'hex'));
    approval:=order_proof(target||chr(10)||encode(pin,'hex'),signatures,subject);
    IF (approval->>'operator'=CASE WHEN pair_op THEN q->>'operator' WHEN op='origin' THEN encode(policy.operator_hash,'hex') ELSE q->>'actor' END
        AND (pair_op OR decode(approval->>'operator','hex')=policy.operator_hash))
        IS NOT TRUE THEN RAISE EXCEPTION 'Operador discordante'; END IF;
    INSERT INTO pilot_order(ref,fingerprint,target,institution,address,operation,rule_hash,pair_hash,human,principals,proofs,expires,horizon,source_until)
      VALUES(id,pin,target,who,address,op,rule,q->>'pair',subject,approval,
        signatures,finish,cap,source_end);
  END $fn$;

  -- Verificar los dos comprobantes de nuevo, incluida la generación del Admin.
  CREATE FUNCTION catalogo_privado.check_order(x pilot_order) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  BEGIN
    IF x.target<>order_target() OR x.principals IS DISTINCT FROM
       order_proof(x.target||chr(10)||encode(x.fingerprint,'hex'),x.proofs,x.human)
       OR clock_timestamp()>=x.expires THEN RAISE EXCEPTION 'Orden sin vigencia'; END IF;
  END $fn$;
  CREATE FUNCTION catalogo_privado.claim_order(raw text, op text) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE x pilot_order;
  BEGIN
    SELECT * INTO STRICT x FROM pilot_order WHERE fingerprint=sha256(convert_to(raw,'UTF8'))
      AND operation=op AND confirmed IS NOT NULL AND consumed IS NULL FOR UPDATE;
    PERFORM check_order(x);
    UPDATE pilot_order SET consumed=clock_timestamp(),transaction_id=pg_current_xact_id() WHERE ref=x.ref;
  END $fn$;

  -- El propio INSERT de pairSQL exige la confirmación. Ni siquiera un cliente 012
  -- con una declaración distinta puede sustituir los bytes del evento.
  CREATE FUNCTION catalogo_privado.ordered_pair() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE raw text:=current_setting('sm.pair_order',true);
  BEGIN
    IF session_user<>'postgres' OR NEW.approval_hash IS DISTINCT FROM sha256(convert_to(raw,'UTF8'))
        OR NEW.order_id IS DISTINCT FROM (raw::jsonb->>'id')::uuid THEN RAISE insufficient_privilege; END IF;
    PERFORM claim_order(raw,CASE WHEN NEW.active THEN 'enable' ELSE 'disable' END);
    RETURN NEW;
  END $fn$;
  CREATE TRIGGER ordered_pair BEFORE INSERT ON pair_event FOR EACH ROW EXECUTE FUNCTION ordered_pair();

  -- La respuesta de conciliación deriva del efecto, nunca del estado del transporte.
  CREATE FUNCTION catalogo_privado.order_inbox(subject bytea) RETURNS jsonb LANGUAGE sql STABLE
    SET search_path=pg_catalog,catalogo_privado,pg_temp SET timezone='UTC' AS $fn$
    SELECT coalesce(jsonb_agg(row_data ORDER BY proposed DESC),'[]') FROM (
      SELECT x.proposed,jsonb_build_object('ref',x.ref,'digest',encode(x.fingerprint,'hex'),
        'action',x.operation,'name',i.name,'url',x.address,'target',x.target,'rule',x.rule_hash,
        'operator',x.principals->>'operator','expires',x.expires,'until',coalesce(x.source_until,x.horizon),
        'state',CASE WHEN x.consumed IS NOT NULL THEN CASE
          WHEN x.operation IN ('enable','disable') AND EXISTS(SELECT FROM pair_event e WHERE e.order_id=x.ref
            AND e.approval_hash=x.fingerprint) THEN 'recorded'
          WHEN x.operation='origin' AND EXISTS(SELECT FROM source_proposal p WHERE p.approval_id=x.ref
            AND p.approved_by=subject) THEN 'recorded'
          WHEN EXISTS(SELECT FROM flow_batch b JOIN flow_receipt r USING(batch,station,institution_id)
            WHERE b.batch=x.ref AND b.phase='done' AND r.outcome='recorded') THEN 'recorded'
          ELSE 'consumed' END
          WHEN x.expires<=statement_timestamp() THEN 'expired'
          WHEN x.confirmed IS NOT NULL THEN 'confirmed' ELSE 'pending' END) row_data
      FROM pilot_order x JOIN institutions i ON i.id=x.institution WHERE x.human=subject
      ORDER BY x.proposed DESC LIMIT 12
    ) recent
  $fn$;
  REVOKE ALL ON FUNCTION order_target(),propose_order(text,jsonb),check_order(pilot_order),
    claim_order(text,text),ordered_pair(),order_inbox(bytea) FROM PUBLIC,anon,authenticated,service_role;

  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  original:=$old$ELSIF op='manage' THEN$old$;
  replacement:=$new$ELSIF op='manage' AND args->>'action'='confirm_order' THEN
    DECLARE x pilot_order;
    BEGIN
      IF (business='admin' AND args-ARRAY['action','ref','digest','reason']='{}'
        AND jsonb_typeof(args->'reason')='string' AND length(btrim(args->>'reason')) BETWEEN 8 AND 500
        AND args->>'reason' !~ '[[:cntrl:]@]') IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
      SELECT * INTO STRICT x FROM pilot_order po WHERE po.ref=(args->>'ref')::uuid AND human=who
        AND encode(fingerprint,'hex')=args->>'digest' AND confirmed IS NULL FOR UPDATE;
      PERFORM check_order(x);
      UPDATE pilot_order SET confirmed=clock_timestamp(),reason=btrim(args->>'reason'),
        panel_request=request,role_proof=q->>'roleProof' WHERE pilot_order.ref=x.ref;
      result:=jsonb_build_object('event',request,'committed',true);
    END;
  ELSIF op='manage' THEN$new$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Panel incompatible'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$'flows',schedule_status()$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Bandeja incompatible'; END IF;
  EXECUTE replace(definition,original,$new$'flows',schedule_status(),'orders',order_inbox(who)$new$);

  -- Se conserva la firma del puerto HTTPS 008. Desde 013 la autorización
  -- exige el documento completo en el parámetro JSON, no un resumen del job.
  definition:=pg_get_functiondef('catalogo_privado.admit_station(jsonb)'::regprocedure);
  original:=$old$DECLARE who uuid:=(q->>'institution')::uuid;$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Admisión incompatible'; END IF;
  definition:=replace(definition,original,$new$DECLARE raw text:=q->>'command';
BEGIN
  q:=raw::jsonb->'order';
  IF (raw::jsonb->>'kind') IS DISTINCT FROM 'run' THEN RAISE insufficient_privilege; END IF;
  DECLARE who uuid:=(q->>'institution')::uuid;$new$);
  original:=$old$  t:=clock_timestamp();$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Reloj incompatible'; END IF;
  definition:=replace(definition,original,$new$  PERFORM claim_order(raw,st);
  t:=clock_timestamp();$new$);
  original:=$old$  RETURN true;$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Retorno incompatible'; END IF;
  EXECUTE replace(definition,original,$new$  IF clock_timestamp()>=(SELECT expires FROM pilot_order WHERE ref=(q->>'job')::uuid)
     THEN RAISE EXCEPTION 'Orden vencida'; END IF;
  RETURN true;
  END;$new$);

  -- El quinto parámetro transporta el texto firmado. El origen efectivo se
  -- recupera de esos bytes después de cotejar todos los demás parámetros.
  definition:=pg_get_functiondef('catalogo_privado.approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamptz)'::regprocedure);
  original:=$old$  IF (ctx->>'origin'=$5$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Origen incompatible'; END IF;
  definition:=replace(definition,original,$new$  DECLARE a jsonb:=origin::jsonb->'order';
  BEGIN
    IF (origin::jsonb->>'kind'='origin' AND (a->>'institution')::uuid=who AND (a->>'proposal')::uuid=proposal
        AND (a->>'approval')::uuid=approval AND decode(a->>'actor','hex')=actor AND decode(a->>'pair','hex')=pair
        AND (a->>'until')::timestamptz=until_at) IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
    PERFORM claim_order(origin,'origin');
    origin:=a->>'origin';
  END;
  IF (ctx->>'origin'=$5$new$);
  original:=$old$  RETURN approval;$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Recibo de origen incompatible'; END IF;
  EXECUTE replace(definition,original,$new$  IF clock_timestamp()>=(SELECT expires FROM pilot_order WHERE ref=approval)
    THEN RAISE EXCEPTION 'Aprobación fuera de plazo'; END IF;
  RETURN approval;$new$);

  -- El lote del piloto nunca recibe el motor guardado ni admite inferencia.
  definition:=pg_get_functiondef('catalogo_privado.engine_for(uuid)'::regprocedure);
  original:=$old$ WHERE b.batch=batch_id AND$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Motor incompatible'; END IF;
  EXECUTE replace(definition,original,$new$ WHERE NOT EXISTS(SELECT FROM pilot_order WHERE ref=batch_id)
   AND b.batch=batch_id AND$new$);
  definition:=pg_get_functiondef('catalogo_privado.run_station(jsonb)'::regprocedure);
  original:=$old$    SELECT engine INTO STRICT motor FROM flow_control WHERE station='FG2';$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Captura incompatible'; END IF;
  EXECUTE replace(definition,original,$new$    IF EXISTS(SELECT FROM pilot_order WHERE ref=job) THEN
      IF trace IS DISTINCT FROM '{"used":false}'::jsonb THEN RAISE EXCEPTION 'La orden excluye inferencia'; END IF;
      motor:=NULL;
    ELSE
      SELECT engine INTO STRICT motor FROM flow_control WHERE station='FG2';
    END IF;$new$);

  definition:=pg_get_functiondef('catalogo_privado.authorized_job(jsonb)'::regprocedure);
  original:=$old$  PERFORM check_running(b);$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Lote incompatible'; END IF;
  EXECUTE replace(definition,original,$new$  PERFORM check_running(b);
  IF NOT EXISTS(SELECT FROM pilot_order x WHERE x.ref=b.batch AND x.consumed IS NOT NULL
      AND x.operation=b.station AND x.institution=b.institution_id AND x.expires>clock_timestamp()
      AND x.horizon>clock_timestamp()) THEN RAISE EXCEPTION 'Orden fuera de plazo'; END IF;$new$);

  -- El permiso interno 013 nunca autoriza una oferta para Site.
  definition:=pg_get_functiondef('catalogo_privado.live_edition(uuid)'::regprocedure);
  original:=$old$WHERE d.request_id=approval AND$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Proyección incompatible'; END IF;
  EXECUTE replace(definition,original,$new$WHERE NOT EXISTS (SELECT FROM catalogo_privado.pilot_order x
      WHERE x.institution=f.institution_id AND x.operation='enable' AND x.consumed IS NOT NULL)
    AND d.request_id=approval AND$new$);
  definition:=pg_get_functiondef('catalogo_privado.require_offer(uuid)'::regprocedure);
  original:=$old$    PERFORM FROM course_state WHERE course_id=d.course_id FOR UPDATE;$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Oferta incompatible'; END IF;
  EXECUTE replace(definition,original,original||$new$
    IF EXISTS(SELECT FROM course_state c JOIN pilot_order x ON x.institution=c.institution_id
        WHERE c.course_id=d.course_id AND x.operation='enable' AND x.consumed IS NOT NULL)
      THEN RAISE EXCEPTION 'Solo revisión interna'; END IF;$new$);
  SET LOCAL search_path=pg_catalog;

  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261230033611'::text AS version;
  SELECT (WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
 r AS (SELECT c.*,n.nspname||'.'||c.relname AS label FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.oid IN (SELECT oid FROM ns) OR n.nspname='public'),
 roles AS (SELECT * FROM pg_roles WHERE rolname IN ('sm_catalog_owner','sm_admin_reader')),
 api AS (SELECT oid,rolname,rolsuper FROM pg_roles WHERE rolname IN ('postgres','anon','authenticated','service_role',
   'supabase_storage_admin','supabase_realtime_admin','authenticator')),
 items(x) AS (
 SELECT jsonb_build_array('ns',nspname,pg_get_userbyid(nspowner),nspacl::text) FROM ns
 UNION ALL SELECT jsonb_build_array('role',rolname,rolsuper,rolcanlogin,rolbypassrls,rolinherit,rolcreaterole,rolcreatedb,rolreplication) FROM roles
 UNION ALL SELECT jsonb_build_array('grant',pg_get_userbyid(roleid),pg_get_userbyid(member),CASE WHEN roleid IN (SELECT oid FROM roles) THEN grantor=10 ELSE grantor='supabase_admin'::regrole END,
   admin_option,inherit_option,set_option)
   FROM pg_auth_members WHERE roleid IN (SELECT oid FROM roles) OR member IN (SELECT oid FROM roles)
    OR roleid IN (SELECT oid FROM api WHERE rolname<>'postgres')
    OR (roleid IN ('pg_read_all_data'::regrole,'pg_write_all_data'::regrole) AND member='postgres'::regrole)
 UNION ALL SELECT jsonb_build_array('api',a.rolname,a.rolsuper,
   has_schema_privilege(a.oid,'public','USAGE'),
   pg_has_role(a.oid,'pg_read_all_data','MEMBER'),
   pg_has_role(a.oid,'pg_write_all_data','MEMBER'),pg_has_role(a.oid,'authenticated','USAGE'),
   pg_has_role(a.oid,'authenticated','SET'),has_function_privilege(a.oid,to_regprocedure('public.admin_signed_rpc(text,jsonb,text)'),'EXECUTE'),
   EXISTS(SELECT FROM ns WHERE has_schema_privilege(a.oid,ns.oid,'USAGE,CREATE')),
   ARRAY(SELECT label FROM r WHERE relkind IN ('r','v') AND has_table_privilege(a.oid,r.oid,'SELECT') ORDER BY label COLLATE "C"))
 FROM api a
 UNION ALL SELECT jsonb_build_array('owner',oid::regrole::text,has_schema_privilege(oid,'public','CREATE'),
    has_schema_privilege(oid,'extensions','USAGE,CREATE'),has_database_privilege(oid,current_database(),'CREATE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE WITH GRANT OPTION')) FROM roles
 UNION ALL SELECT jsonb_build_array('rel',label,relkind,pg_get_userbyid(relowner),relacl::text,reloptions,relrowsecurity,relforcerowsecurity,
   CASE WHEN relkind='v' THEN pg_get_viewdef(oid,false) WHEN relkind='i' THEN pg_get_indexdef(oid) END) FROM r
 UNION ALL SELECT jsonb_build_array('att',label,attnum,attname,format_type(atttypid,atttypmod),attnotnull,
    attacl::text,attgenerated,attidentity,pg_get_expr(adbin,adrelid)) FROM r JOIN pg_attribute ON attrelid=r.oid
    LEFT JOIN pg_attrdef ON adrelid=attrelid AND adnum=attnum WHERE attnum>0
 UNION ALL SELECT jsonb_build_array('chk',label,conname,convalidated,pg_get_constraintdef(c.oid)) FROM r JOIN pg_constraint c ON conrelid=r.oid
 UNION ALL SELECT jsonb_build_array('trg',label,tgenabled,CASE WHEN NOT tgisinternal THEN pg_get_triggerdef(t.oid) END)
   FROM r JOIN pg_trigger t ON tgrelid=r.oid
 UNION ALL SELECT jsonb_build_array('rule',label,rulename,ev_enabled,pg_get_ruledef(w.oid)) FROM r JOIN pg_rewrite w ON ev_class=r.oid
   WHERE rulename<>'_RETURN'
 UNION ALL SELECT jsonb_build_array('rls',label,polname,polcmd,polpermissive,
   ARRAY(SELECT pg_get_userbyid(u) FROM unnest(polroles) u),pg_get_expr(polqual,polrelid),pg_get_expr(polwithcheck,polrelid))
   FROM r JOIN pg_policy ON polrelid=r.oid
 UNION ALL SELECT jsonb_build_array('fn',pg_get_functiondef(p.oid),pg_get_userbyid(proowner),proacl::text)
   FROM pg_proc p WHERE pronamespace IN (SELECT oid FROM ns) OR pronamespace='public'::regnamespace
)
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items) INTO actual;
  IF actual IS DISTINCT FROM 'b7bc5a8a0d76b25ac767a99ac43ad53c2c8c098852443b6deae12a16c613e4c8' THEN RAISE EXCEPTION 'Inventario 013 %',actual; END IF;
END
$certificacion$;
