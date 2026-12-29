DO $certificacion$
DECLARE
  table_name text;
  actual text;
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
 FROM pg_roles r WHERE r.rolname IN ('sm_cert_site','sm_cert_panel','sm_cert_flow','sm_cert_approve','sm_cert_enrol')) AND (WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='4fdff3f699b103c81dc700ac06ebf55ee20a7847f6c19e1adbda162877d96ed5' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261228144341')
    AND (SELECT count(*)=5 AND bool_and(
  (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT inherit_option AND NOT set_option)
   FROM pg_auth_members WHERE roleid=r.oid))
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol','sm_cert_panel','sm_cert_site','sm_cert_flow','sm_cert_approve'))
 AND (SELECT count(*) IN (0,5) AND coalesce(bool_and(NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)
   AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
   AND (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT set_option AND NOT inherit_option)
        FROM pg_auth_members WHERE roleid=r.oid)),true)
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol_client','sm_cert_panel_client','sm_cert_site_client','sm_cert_flow_client','sm_cert_approve_client')) AND pg_has_role('postgres','authenticator','SET')) IS NOT TRUE
  THEN RAISE EXCEPTION 'Se exige 007 exacta y sin clientes activos'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.institution_profiles,catalogo_privado.pair_event IN SHARE MODE;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF EXISTS(SELECT FROM catalogo_privado.pair_event) OR EXISTS(SELECT FROM catalogo_privado.flow_batch)
    OR EXISTS(SELECT FROM catalogo_privado.institutions WHERE is_active)
    OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
      ON i.id=p.institution_id WHERE NOT i.is_active AND NOT p.is_active)<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles WHERE jsonb_array_length(seed_urls)>0)<>19
    OR ((WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items))<>'4fdff3f699b103c81dc700ac06ebf55ee20a7847f6c19e1adbda162877d96ed5'
  THEN RAISE EXCEPTION 'Corte no cerrado'; END IF;
  GRANT sm_catalog_owner,sm_admin_reader,sm_cert_enrol,sm_cert_panel,sm_cert_site,sm_cert_flow,sm_cert_approve TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  GRANT USAGE,CREATE ON SCHEMA catalogo_privado TO authenticator;
  GRANT CREATE ON SCHEMA catalogo_privado TO sm_admin_reader;
  -- pg_stat_ssl solo presenta el canal completo a su propio login.
  SET LOCAL ROLE authenticator;
  CREATE FUNCTION catalogo_privado.https_channel() RETURNS boolean LANGUAGE sql SECURITY DEFINER
  SET search_path=pg_catalog,pg_temp AS $c$
    SELECT login AND db='postgres' AND tls FROM (SELECT session_user='authenticator' AND current_user=session_user AS login,
 pg_catalog.current_database() AS db, EXISTS(SELECT FROM pg_catalog.pg_stat_ssl
 WHERE pid=pg_catalog.pg_backend_pid() AND ssl) AS tls) channel
  $c$;
  REVOKE ALL ON FUNCTION catalogo_privado.https_channel() FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.https_channel() TO sm_admin_reader;
  SET LOCAL ROLE sm_catalog_owner;
  REVOKE USAGE,CREATE ON SCHEMA catalogo_privado FROM authenticator;
  SET LOCAL ROLE sm_admin_reader;
  CREATE TABLE admin_privado.https_keys(
    scope text PRIMARY KEY CHECK(scope IN ('enrol','panel','flow','site','approve')),
    k bytea NOT NULL UNIQUE CHECK(octet_length(k)=32),
    starts timestamptz NOT NULL CHECK(isfinite(starts)),
    expires timestamptz NOT NULL CHECK(isfinite(expires) AND expires>starts));
  CREATE TABLE admin_privado.https_used(
    scope text NOT NULL REFERENCES admin_privado.https_keys(scope),
    nonce uuid PRIMARY KEY, expires timestamptz NOT NULL CHECK(isfinite(expires)));
  CREATE INDEX https_expiry ON admin_privado.https_used(expires);
  ALTER TABLE admin_privado.https_keys ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.https_keys FORCE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.https_used ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.https_used FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON admin_privado.https_keys,admin_privado.https_used FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY service_check ON admin_privado.https_keys FOR SELECT TO sm_admin_reader USING(true);
  CREATE POLICY service_control ON admin_privado.https_keys TO sm_admin_reader
    USING(session_user='postgres') WITH CHECK(session_user='postgres');
  CREATE POLICY consume ON admin_privado.https_used FOR INSERT TO sm_admin_reader WITH CHECK(expires>clock_timestamp());
  CREATE POLICY expired ON admin_privado.https_used FOR SELECT TO sm_admin_reader USING(expires<=clock_timestamp());
  CREATE POLICY purge ON admin_privado.https_used FOR DELETE TO sm_admin_reader USING(expires<=clock_timestamp());
-- Privada del verificador. El gateway puede añadir tiempos sin identificar a un usuario.
CREATE FUNCTION catalogo_privado.https_claims(who text,claims jsonb,service text,verified text)
RETURNS boolean LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,pg_temp AS $claims$
DECLARE
  instant timestamptz:=clock_timestamp();
  origin constant text:='https://qulwlgpjoqkkwzinqsjh.supabase.co';
  field text;
BEGIN
  IF (claims->>'role'=who) IS NOT TRUE THEN RETURN false; END IF;
  IF who='anon' THEN
    IF (claims-ARRAY['role','iat','nbf','exp','iss','ref','aud']='{}'::jsonb
        AND (NOT claims?'ref' OR claims->>'ref'='qulwlgpjoqkkwzinqsjh')
        AND (NOT claims?'iss' OR claims->>'iss' IN ('supabase',origin,origin||'/auth/v1'))
        AND (NOT claims?'aud' OR claims->>'aud' IN ('anon',origin))) IS NOT TRUE
      THEN RETURN false; END IF;
    FOREACH field IN ARRAY ARRAY['iat','nbf','exp'] LOOP
      IF claims?field AND ((claims->field)::text ~ '^[0-9]{10}$'
          AND (to_timestamp((claims->>field)::bigint)>instant)=(field='exp')) IS NOT TRUE
        THEN RETURN false; END IF;
    END LOOP;
    RETURN true;
  END IF;
  -- Panel conserva el límite de sesión del Worker y la revalidación de rol y generación de 007.
  RETURN (who='authenticated' AND claims->>'iss'=origin||'/auth/v1'
    AND claims->>'aal'='aal2' AND claims->>'aud'='authenticated'
    AND (claims->'exp')::text ~ '^[0-9]{10}$' AND to_timestamp((claims->>'exp')::bigint)>instant
    AND EXISTS(SELECT FROM jsonb_array_elements(claims->'amr') x
      WHERE x->>'method'='totp' AND (x->'timestamp')::text ~ '^[0-9]{10}$'
        AND to_timestamp((x->>'timestamp')::bigint)<=instant
        AND CASE WHEN service='panel' THEN EXISTS(
          SELECT FROM admin_privado.memberships m
          WHERE m.user_id=(claims->>'sub')::uuid AND m.active AND m.account_status='ready'
            AND (m.changed_at IS NULL OR m.changed_at<=to_timestamp((x->>'timestamp')::bigint)))
        ELSE service='enrol' AND x->>'timestamp'=verified
          AND to_timestamp((x->>'timestamp')::bigint)>instant-interval '5 minutes' END)) IS TRUE;
END $claims$;
REVOKE ALL ON FUNCTION catalogo_privado.https_claims(text,jsonb,text,text) FROM PUBLIC,anon,authenticated,service_role;
CREATE FUNCTION catalogo_privado.https_authorize(service text,body text,signature text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $g$
DECLARE q jsonb; claims jsonb:=current_setting('request.jwt.claims')::jsonb;
  who text:=current_setting('role'); subject text; deadline timestamptz; expected bytea;
  human boolean; moment timestamptz:=clock_timestamp(); expiry timestamptz;
BEGIN
 IF (catalogo_privado.https_channel() AND current_setting('request.method')='POST'
     AND current_setting('request.path')='/rpc/sm_'||service
     AND body IS JSON OBJECT WITH UNIQUE KEYS AND octet_length(body)<=65536
     AND signature ~ '^[0-9a-f]{64}$' AND who IN ('anon','authenticated')) IS NOT TRUE
 THEN RAISE insufficient_privilege; END IF;
 SELECT admin_privado.hmac_sha256(convert_to('sm-https-008-v1'||chr(10)||body,'UTF8'),k),expires
 INTO STRICT expected,expiry FROM admin_privado.https_keys WHERE scope=service AND starts<=moment;
 IF sha256(expected) IS DISTINCT FROM sha256(decode(signature,'hex')) THEN RAISE insufficient_privilege; END IF;
 q:=body::jsonb;
 deadline:=to_timestamp((q->>'iat')::bigint+30);
 IF (q->>'scope'=service AND q->>'version'='20261229032727' AND q->>'target'=(SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',current_setting('cluster_name'),current_database(),'admin_privado.signing_keys'::regclass::oid::text),'UTF8')),'hex'))
     AND jsonb_typeof(q->'args')='array' AND q->>'nonce' ~ '^[0-9a-f-]{36}$'
     AND q->>'iat' ~ '^[0-9]{10}$' AND to_timestamp((q->>'iat')::bigint)<=moment
     AND NOT (current_setting('request.headers')::jsonb ? 'prefer') AND
     q-ARRAY['scope','version','target','iat','nonce','args','op','session']='{}'::jsonb)
     IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
 IF NOT catalogo_privado.https_claims(who,claims,service,
     CASE WHEN service='enrol' AND q#>>'{args,0}'='complete' THEN (q#>>'{args,1}')::jsonb->>'verified' END)
 THEN RAISE insufficient_privilege; END IF;
 deadline:=least(deadline,expiry,to_timestamp((claims->>'exp')::bigint));
 IF deadline<=clock_timestamp() THEN RAISE insufficient_privilege; END IF;
 IF q->>'op'='ready' THEN
   IF who<>'anon' OR q->'args'<>'[]'::jsonb OR q?'session' THEN RAISE insufficient_privilege; END IF;
   RETURN q||jsonb_build_object('end',floor(extract(epoch FROM deadline))::bigint);
 END IF;
 IF service='enrol' AND coalesce(q#>>'{args,0}','') NOT IN ('claim','sent','complete') THEN RAISE insufficient_privilege; END IF;
 human:=service='panel' OR (service='enrol' AND q#>>'{args,0}'='complete');
 IF human THEN
   subject:=CASE WHEN service='panel' THEN (q#>>'{args,0}')::jsonb->>'actor'
                 ELSE (q#>>'{args,1}')::jsonb->>'subject' END;
   IF (who='authenticated' AND claims->>'sub'=subject
       AND claims->>'session_id'=((claims->>'session_id')::uuid)::text
       AND q->>'session'=encode(sha256(convert_to(claims->>'session_id','UTF8')),'hex')
       AND (service<>'panel' OR (q#>>'{args,0}')::jsonb->>'sessionProof'=q->>'session')) IS NOT TRUE
       THEN RAISE insufficient_privilege; END IF;
 ELSIF who<>'anon' OR q?'session' THEN RAISE insufficient_privilege;
 END IF;
 DELETE FROM admin_privado.https_used WHERE expires<=clock_timestamp();
 -- El JWT o la clave pueden vencer antes que el sobre. Retener el nonce todo su plazo.
 INSERT INTO admin_privado.https_used VALUES(service,(q->>'nonce')::uuid,to_timestamp((q->>'iat')::bigint+30));
 RETURN q||jsonb_build_object('end',floor(extract(epoch FROM deadline))::bigint);
END $g$;
REVOKE ALL ON FUNCTION catalogo_privado.https_authorize(text,text,text) FROM PUBLIC,anon,authenticated,service_role;
CREATE FUNCTION catalogo_privado.https_profile(expected text,allowed text[],target text) RETURNS boolean LANGUAGE sql SECURITY INVOKER
SET search_path=pg_catalog,pg_temp AS $p$
 SELECT session_user='authenticator' AND current_user=expected
 AND current_setting('server_version_num')::int/10000=17
 AND current_setting('transaction_isolation')='read committed'
 AND (SELECT trim(pg_get_viewdef(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relname='studiamatch_version_certificacion' AND c.relkind='v')
      ='SELECT ''20261229032727''::text AS version;'
 AND (SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',current_setting('cluster_name'),
    current_database(),c.oid::text),'UTF8')),'hex') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='admin_privado' AND c.relname='signing_keys' AND c.relkind='r')=target
 AND (SELECT count(*)=2 AND bool_and(rolcanlogin=(rolname='authenticator')
      AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)
      AND (rolvaliduntil IS NULL OR rolvaliduntil>clock_timestamp()))
      FROM pg_roles WHERE rolname IN (current_user,session_user))
 AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=current_user::regrole)
 AND (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole
   AND admin_option AND NOT inherit_option AND NOT set_option)
   FROM pg_auth_members WHERE roleid=current_user::regrole)
 AND NOT has_schema_privilege(current_user,'public','CREATE')
 AND NOT EXISTS(SELECT FROM pg_roles r WHERE r.rolname LIKE 'sm_cert_%' AND pg_has_role(session_user,r.oid,'MEMBER'))
 AND has_schema_privilege(current_user,'catalogo_privado','USAGE')
 AND NOT has_schema_privilege(current_user,'catalogo_privado','CREATE')
 AND NOT has_schema_privilege(current_user,'admin_privado','USAGE,CREATE')
 AND NOT EXISTS(SELECT FROM pg_namespace n WHERE n.nspname IN ('catalogo_privado','admin_privado')
      AND (has_schema_privilege(session_user,n.oid,'USAGE,CREATE') OR
           has_schema_privilege(current_setting('role'),n.oid,'USAGE,CREATE')))
 AND NOT EXISTS(SELECT FROM pg_class t JOIN pg_namespace n ON n.oid=t.relnamespace
      CROSS JOIN unnest(ARRAY[current_user::text,session_user::text,current_setting('role')]) AS u(who)
      WHERE n.nspname IN ('admin_privado','catalogo_privado') AND t.relkind IN ('r','p','v')
       AND (has_any_column_privilege(u.who,t.oid,'SELECT,INSERT,UPDATE,REFERENCES')
         OR has_table_privilege(u.who,t.oid,'DELETE,TRUNCATE,TRIGGER,MAINTAIN')))
 AND (SELECT count(*)=cardinality(allowed) AND bool_and(
      n.nspname='catalogo_privado' AND
      (p.proname||'('||replace(oidvectortypes(p.proargtypes),', ',',')||')')=ANY(allowed)
      AND NOT has_function_privilege(current_user,p.oid,'EXECUTE WITH GRANT OPTION'))
      FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE n.nspname IN ('catalogo_privado','admin_privado') AND p.oid NOT IN
       ('catalogo_privado.https_authorize(text,text,text)'::regprocedure,
        'catalogo_privado.https_profile(text,text[],text)'::regprocedure) AND has_function_privilege(current_user,p.oid,'EXECUTE'))
 AND NOT EXISTS(SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE n.nspname IN ('catalogo_privado','admin_privado') AND
       ((p.oid<>'catalogo_privado.https_channel()'::regprocedure AND has_function_privilege(session_user,p.oid,'EXECUTE'))
        OR has_function_privilege(current_setting('role'),p.oid,'EXECUTE')))
$p$;
REVOKE ALL ON FUNCTION catalogo_privado.https_profile(text,text[],text) FROM PUBLIC,anon,authenticated,service_role;

GRANT EXECUTE ON FUNCTION catalogo_privado.https_authorize(text,text,text),
  catalogo_privado.https_profile(text,text[],text) TO sm_cert_enrol,sm_cert_panel,sm_cert_site,sm_cert_flow,sm_cert_approve;
SET LOCAL ROLE sm_catalog_owner;
REVOKE CREATE ON SCHEMA catalogo_privado FROM sm_admin_reader;
SET LOCAL ROLE NONE;
GRANT CREATE ON SCHEMA public TO sm_cert_enrol,sm_cert_panel,sm_cert_site,sm_cert_flow,sm_cert_approve;

SET LOCAL ROLE sm_cert_enrol;
CREATE FUNCTION public.sm_enrol(body text,signature text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $entry$
DECLARE q jsonb; a jsonb; result jsonb;
BEGIN
 IF octet_length(body)>65536 OR catalogo_privado.https_profile('sm_cert_enrol',ARRAY['enrol(text,jsonb)'],body::jsonb->>'target') IS NOT TRUE
   THEN RAISE insufficient_privilege; END IF;
 q:=catalogo_privado.https_authorize('enrol',body,signature);
 a:=q->'args';
 CASE q->>'op'
   WHEN 'ready' THEN result:='true'::jsonb;
   WHEN 'enrol' THEN
     IF jsonb_array_length(a)<>2 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.enrol(a->>0,(a->>1)::jsonb)) INTO result;
   ELSE RAISE insufficient_privilege;
 END CASE;
 IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) OR octet_length(result::text)>1048576
   THEN RAISE insufficient_privilege; END IF;
 RETURN jsonb_build_object('value',result,'scope','enrol','nonce',q->>'nonce','version','20261229032727');
EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Operación sin confirmar';
END $entry$;
REVOKE ALL ON FUNCTION public.sm_enrol(text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.sm_enrol(text,text) TO anon,authenticated;

SET LOCAL ROLE sm_cert_panel;
CREATE FUNCTION public.sm_panel(body text,signature text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $entry$
DECLARE q jsonb; a jsonb; result jsonb;
BEGIN
 IF octet_length(body)>65536 OR catalogo_privado.https_profile('sm_cert_panel',ARRAY['panel_command(text,text)'],body::jsonb->>'target') IS NOT TRUE
   THEN RAISE insufficient_privilege; END IF;
 q:=catalogo_privado.https_authorize('panel',body,signature);
 a:=q->'args';
 CASE q->>'op'
   WHEN 'ready' THEN result:='true'::jsonb;
   WHEN 'panel_command' THEN
     IF jsonb_array_length(a)<>2 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.panel_command(a->>0,a->>1)) INTO result;
   ELSE RAISE insufficient_privilege;
 END CASE;
 IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) OR octet_length(result::text)>1048576
   THEN RAISE insufficient_privilege; END IF;
 RETURN jsonb_build_object('value',result,'scope','panel','nonce',q->>'nonce','version','20261229032727');
EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Operación sin confirmar';
END $entry$;
REVOKE ALL ON FUNCTION public.sm_panel(text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.sm_panel(text,text) TO anon,authenticated;

SET LOCAL ROLE sm_cert_site;
CREATE FUNCTION public.sm_site(body text,signature text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $entry$
DECLARE q jsonb; a jsonb; result jsonb;
BEGIN
 IF octet_length(body)>65536 OR catalogo_privado.https_profile('sm_cert_site',ARRAY['live_edition(uuid)','contact(text,jsonb)','edition_cut(uuid,bytea)'],body::jsonb->>'target') IS NOT TRUE
   THEN RAISE insufficient_privilege; END IF;
 q:=catalogo_privado.https_authorize('site',body,signature);
 a:=q->'args';
 CASE q->>'op'
   WHEN 'ready' THEN result:='true'::jsonb;
   WHEN 'live_edition' THEN
     IF jsonb_array_length(a)<>1 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.live_edition((a->>0)::uuid)) INTO result;
   WHEN 'contact' THEN
     IF jsonb_array_length(a)<>2 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.contact(a->>0,(a->>1)::jsonb)) INTO result;
   WHEN 'edition_cut' THEN
     IF jsonb_array_length(a)<>2 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.edition_cut((a->>0)::uuid,decode(a->>1,'hex'))) INTO result;
   ELSE RAISE insufficient_privilege;
 END CASE;
 IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) OR octet_length(result::text)>1048576
   THEN RAISE insufficient_privilege; END IF;
 RETURN jsonb_build_object('value',result,'scope','site','nonce',q->>'nonce','version','20261229032727');
EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Operación sin confirmar';
END $entry$;
REVOKE ALL ON FUNCTION public.sm_site(text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.sm_site(text,text) TO anon;

SET LOCAL ROLE sm_cert_flow;
CREATE FUNCTION public.sm_flow(body text,signature text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $entry$
DECLARE q jsonb; a jsonb; result jsonb;
BEGIN
 IF octet_length(body)>65536 OR catalogo_privado.https_profile('sm_cert_flow',ARRAY['pair_context(uuid)','authorized_job(jsonb)','engine_for(uuid)','run_station(jsonb)'],body::jsonb->>'target') IS NOT TRUE
   THEN RAISE insufficient_privilege; END IF;
 q:=catalogo_privado.https_authorize('flow',body,signature);
 a:=q->'args';
 CASE q->>'op'
   WHEN 'ready' THEN result:='true'::jsonb;
   WHEN 'pair_context' THEN
     IF jsonb_array_length(a)<>1 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.pair_context((a->>0)::uuid)) INTO result;
   WHEN 'authorized_job' THEN
     IF jsonb_array_length(a)<>1 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.authorized_job((a->>0)::jsonb)) INTO result;
   WHEN 'engine_for' THEN
     IF jsonb_array_length(a)<>1 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.engine_for((a->>0)::uuid)) INTO result;
   WHEN 'run_station' THEN
     IF jsonb_array_length(a)<>1 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.run_station((a->>0)::jsonb)) INTO result;
   ELSE RAISE insufficient_privilege;
 END CASE;
 IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) OR octet_length(result::text)>1048576
   THEN RAISE insufficient_privilege; END IF;
 RETURN jsonb_build_object('value',result,'scope','flow','nonce',q->>'nonce','version','20261229032727');
EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Operación sin confirmar';
END $entry$;
REVOKE ALL ON FUNCTION public.sm_flow(text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.sm_flow(text,text) TO anon;

SET LOCAL ROLE sm_cert_approve;
CREATE FUNCTION public.sm_approve(body text,signature text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $entry$
DECLARE q jsonb; a jsonb; result jsonb;
BEGIN
 IF octet_length(body)>65536 OR catalogo_privado.https_profile('sm_cert_approve',ARRAY['admit_station(jsonb)','approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamp with time zone)'],body::jsonb->>'target') IS NOT TRUE
   THEN RAISE insufficient_privilege; END IF;
 q:=catalogo_privado.https_authorize('approve',body,signature);
 a:=q->'args';
 CASE q->>'op'
   WHEN 'ready' THEN result:='true'::jsonb;
   WHEN 'admit_station' THEN
     IF jsonb_array_length(a)<>1 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.admit_station((a->>0)::jsonb)) INTO result;
   WHEN 'approve_origin' THEN
     IF jsonb_array_length(a)<>7 THEN RAISE insufficient_privilege; END IF;
     SELECT to_jsonb(catalogo_privado.approve_origin((a->>0)::uuid,(a->>1)::uuid,(a->>2)::uuid,decode(a->>3,'hex'),a->>4,decode(a->>5,'hex'),(a->>6)::timestamptz)) INTO result;
   ELSE RAISE insufficient_privilege;
 END CASE;
 IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) OR octet_length(result::text)>1048576
   THEN RAISE insufficient_privilege; END IF;
 RETURN jsonb_build_object('value',result,'scope','approve','nonce',q->>'nonce','version','20261229032727');
EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Operación sin confirmar';
END $entry$;
REVOKE ALL ON FUNCTION public.sm_approve(text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.sm_approve(text,text) TO anon;

SET LOCAL ROLE NONE;
REVOKE CREATE ON SCHEMA public FROM sm_cert_enrol,sm_cert_panel,sm_cert_site,sm_cert_flow,sm_cert_approve;
REVOKE sm_catalog_owner,sm_admin_reader,sm_cert_enrol,sm_cert_panel,sm_cert_site,sm_cert_flow,sm_cert_approve FROM postgres GRANTED BY postgres;
IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
 OR has_schema_privilege('authenticator','catalogo_privado','USAGE,CREATE')
 OR EXISTS(SELECT FROM pg_roles WHERE rolname IN ('sm_cert_panel','sm_cert_enrol','sm_cert_flow','sm_cert_site','sm_cert_approve')
   AND has_schema_privilege(oid,'public','CREATE'))
 OR EXISTS(SELECT FROM admin_privado.https_keys) OR EXISTS(SELECT FROM admin_privado.https_used)
THEN RAISE EXCEPTION 'Cierre de facultades incompatible'; END IF;
  CREATE OR REPLACE VIEW public.studiamatch_version_certificacion
    WITH (security_invoker=true,security_barrier=true) AS SELECT '20261229032727'::text AS version;
  IF NOT EXISTS(SELECT FROM pg_class WHERE oid=marker AND relacl IS NOT DISTINCT FROM original_acl)
  THEN RAISE EXCEPTION 'Recibo discordante'; END IF;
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
  IF actual IS DISTINCT FROM '1196d69664d19d57eeb371156aa19eb2e38ca76b575615a4d3d53670a7ac3402' THEN RAISE EXCEPTION 'Inventario 008 incompatible'; END IF;
END
$certificacion$;
