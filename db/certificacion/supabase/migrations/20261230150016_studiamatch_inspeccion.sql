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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='da2295551d3b61ba9df121d36922bc64e31352c72b8f09b3d3a8e4d84deef205' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941','20261230033611','20261230053014','20261230093015')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07', '20261230033611:studiamatch_ordenes:1:52b77ba5ee77a58502ab78694f44ffe86201b52f6a737fcb57dd51183b304855', '20261230053014:studiamatch_piloto_nocturno:1:fa4df6dfe58105d785572136b1242639ef83c9d0fa39541eaedc15c1d84e3e69', '20261230093015:studiamatch_visibilidad:1:a22d96e9915654e7f065e687f083e42fca4f1b5d835ee0bf8feffac38abb9b51']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 015 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  -- El custodio de instalación no concede login ni acceso de aplicación.
  IF EXISTS(SELECT FROM catalogo_privado.pair_event) OR EXISTS(SELECT FROM catalogo_privado.flow_batch)
    OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
         ON i.id=p.institution_id WHERE NOT i.is_active AND NOT p.is_active)<>28
  THEN RAISE EXCEPTION 'Se requiere el piloto sin iniciar'; END IF;
  IF EXISTS(SELECT FROM catalogo_privado.pilot_order) THEN RAISE EXCEPTION 'Órdenes existentes'; END IF;
  IF EXISTS(SELECT FROM catalogo_privado.pilot_night) THEN RAISE EXCEPTION 'Plan ya preparado'; END IF;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  SET LOCAL ROLE NONE;
  GRANT CREATE ON SCHEMA public TO sm_admin_reader;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  GRANT CREATE ON SCHEMA catalogo_privado TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  ALTER TABLE admin_privado.https_keys DROP CONSTRAINT https_keys_scope_check,
    ADD CHECK(scope IN ('enrol','panel','flow','site','approve','night','observe_operator','observe_verifier','routine','release'));
  -- Solo metadatos. El modo ready de 008 no escribe nonces ni admite un usuario.
  CREATE FUNCTION public.sm_release(body text,signature text) RETURNS jsonb
    LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $release$
  DECLARE q jsonb; layout text;
  BEGIN
    q:=catalogo_privado.https_authorize('release',body,signature);
    IF q->>'op' IS DISTINCT FROM 'ready' OR current_setting('role')<>'anon'
       OR (SELECT trim(pg_get_viewdef(oid)) FROM pg_class WHERE relnamespace='public'::regnamespace AND relname='studiamatch_esquema_certificacion') IS DISTINCT FROM 'SELECT ''20261230150016''::text AS version;'
      THEN RAISE insufficient_privilege; END IF;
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
    has_function_privilege(oid,(SELECT p.oid FROM pg_proc p JOIN pg_namespace n ON p.pronamespace=n.oid WHERE n.nspname='extensions' AND p.proname='hmac' AND p.proargtypes='17 17 25'::oidvector),'EXECUTE'),
    has_function_privilege(oid,(SELECT p.oid FROM pg_proc p JOIN pg_namespace n ON p.pronamespace=n.oid WHERE n.nspname='extensions' AND p.proname='hmac' AND p.proargtypes='17 17 25'::oidvector),'EXECUTE WITH GRANT OPTION')) FROM roles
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items) INTO layout;
    IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) THEN RAISE insufficient_privilege; END IF;
    RETURN jsonb_build_object('nonce',q->>'nonce','inventory',layout,'version','20261230150016');
  EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Metadatos sin confirmar';
  END $release$;
  REVOKE ALL ON FUNCTION public.sm_release(text,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION public.sm_release(text,text) TO anon;
  CREATE FUNCTION catalogo_privado.routine_auth(body text,signature text) RETURNS jsonb
    LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $auth$
    SELECT catalogo_privado.https_authorize('routine',body,signature)
  $auth$;
  REVOKE ALL ON FUNCTION catalogo_privado.routine_auth(text,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.routine_auth(text,text) TO sm_catalog_owner;
  CREATE FUNCTION catalogo_privado.observer_coverage(needed timestamptz) RETURNS boolean
    LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $check$
    SELECT count(*)=2 AND bool_and(starts<=clock_timestamp() AND expires>needed)
      FROM https_keys WHERE scope IN ('observe_operator','observe_verifier')
  $check$;
  REVOKE ALL ON FUNCTION catalogo_privado.observer_coverage(timestamptz) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.observer_coverage(timestamptz) TO sm_catalog_owner;
  CREATE FUNCTION catalogo_privado.inspect_auth(service text,body text,signature text) RETURNS jsonb
  LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $auth$
  BEGIN
    IF service NOT IN ('observe_operator','observe_verifier') OR
       (SELECT count(*) FROM admin_privado.https_keys WHERE scope LIKE 'observe!_%' ESCAPE '!' AND starts<=clock_timestamp() AND expires>clock_timestamp())<>2 OR
       EXISTS(SELECT FROM admin_privado.https_keys h JOIN admin_privado.order_keys o USING(k))
    THEN RAISE insufficient_privilege; END IF;
    RETURN catalogo_privado.https_authorize(service,body,signature);
  END $auth$;
  REVOKE ALL ON FUNCTION catalogo_privado.inspect_auth(text,text,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.inspect_auth(text,text,text) TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  REVOKE CREATE ON SCHEMA catalogo_privado FROM sm_admin_reader;
  SET LOCAL ROLE NONE;
  REVOKE CREATE ON SCHEMA public FROM sm_admin_reader;
  REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
  GRANT CREATE ON SCHEMA public TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  -- Solo al autorizar now. Revocar no depende de la vigencia de los observadores.
  definition:=pg_get_functiondef('catalogo_privado.night_control(bytea,jsonb,uuid,text)'::regprocedure);
  original:='IF n.principals IS DISTINCT FROM night_principals';
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Control incompatible'; END IF;
  EXECUTE replace(definition,original,$new$IF op='now' AND observer_coverage(start_at+interval '4 hours 10 minutes') IS NOT TRUE
          THEN RAISE insufficient_privilege; END IF;
      IF n.principals IS DISTINCT FROM night_principals$new$);
  -- Misma reconciliación que el lector de 014, sin ampliar night_channel.
  definition:=pg_get_functiondef('catalogo_privado.night_read(text)'::regprocedure);
  EXECUTE replace(replace(definition,'catalogo_privado.night_read(','catalogo_privado.inspect_history('),
    'OR night_channel()', 'OR session_user=''authenticator''');
  REVOKE ALL ON FUNCTION inspect_history(text) FROM PUBLIC,anon,authenticated,service_role;
  CREATE FUNCTION catalogo_privado.inspect_cut(service text,body text,signature text) RETURNS jsonb LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE pending pilot_order; exception_ref uuid; n pilot_night; q jsonb; a jsonb; h jsonb; pair_digest text; moment timestamptz:=clock_timestamp();
  BEGIN
    IF session_user<>'authenticator' OR current_setting('role')<>'anon'
      OR current_setting('transaction_isolation')<>'read committed' OR octet_length(body)>4096
      OR EXISTS(SELECT FROM pg_roles WHERE rolname IN (session_user,current_user,'anon')
        AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication))
      OR EXISTS(SELECT FROM pg_auth_members WHERE member=current_user::regrole)
      OR EXISTS(SELECT FROM pg_roles r WHERE r.rolname LIKE 'sm_cert_%' AND pg_has_role(session_user,r.oid,'MEMBER'))
      OR (SELECT trim(pg_get_viewdef(oid)) FROM pg_class WHERE relnamespace='public'::regnamespace
        AND relname='studiamatch_esquema_certificacion') IS DISTINCT FROM 'SELECT ''20261230150016''::text AS version;'
    THEN RAISE insufficient_privilege; END IF;
    q:=inspect_auth(service,body,signature); a:=q->'args';
    SELECT * INTO STRICT n FROM pilot_night WHERE digest=a->>0 AND target=order_target() AND mode='now'
      AND request IS NOT NULL AND starts<=moment;
    IF (q->>'op'='observe' AND jsonb_array_length(a) IN (4,5) AND a->>2 ~ '^[a-f0-9]{64}$'
      AND (a->>3)::uuid::text=a->>3 AND n.principals=night_principals(n.human,moment)
      AND NOT EXISTS(SELECT FROM pilot_release)
      AND NOT EXISTS(SELECT FROM flow_control WHERE maintenance OR local_minute IS NOT NULL OR last_slot IS NOT NULL)
      AND NOT EXISTS(SELECT FROM flow_batch WHERE phase<>'done')
      AND NOT EXISTS(SELECT FROM pilot_order WHERE night IS DISTINCT FROM n.digest OR principals<>n.principals OR human<>n.human)
      AND (SELECT count(*)=28 AND bool_and(i.is_active=p.is_active AND
        (NOT i.is_active OR i.id::text=a->>1)) FROM institutions i JOIN institution_profiles p ON i.id=p.institution_id)
      ) IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
    SELECT encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex')
      INTO STRICT pair_digest FROM institutions i JOIN institution_profiles p ON i.id=p.institution_id WHERE i.id::text=a->>1;
    h:=inspect_history(n.digest);
    -- La propuesta permanece pendiente. Solo se acredita ausencia de efecto
    -- para cerrar el alta exacta con dos comprobantes nuevos.
    IF EXISTS(SELECT FROM jsonb_array_elements(h->'history') v WHERE v->'recorded' IS DISTINCT FROM 'true'::jsonb) THEN
      IF (jsonb_array_length(a)=5 AND h->>'state' IN ('revoked','expired')
        AND (n.revoked IS NOT NULL OR moment>=n.ends)
        AND (SELECT count(*)=1 FROM jsonb_array_elements(h->'history') v WHERE v->'recorded' IS DISTINCT FROM 'true'::jsonb))
        IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
      SELECT * INTO STRICT pending FROM pilot_order WHERE night=n.digest AND consumed IS NULL;
      IF (pending.transaction_id IS NULL AND pending.institution::text=a->>1 AND pending.pair_hash=pair_digest
        AND pending.target=n.target AND EXISTS(
          SELECT FROM pilot_order z JOIN pair_event e ON e.order_id=z.ref AND e.approval_hash=z.fingerprint
          JOIN institutions i ON i.id=z.institution
          WHERE z.night=n.digest AND z.institution=pending.institution AND z.pair_hash=pair_digest AND z.ref::text=a->>4
            AND z.operation='enable' AND z.consumed IS NOT NULL AND e.active AND i.is_active)
        AND NOT EXISTS(SELECT FROM pilot_order WHERE night=n.digest AND institution=pending.institution AND operation='disable')
        AND CASE WHEN pending.operation IN ('FG1','FG2','FG3') THEN
          NOT EXISTS(SELECT FROM flow_batch WHERE batch=pending.ref OR (institution_id=pending.institution AND station=pending.operation))
          AND NOT EXISTS(SELECT FROM flow_receipt WHERE batch=pending.ref)
          AND NOT EXISTS(SELECT FROM source_proposal WHERE batch=pending.ref)
          AND NOT EXISTS(SELECT FROM intake WHERE batch=pending.ref)
          AND NOT EXISTS(SELECT FROM observation WHERE batch=pending.ref)
        WHEN pending.operation='origin' THEN
          EXISTS(SELECT FROM source_proposal s JOIN pilot_order z ON z.ref=s.batch
            WHERE z.night=n.digest AND z.operation='FG1' AND z.consumed IS NOT NULL
              AND s.institution_id=pending.institution AND s.detail_url=pending.address AND s.approval_id IS NULL)
          AND NOT EXISTS(SELECT FROM source_proposal WHERE approval_id=pending.ref OR
            (institution_id=pending.institution AND approval_id IS NOT NULL))
        ELSE false END) IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
      exception_ref:=pending.ref;
    END IF;
    IF h IS NULL OR NOT EXISTS(SELECT FROM jsonb_array_elements(n.cases) v WHERE v->>'institution'=a->>1 AND v->>'pair'=pair_digest)
      OR clock_timestamp()>=to_timestamp((q->>'end')::bigint) THEN RAISE insufficient_privilege; END IF;
    RETURN jsonb_build_object('version',q->>'version','scope',service,'nonce',q->>'nonce','value',
      jsonb_build_object('pendingWithoutEffect',exception_ref,'challenge',a,'pair',pair_digest,'plan',h,'schema','20261230150016'));
  END $fn$;
  REVOKE ALL ON FUNCTION inspect_cut(text,text,text) FROM PUBLIC,anon,authenticated,service_role;
  FOREACH original IN ARRAY ARRAY['observe_operator','observe_verifier'] LOOP
    EXECUTE format('CREATE FUNCTION public.sm_%s(body text,signature text) RETURNS jsonb LANGUAGE sql SECURITY DEFINER
      SET search_path=pg_catalog,pg_temp AS %L',original,format('SELECT catalogo_privado.inspect_cut(%L,body,signature)',original));
    EXECUTE format('REVOKE ALL ON FUNCTION public.sm_%s(text,text) FROM PUBLIC,anon,authenticated,service_role',original);
    EXECUTE format('GRANT EXECUTE ON FUNCTION public.sm_%s(text,text) TO anon',original);
  END LOOP;
  -- Servicio independiente del piloto. El custodio fija cada URL y su permiso.
  ALTER TABLE flow_control ADD COLUMN requested_at timestamptz, ADD COLUMN claimed_at timestamptz,
    ADD COLUMN ticket text, ADD COLUMN trigger_kind text CHECK(trigger_kind IN ('admin','calendar','actions')),
    ADD COLUMN completed_at timestamptz;
  CREATE TABLE catalogo_privado.routine_source (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), origin text NOT NULL UNIQUE
      CHECK(origin ~ '^https://[a-z0-9-]+([.][a-z0-9-]+)*[.][a-z]{2,}$'),
    revision bigint NOT NULL DEFAULT 1 CHECK(revision>0), seed text NOT NULL UNIQUE CHECK(starts_with(seed,origin||'/')),
    pair_hash bytea CHECK(octet_length(pair_hash)=32), directory boolean NOT NULL, institution uuid REFERENCES institution_profiles(institution_id),
    rules jsonb NOT NULL CHECK(jsonb_typeof(rules)='array' AND jsonb_array_length(rules)<=100),
    enabled boolean NOT NULL DEFAULT false, until_at timestamptz NOT NULL CHECK(isfinite(until_at)),
    publish_until timestamptz CHECK(NOT directory AND publish_until<=until_at OR publish_until IS NULL),
    daily integer NOT NULL CHECK(daily BETWEEN 1 AND 100), spacing int NOT NULL CHECK(spacing BETWEEN 2 AND 86400),
    CHECK(directory=(institution IS NULL) AND directory=(pair_hash IS NULL))
  );
  CREATE TABLE catalogo_privado.routine_execution (
    station text NOT NULL REFERENCES flow_control, execution text NOT NULL, started timestamptz NOT NULL,
    ended timestamptz, reconciliation bytea UNIQUE, action_id text, manual boolean NOT NULL, window_day date,
    handoff_at timestamptz, segment integer NOT NULL DEFAULT 0 CHECK(segment>=0),
    waits_for_fg1 text CHECK(waits_for_fg1 IS NULL OR station='FG2'),
    PRIMARY KEY(station,execution), UNIQUE(station,action_id), UNIQUE(station,window_day),
    CHECK(action_id IS NOT NULL OR manual OR window_day IS NOT NULL)
  );
  CREATE UNIQUE INDEX one_station ON routine_execution(station) WHERE ended IS NULL;
  CREATE TABLE catalogo_privado.routine_run (
    FOREIGN KEY(station,execution) REFERENCES routine_execution(station,execution),
    job uuid PRIMARY KEY DEFAULT gen_random_uuid(), execution text NOT NULL, step_no int NOT NULL CHECK(step_no BETWEEN 1 AND 100), station text NOT NULL,
    source uuid NOT NULL REFERENCES routine_source, address text NOT NULL, policy bytea NOT NULL,
    began timestamptz NOT NULL DEFAULT clock_timestamp(), finished timestamptz, result jsonb,
    UNIQUE(execution,station,address), UNIQUE(execution,station,step_no), CHECK((finished IS NULL)=(result IS NULL))
  );
  CREATE UNIQUE INDEX routine_flight ON routine_run(source) WHERE finished IS NULL;
  FOREACH original IN ARRAY ARRAY['routine_source','routine_run','routine_execution'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',original);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',original);
    EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,anon,authenticated,service_role',original);
    EXECUTE format('CREATE POLICY routine_read ON %I FOR SELECT TO sm_catalog_owner USING(true)',original);
  END LOOP;
  -- Mantenimiento del registro por el custodio local. No lo edita el emisor.
  CREATE POLICY routine_install ON routine_source FOR INSERT TO sm_catalog_owner WITH CHECK(session_user='postgres');
  CREATE POLICY routine_edit ON routine_source FOR UPDATE TO sm_catalog_owner
    USING(session_user='postgres') WITH CHECK(session_user='postgres');
  CREATE FUNCTION catalogo_privado.routine_changed() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,pg_temp AS $changed$
  BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id OR NEW.origin IS DISTINCT FROM OLD.origin OR
        NEW.institution IS DISTINCT FROM OLD.institution THEN RAISE insufficient_privilege; END IF;
    NEW.revision:=OLD.revision+1;
    RETURN NEW;
  END $changed$;
  REVOKE ALL ON FUNCTION catalogo_privado.routine_changed() FROM PUBLIC,anon,authenticated,service_role;
  CREATE TRIGGER rotate BEFORE UPDATE ON routine_source FOR EACH ROW EXECUTE FUNCTION routine_changed();
  CREATE POLICY execution_add ON routine_execution FOR INSERT TO sm_catalog_owner WITH CHECK(true);
  CREATE POLICY execution_finish ON routine_execution FOR UPDATE TO sm_catalog_owner USING(true) WITH CHECK(true);
  CREATE POLICY routine_add ON routine_run FOR INSERT TO sm_catalog_owner WITH CHECK(true);
  CREATE POLICY routine_finish ON routine_run FOR UPDATE TO sm_catalog_owner USING(finished IS NULL) WITH CHECK(finished IS NOT NULL);
  CREATE POLICY routine_discover ON fg1_institution_candidate FOR INSERT TO sm_catalog_owner
    WITH CHECK(action='propose' AND version=1 AND session_user='authenticator' AND current_setting('request.path',true)='/rpc/sm_routine');
  CREATE FUNCTION catalogo_privado.routine_step(op text,a jsonb) RETURNS jsonb
    LANGUAGE plpgsql SET search_path=pg_catalog,catalogo_privado,pg_temp AS $step$
  DECLARE seq int:=(a->>'seq')::int; st text:=a->>'station'; run_id text:=a->>'run'; s routine_source; b routine_run;
    r jsonb; addr text; output jsonb; gaps text[]; t timestamptz; previous jsonb; code int; gone timestamptz;
  BEGIN
    PERFORM pg_advisory_xact_lock(28031407);
    t:=clock_timestamp();
    IF st IS NULL OR st NOT IN ('FG1','FG2','FG3') OR EXISTS(SELECT FROM pilot_night)
      OR EXISTS(SELECT FROM pilot_order) THEN RAISE insufficient_privilege; END IF;
    -- Solo un traspaso expreso y sin tomas abiertas habilita otro segmento.
    -- El siguiente paso se deriva del registro, nunca del cliente que sondea.
    IF op='poll' THEN
      UPDATE routine_execution e SET handoff_at=NULL,segment=e.segment+1
        FROM flow_control f WHERE f.station=st AND e.station=st AND f.ticket=e.execution
        AND e.handoff_at<=t AND e.ended IS NULL AND f.completed_at IS NULL
        AND f.trigger_kind IN ('calendar','admin') AND (f.trigger_kind='admin' OR NOT f.maintenance)
        AND e.started>t-interval '45 minutes'
        AND NOT EXISTS(SELECT FROM routine_run w WHERE w.station=st AND w.execution=e.execution AND w.finished IS NULL)
        RETURNING jsonb_build_object('run',e.execution,'slot',f.trigger_kind,'segment',e.segment,
          'seq',(SELECT count(*)+1 FROM routine_run w WHERE w.station=st AND w.execution=e.execution)) INTO output;
      IF FOUND THEN RETURN output; END IF;
    END IF;
    IF op IN ('take','finish','park') AND a->>'slot' IS NOT NULL AND NOT EXISTS(
        SELECT FROM routine_execution e WHERE e.station=st AND e.execution=run_id AND e.ended IS NULL
          AND e.handoff_at IS NULL AND e.segment=coalesce((a->>'segment')::integer,0))
      THEN RAISE insufficient_privilege; END IF;
    IF op='park' THEN
      IF (a->>'slot' IN ('calendar','admin') AND seq BETWEEN 1 AND 100
          AND seq=(SELECT count(*)+1 FROM routine_run WHERE station=st AND execution=run_id)
          AND NOT EXISTS(SELECT FROM routine_run WHERE station=st AND execution=run_id AND finished IS NULL)
          AND EXISTS(SELECT FROM flow_control WHERE station=st AND ticket=run_id AND trigger_kind=a->>'slot'
            AND completed_at IS NULL AND claimed_at>t-interval '45 minutes')) IS NOT TRUE
        THEN RAISE insufficient_privilege; END IF;
      UPDATE routine_execution SET handoff_at=greatest(date_trunc('minute',t)+interval '1 minute',
          (SELECT w.began+make_interval(secs=>x.spacing) FROM routine_run w JOIN routine_source x ON x.id=w.source
           WHERE w.station=st AND w.execution=run_id AND w.step_no=seq-1))
        WHERE station=st AND execution=run_id AND ended IS NULL;
      RETURN jsonb_build_object('run',run_id,'seq',seq,'parked',true);
    END IF;
    -- Un ticket del reloj no es un identificador de Actions. Comprobar la
    -- dependencia exacta incluso si la conciliación ya escribió ended.
    IF st='FG2' AND op IN ('watch','take') AND EXISTS(
      SELECT FROM routine_execution e WHERE e.station=st AND e.execution=run_id
        AND e.waits_for_fg1 IS NOT NULL AND NOT EXISTS(
          SELECT FROM routine_execution f WHERE f.station='FG1' AND f.execution=e.waits_for_fg1
            AND f.reconciliation IS NULL)) THEN
      IF op='watch' AND EXISTS(SELECT FROM flow_control WHERE station=st AND ticket=run_id
        AND trigger_kind=a->>'slot' AND completed_at IS NULL) THEN RETURN '"blocked"'::jsonb; END IF;
      RAISE insufficient_privilege;
    END IF;
    -- Consulta sin reservar ni volver a ejecutar el paso. Solo la ejecución
    -- vinculada al run de Actions o la ventana ya reservada por el reloj.
    IF op='watch' THEN
      IF a->'slot'='null'::jsonb THEN
        SELECT CASE WHEN reconciliation IS NOT NULL THEN 'blocked'
          WHEN ended IS NULL THEN 'joined' ELSE 'closed' END INTO STRICT addr
          FROM routine_execution WHERE station=st AND action_id=run_id;
        RETURN to_jsonb(addr);
      END IF;
      IF st='FG2' AND EXISTS(SELECT FROM flow_control WHERE station=st AND ticket=run_id
          AND trigger_kind=a->>'slot' AND completed_at IS NULL) THEN
        RETURN to_jsonb(CASE WHEN EXISTS(SELECT FROM routine_execution WHERE station='FG1'
          AND ended IS NULL) THEN 'joined' ELSE 'closed' END::text);
      END IF;
      RAISE insufficient_privilege;
    END IF;
    -- Misma exclusión que take/finish bajo el bloqueo 28031407. Las reservas
    -- de calendario se conservan, sin admitir capturas de FG2 por adelantado.
    IF st='FG2' AND op='take' AND EXISTS(SELECT FROM routine_execution
      WHERE station='FG1' AND (ended IS NULL OR (a->'slot'='null'::jsonb AND action_id=run_id AND reconciliation IS NOT NULL)))
      THEN RAISE insufficient_privilege; END IF;
    IF op<>'poll' AND (a?'slot' AND seq BETWEEN 1 AND 100 AND run_id ~ '^[1-9][0-9]{0,18}$'
      AND op IN ('take','finish')) IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
    IF op='poll' OR (op='take' AND seq=1 AND a->'slot'='null'::jsonb) THEN
      DECLARE k flow_control; local_t timestamp:=t AT TIME ZONE 'America/Lima';
        manual boolean; scheduled boolean; active routine_execution;
        action_ref text:=CASE WHEN op='take' THEN run_id END;
      BEGIN
        IF op='take' THEN
          IF EXISTS(SELECT FROM routine_execution WHERE station=st AND (action_id=run_id OR execution=run_id))
            THEN RAISE insufficient_privilege; END IF;
          INSERT INTO flow_control(station,max_attempts,budget) VALUES(st,1,1) ON CONFLICT DO NOTHING;
        END IF;
        SELECT * INTO k FROM flow_control WHERE station=st FOR UPDATE;
        IF NOT FOUND THEN RETURN 'null'; END IF;
        manual:=coalesce(k.requested_at>t-interval '5 minutes' AND
          (k.claimed_at IS NULL OR k.requested_at>k.claimed_at),false);
        scheduled:=coalesce(NOT k.maintenance AND k.configured_at IS NOT NULL AND
          k.local_minute=extract(hour FROM local_t)*60+extract(minute FROM local_t)
          AND (k.week_mask & (1 << (extract(isodow FROM local_t)::int-1)))<>0
          AND (NOT k.last_sunday OR extract(month FROM local_t+interval '7 days')<>extract(month FROM local_t))
          AND k.last_slot IS DISTINCT FROM local_t::date,false);
        IF op='poll' AND NOT manual AND NOT scheduled THEN RETURN 'null'; END IF;
        -- Una coincidencia retiene todas las causas incluso si el primer disparo ya terminó.
        SELECT * INTO active FROM routine_execution e WHERE e.station=st AND
          (ended IS NULL OR (started>=date_trunc('minute',t) AND action_ref IS NOT NULL AND action_id IS NULL))
          ORDER BY started DESC LIMIT 1;
        IF FOUND THEN
          IF active.action_id IS NOT NULL AND action_ref IS NOT NULL THEN RAISE insufficient_privilege; END IF;
          IF active.started<date_trunc('minute',t) OR EXISTS(SELECT FROM routine_run w WHERE w.station=st
              AND w.finished IS NULL AND w.began<=t-interval '30 seconds') THEN
            IF op='poll' THEN RETURN 'null'; END IF;
            RAISE insufficient_privilege;
          END IF;
          UPDATE routine_execution SET action_id=coalesce(action_id,action_ref),
            window_day=CASE WHEN scheduled THEN local_t::date ELSE window_day END,
            manual=routine_execution.manual OR coalesce(k.requested_at>k.claimed_at,false)
            WHERE station=st AND execution=active.execution;
          UPDATE flow_control SET last_slot=CASE WHEN scheduled THEN local_t::date ELSE last_slot END,
            claimed_at=CASE WHEN manual THEN t ELSE claimed_at END WHERE station=st;
          IF op='take' AND active.reconciliation IS NOT NULL THEN RAISE insufficient_privilege; END IF;
          IF op='take' AND active.ended IS NULL THEN RETURN jsonb_build_object('joined',true); END IF;
          RETURN 'null';
        END IF;
        UPDATE flow_control SET ticket=coalesce(action_ref,(extract(epoch FROM t)*1000000)::bigint::text),
          trigger_kind=CASE WHEN action_ref IS NOT NULL THEN 'actions' WHEN manual THEN 'admin' ELSE 'calendar' END,
          claimed_at=t,completed_at=NULL,last_slot=CASE WHEN scheduled THEN local_t::date ELSE last_slot END
          WHERE station=st RETURNING * INTO k;
        INSERT INTO routine_execution(station,execution,started,manual,window_day,action_id,waits_for_fg1)
          VALUES(st,k.ticket,t,manual,CASE WHEN scheduled THEN local_t::date END,action_ref,
            (SELECT execution FROM routine_execution WHERE st='FG2' AND station='FG1' AND ended IS NULL));
        -- Si el reloj ya reservó FG2, enlazar también el orden inverso.
        -- Una dependencia conciliada nunca se sustituye por un éxito nuevo.
        IF st='FG1' THEN
          UPDATE routine_execution e SET waits_for_fg1=k.ticket
            WHERE e.station='FG2' AND e.ended IS NULL AND (e.waits_for_fg1 IS NULL OR EXISTS(
              SELECT FROM routine_execution f WHERE f.station='FG1' AND f.execution=e.waits_for_fg1
                AND f.ended IS NOT NULL AND f.reconciliation IS NULL));
        END IF;
        IF op='poll' THEN RETURN jsonb_build_object('run',k.ticket,'slot',k.trigger_kind); END IF;
      END;
    END IF;
    IF NOT EXISTS(SELECT FROM flow_control WHERE station=st AND ticket=run_id
        AND trigger_kind=coalesce(a->>'slot','actions') AND completed_at IS NULL AND claimed_at>t-interval '45 minutes'
        AND (op='finish' OR trigger_kind<>'calendar' OR NOT maintenance)) THEN RAISE insufficient_privilege; END IF;
    IF op='take' THEN
      -- FG2 reparte los orígenes en seis turnos diarios. El séptimo día es margen.
      IF seq<>(SELECT count(*)+1 FROM routine_run WHERE execution=run_id AND station=st)
        OR EXISTS(SELECT FROM routine_run WHERE execution=run_id AND finished IS NULL)
        THEN RAISE EXCEPTION 'Conciliación pendiente'; END IF;
      SELECT x.id, i.url,i.rule INTO b.source,addr,r FROM routine_source x
        LEFT JOIN institution_profiles p ON p.institution_id=x.institution
        LEFT JOIN institutions ins ON ins.id=x.institution
        CROSS JOIN LATERAL (
          SELECT x.seed url,(SELECT value FROM jsonb_array_elements(x.rules)
            WHERE value->>'url'=x.seed AND value->>'institution'=x.institution::text) AS rule WHERE st='FG1' OR (st='FG2' AND NOT EXISTS(
            SELECT FROM routine_run w WHERE w.execution=run_id AND w.station=st AND w.source=x.id))
          UNION ALL
          SELECT v->>'url',v FROM jsonb_array_elements(x.rules) v
            WHERE st IN ('FG2','FG3') AND starts_with(v->>'url',x.origin||'/')
              AND v->>'institution'=x.institution::text AND
              (st='FG2' AND EXISTS(SELECT FROM routine_run w WHERE w.source=x.id AND w.station=st
                AND w.execution=run_id AND w.result->'links' ? (v->>'url'))
               OR st='FG3' AND EXISTS(SELECT FROM routine_run w WHERE w.source=x.id AND w.station='FG2'
                AND w.address=v->>'url' AND w.result->>'state'='qualified' AND w.policy=sha256(convert_to(to_jsonb(x)::text,'UTF8')))
                AND NOT EXISTS(SELECT FROM routine_run w WHERE w.source=x.id AND w.address=v->>'url' AND w.result->>'state'='retired'))
        ) i
        WHERE x.enabled AND x.until_at>t+interval '30 seconds' AND x.directory=(st='FG1')
          AND (x.directory OR (x.pair_hash=sha256(convert_to(jsonb_build_array(to_jsonb(ins)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
            AND NOT EXISTS(SELECT FROM pair_event WHERE institution_id=x.institution)
            AND starts_with(ins.website_url||'/',x.origin||'/') AND p.seed_urls ? x.seed
            AND jsonb_array_length(x.rules)<=p.max_courses_per_run))
          AND NOT EXISTS(SELECT FROM routine_run w WHERE w.source=x.id AND (w.finished IS NULL OR
            (w.result->>'status' IN ('429','403') AND w.began>t-interval '24 hours') OR
            w.began>t-make_interval(secs=>x.spacing) OR w.execution=run_id AND w.station=st AND w.address=i.url))
          AND (SELECT count(*) FROM routine_run w WHERE w.source=x.id AND
            w.began>=date_trunc('day',t,'America/Lima'))<x.daily
          AND (st<>'FG2' OR (
            (EXISTS(SELECT FROM routine_run w WHERE w.execution=run_id AND w.station=st AND w.source=x.id)
              OR (SELECT count(DISTINCT source) FROM routine_run WHERE execution=run_id AND station=st)
                < (SELECT (count(*)+5)/6 FROM routine_source WHERE enabled AND NOT directory AND until_at>t))
            -- Si se permite publicar, apartar antes de capturar una lectura por
            -- ficha del perfil que aún no haya usado su turno de vigilancia hoy.
            AND (x.publish_until IS NULL OR x.publish_until<=t OR
              (SELECT count(*) FROM routine_run w WHERE w.source=x.id AND w.began>=date_trunc('day',t,'America/Lima'))
              + (SELECT count(DISTINCT q.entry->>'url') FROM jsonb_array_elements(x.rules) q(entry)
                WHERE NOT EXISTS(SELECT FROM routine_run m WHERE m.station='FG3' AND m.source=x.id
                  AND m.address=q.entry->>'url' AND m.began>=date_trunc('day',t,'America/Lima')))
              + CASE WHEN i.rule IS NULL AND jsonb_array_length(x.rules)>0 THEN 2 ELSE 1 END <=x.daily)))
        ORDER BY (SELECT max(w.began) FROM routine_run w WHERE w.source=x.id AND w.station=st
          AND (st<>'FG3' OR w.address=i.url)) NULLS FIRST,x.id,i.url LIMIT 1;
      IF NOT FOUND THEN
        UPDATE routine_execution SET ended=t WHERE execution=run_id AND station=st AND ended IS NULL;
        UPDATE flow_control SET completed_at=t WHERE station=st AND ticket=run_id;
        RETURN 'null';
      END IF;
      SELECT * INTO STRICT s FROM routine_source WHERE id=b.source AND enabled;
      INSERT INTO routine_run(execution,step_no,station,source,address,policy)
        VALUES(run_id,seq,st,s.id,addr,sha256(convert_to(to_jsonb(s)::text,'UTF8'))) RETURNING * INTO b;
      RETURN jsonb_build_object('job',b.job,'url',addr,'origin',s.origin,'rule',r,'spacing',s.spacing,
        'profile',(SELECT jsonb_build_object('institution_id',institution_id,'seed_urls',seed_urls,
          'site_type',site_type,'max_courses_per_run',max_courses_per_run) FROM institution_profiles WHERE institution_id=s.institution));
    END IF;
    SELECT * INTO STRICT b FROM routine_run WHERE job=(a->>'job')::uuid AND station=st AND execution=run_id AND step_no=seq
      AND finished IS NULL AND began>t-interval '30 seconds' FOR UPDATE;
    SELECT * INTO STRICT s FROM routine_source x WHERE id=b.source AND enabled AND until_at>t
      AND b.policy=sha256(convert_to(to_jsonb(x)::text,'UTF8'));
    output:=a->'data'; code:=(output->>'status')::int;
    IF (code BETWEEN 100 AND 599 AND (code<>200 OR output->>'hash' ~ '^[a-f0-9]{64}$')) IS NOT TRUE
      THEN RAISE insufficient_privilege; END IF;
    output:=output-ARRAY['state','since','gaps','approval','policy'];
    IF code=200 AND st='FG2' AND output?'links' THEN
      IF (b.address=s.seed AND jsonb_typeof(output->'links')='array'
        AND jsonb_array_length(output->'links') BETWEEN 1 AND 100 AND NOT output?'fields'
        AND NOT EXISTS(SELECT FROM jsonb_array_elements_text(output->'links') l(url)
          WHERE NOT starts_with(l.url,s.origin||'/') OR l.url IS NULL)) IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
    END IF;
    IF output?'issue' AND st<>'FG3' THEN output:=output||'{"state":"review"}';
    ELSIF st='FG1' AND code=200 THEN
      FOR r IN SELECT value FROM jsonb_array_elements(output->'institutions') LOOP
        IF NOT EXISTS(SELECT FROM institutions WHERE slug=r->>'slug' OR starts_with(website_url||'/',(r->>'origin')||'/')) THEN
          INSERT INTO fg1_institution_candidate(request_id,institution_id,version,origin,name,slug,evidence,action,actor)
            VALUES(gen_random_uuid(),gen_random_uuid(),1,r->>'origin',r->>'name',r->>'slug',
              decode(output->>'hash','hex'),'propose',sha256(convert_to('routine/FG1/'||run_id,'UTF8')))
            ON CONFLICT DO NOTHING;
        END IF;
      END LOOP;
    ELSIF st='FG2' AND code=200 AND (b.address<>s.seed OR output?'fields') THEN
      SELECT value INTO STRICT r FROM jsonb_array_elements(s.rules) WHERE value->>'url'=b.address;
      gaps:=quality_gaps(output->'fields'||jsonb_build_object('url',b.address,'institution_name',
        (SELECT name FROM institutions WHERE id=s.institution)));
      output:=output||jsonb_build_object('gaps',gaps,'state',CASE WHEN gaps='{}'
        AND output#>>'{fields,zone}'='America/Lima' AND output#>>'{fields,course}'=r->>'course'
        AND output#>>'{fields,course}' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        AND output#>>'{fields,category}' ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        AND output#>>'{fields,edition}' ~ '^[1-9][0-9]{0,18}$'
        AND output#>>'{fields,category}'=r->>'category' AND output#>>'{fields,edition}'=r->>'edition'
        AND output#>>'{fields,category_name}'=r->>'category_name' AND output#>>'{fields,slug}'=r->>'slug'
        AND (output#>>'{fields,start}')::date>=(t AT TIME ZONE 'America/Lima')::date
        THEN 'qualified' ELSE 'review' END);
      IF output->>'state'='qualified' AND s.publish_until>t AND NOT EXISTS(
        SELECT FROM routine_run w WHERE w.address=b.address AND w.result->>'state'='retired') THEN
        output:=output||jsonb_build_object('approval',gen_random_uuid(),'policy','quality-011');
      END IF;
    ELSIF st='FG3' THEN
      SELECT result INTO previous FROM routine_run WHERE source=s.id AND address=b.address AND station=st
        AND finished IS NOT NULL ORDER BY began DESC LIMIT 1;
      gone:=(previous->>'since')::timestamptz;
      SELECT result INTO r FROM routine_run WHERE source=s.id AND address=b.address AND station='FG2'
        AND finished IS NOT NULL ORDER BY began DESC LIMIT 1;
      IF code IN (404,410) THEN gone:=coalesce(gone,t);
      ELSIF code=200 AND NOT output?'issue' AND r->>'state'='qualified' AND output->>'hash'=r->>'hash' AND output->'fields'=r->'fields' THEN gone:=NULL; END IF;
      output:=output||jsonb_build_object('since',gone,'state',CASE
        WHEN code IN (404,410) AND t>gone+interval '72 hours' THEN 'retired'
        WHEN code=200 AND output#>>'{fields,start}'<>r#>>'{fields,start}' THEN 'date_changed'
        WHEN code=200 AND NOT output?'issue' AND output->>'hash'=r->>'hash' AND r->>'state'='qualified'
          AND output->'fields'=r->'fields' THEN 'current'
        ELSE 'hold' END);
    END IF;
    UPDATE routine_run SET result=output,finished=t WHERE job=b.job;
    -- El contrato no admite una toma 101. Cerrar con el último resultado
    -- en la misma transacción, sin gastar cuota ni simular una toma vacía.
    IF seq=100 THEN
      UPDATE routine_execution SET ended=t WHERE execution=run_id AND station=st AND ended IS NULL;
      IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
      UPDATE flow_control SET completed_at=t WHERE station=st AND ticket=run_id AND completed_at IS NULL;
      IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
    END IF;
    RETURN (CASE WHEN seq=100 THEN '{"closed":true}'::jsonb ELSE '{}'::jsonb END)
      || jsonb_build_object('job',b.job,'state',coalesce(output->>'state',CASE WHEN code=200 THEN 'recorded' ELSE 'hold' END));
  END $step$;
  REVOKE ALL ON FUNCTION catalogo_privado.routine_step(text,jsonb) FROM PUBLIC,anon,authenticated,service_role;
  -- Cierre conservador independiente del emisor. No se crea un HTTP ni
  -- se permite continuar el run. La causa y el recibo quedan en la bitácora.
  CREATE FUNCTION catalogo_privado.routine_reconcile(st text,run_id text,receipt bytea)
    RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,catalogo_privado,pg_temp AS $resolve$
  DECLARE t timestamptz;
  BEGIN
    IF session_user<>'postgres' OR current_user<>'sm_catalog_owner' OR octet_length(receipt) IS DISTINCT FROM 32
      THEN RAISE insufficient_privilege; END IF;
    PERFORM pg_advisory_xact_lock(28031407);
    t:=clock_timestamp();
    UPDATE routine_execution e SET ended=t,reconciliation=receipt
      WHERE e.station=st AND e.execution=run_id AND ended IS NULL
        AND (e.started<=t-interval '45 minutes' OR EXISTS(SELECT FROM routine_run w WHERE w.station=st
          AND w.execution=run_id AND w.finished IS NULL AND w.began<=t-interval '30 seconds'));
    IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
    UPDATE routine_run w SET finished=t,result=jsonb_build_object('state','uncertain','issue','transport',
        'since',(SELECT p.result->'since' FROM routine_run p WHERE p.address=w.address AND p.station=st
          AND p.finished IS NOT NULL ORDER BY p.began DESC LIMIT 1))
      WHERE w.station=st AND w.execution=run_id AND w.finished IS NULL;
    UPDATE flow_control SET completed_at=t WHERE station=st AND ticket=run_id;
    IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
  END $resolve$;
  REVOKE ALL ON FUNCTION routine_reconcile(text,text,bytea) FROM PUBLIC,anon,authenticated,service_role;
  CREATE FUNCTION public.sm_routine(body text,signature text) RETURNS jsonb
  LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $endpoint$
  DECLARE q jsonb; result jsonb;
  BEGIN
    IF session_user<>'authenticator' OR current_setting('role')<>'anon'
      OR (SELECT trim(pg_get_viewdef(oid)) FROM pg_class WHERE relnamespace='public'::regnamespace AND relname='studiamatch_esquema_certificacion') IS DISTINCT FROM 'SELECT ''20261230150016''::text AS version;'
      THEN RAISE insufficient_privilege; END IF;
    q:=catalogo_privado.routine_auth(body,signature);
    IF jsonb_array_length(q->'args')<>1 THEN RAISE insufficient_privilege; END IF;
    result:=catalogo_privado.routine_step(q->>'op',q#>'{args,0}');
    IF clock_timestamp()>=to_timestamp((q->>'end')::bigint) THEN RAISE insufficient_privilege; END IF;
    RETURN jsonb_build_object('value',result,'scope','routine','nonce',q->>'nonce','version','20261229032727');
  EXCEPTION WHEN OTHERS THEN RAISE insufficient_privilege USING MESSAGE='Servicio sin confirmar';
  END $endpoint$;
  REVOKE ALL ON FUNCTION public.sm_routine(text,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION public.sm_routine(text,text) TO anon;
  -- Corte por política de publicación, distinto de las órdenes y del permiso de contacto.
  CREATE FUNCTION catalogo_privado.routine_cut(inst uuid,pin bytea) RETURNS jsonb
    LANGUAGE sql VOLATILE SET search_path=pg_catalog,catalogo_privado,pg_temp AS $cut$
    WITH sources AS (
      SELECT s.*,i.name,i.slug,p.site_type,sha256(convert_to(to_jsonb(s)::text,'UTF8')) stamp
        FROM routine_source s JOIN institutions i ON i.id=s.institution
        JOIN institution_profiles p ON p.institution_id=i.id
        WHERE s.institution=inst AND pin=sha256(convert_to('service-016/'||encode(s.pair_hash,'hex'),'UTF8'))
          AND s.pair_hash=sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
    ), latest AS (
      SELECT DISTINCT ON (source,address,station) * FROM routine_run rr WHERE rr.station='FG3'
      ORDER BY source,address,station,began DESC
    ), live AS (
      SELECT s.id sid,b.address,b.result->'fields' f,b.job,b.result->>'hash' raw_hash,
        b.finished captured,b.result->>'approval' approval,
        m.job monitor,m.finished observed,least(b.finished+interval '7 days',m.finished+interval '24 hours',
          s.publish_until,s.until_at) deadline
      FROM sources s JOIN latest m ON m.source=s.id AND m.policy=s.stamp
      JOIN LATERAL (
        SELECT * FROM routine_run u WHERE u.source=s.id AND u.address=m.address
          AND u.station='FG2' AND u.began<m.began ORDER BY u.began DESC LIMIT 1
      ) b ON b.policy=s.stamp
      WHERE s.enabled AND s.publish_until>clock_timestamp() AND s.until_at>clock_timestamp()
        AND b.result->>'state'='qualified' AND b.result?'approval' AND m.result->>'state'='current'
        AND b.result->>'hash'=m.result->>'hash' AND b.result->'fields'=m.result->'fields' AND m.began>b.finished
        -- No trasladar ni renovar la prueba anterior. Toda recaptura posterior
        -- debe estar cerrada, aprobada e idéntica salvo el UUID de aprobación.
        AND NOT EXISTS(SELECT FROM routine_run u WHERE u.source=s.id AND u.address=b.address
          AND u.station='FG2' AND u.began>b.began AND (u.policy<>b.policy OR u.finished IS NULL
            OR NOT (u.result?'approval') OR (u.result-'approval') IS DISTINCT FROM (b.result-'approval')))
        AND m.finished>clock_timestamp()-interval '24 hours' AND b.finished>clock_timestamp()-interval '7 days'
        AND (b.result#>>'{fields,start}')::date>=(clock_timestamp() AT TIME ZONE 'America/Lima')::date
        AND NOT EXISTS(SELECT FROM routine_run w WHERE w.address=b.address AND w.result->>'state'='retired')
        AND NOT EXISTS(SELECT FROM routine_run u WHERE u.address=b.address AND u.station='FG3'
          AND u.result->>'state'='date_changed' AND u.began>b.finished)
        AND NOT EXISTS(SELECT FROM courses c WHERE c.url=b.address OR c.id=(b.result#>>'{fields,course}')::uuid)
        AND NOT EXISTS(SELECT FROM pair_event e WHERE e.institution_id=inst)
    )
    SELECT jsonb_build_object('service','016','type',s.site_type,'origin',s.origin,
      'generation',((SELECT count(*) FROM routine_run)+1)::text,'rows',
      coalesce((SELECT jsonb_agg(jsonb_build_object('job',job,'approval',approval,'monitor',monitor,
        'captured',extract(epoch FROM captured)*1000000,'observed',extract(epoch FROM observed)*1000000,
        'until',floor(extract(epoch FROM deadline)*1000),'raw',raw_hash,'edition',f->>'edition',
        'projection',jsonb_build_array(
          to_jsonb(jsonb_populate_record(NULL::courses,jsonb_build_object(
            'id',f->>'course','institution_id',inst,'category_id',f->>'category','name',f->>'name',
            'slug',f->>'slug','url',address,'price_pen',f->'price_pen','price_status',f->>'price_status',
            'mode',f->>'mode','duration',f->>'duration','description_long',f->>'description_long',
            'start_date',f->>'start','course_type','course','created_at',captured,'updated_at',captured)))
            ||jsonb_build_object('view_count',NULL,'comparison_count',NULL,'roi_months',NULL),
          jsonb_build_object('id',inst,'name',s.name,'slug',s.slug),
          jsonb_build_object('id',f->>'category','name',f->>'category_name'))) ORDER BY address)
       FROM live WHERE sid=s.id),'[]'::jsonb)) FROM sources s
  $cut$;
  REVOKE ALL ON FUNCTION catalogo_privado.routine_cut(uuid,bytea) FROM PUBLIC,anon,authenticated,service_role;
  definition:=pg_get_functiondef('catalogo_privado.edition_cut(uuid,bytea)'::regprocedure);
  original:=' PERFORM pg_advisory_xact_lock_shared(28031406);';
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Corte no reconocido'; END IF;
  EXECUTE replace(definition,original,original||$new$
    snapshot:=routine_cut(inst,pair);
    IF snapshot IS NOT NULL THEN RETURN snapshot; END IF;
  $new$);

  -- La frecuencia mensual es una propiedad del calendario, nunca de la hora del servidor.
  ALTER TABLE flow_control ADD COLUMN last_sunday boolean NOT NULL DEFAULT false
    CHECK(NOT last_sunday OR (station='FG1' AND week_mask=64 AND local_minute IS NOT NULL));
  CREATE FUNCTION catalogo_privado.month_slot(local_now timestamp, minute_of_day int,last_used date)
    RETURNS timestamp LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $month$
    SELECT min(slot) FROM (SELECT local_now::date+n+make_time(minute_of_day/60,minute_of_day%60,0) slot
      FROM generate_series(0,62) n) slots
    WHERE extract(isodow FROM slot)=7 AND extract(month FROM slot)<>extract(month FROM slot+interval '7 days')
      AND slot>local_now AND (last_used IS NULL OR slot::date>last_used)
  $month$;
  REVOKE ALL ON FUNCTION catalogo_privado.month_slot(timestamp,int,date) FROM PUBLIC,anon,authenticated,service_role;
  definition:=pg_get_functiondef('catalogo_privado.schedule_status()'::regprocedure);
  original:='next_slot(localtime_lima,local_minute,week_mask,last_slot) END,';
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Calendario incompatible'; END IF;
  EXECUTE replace(definition,original,$new$CASE WHEN last_sunday THEN month_slot(localtime_lima,local_minute,last_slot)
    ELSE next_slot(localtime_lima,local_minute,week_mask,last_slot) END END,
    'lastSunday',coalesce(last_sunday,false),
    'pending',coalesce(requested_at>clock_timestamp()-interval '5 minutes' AND (claimed_at IS NULL OR requested_at>claimed_at),false),
    'shortfall',CASE WHEN n='FG2' THEN (SELECT count(*) FROM routine_source x WHERE enabled AND NOT directory
      AND x.publish_until>statement_timestamp() AND x.daily<jsonb_array_length(x.rules)+
        CASE WHEN EXISTS(SELECT FROM jsonb_array_elements(x.rules) z WHERE z->>'url'=x.seed) THEN 1 ELSE 2 END)
      ELSE 0 END,
    'history',coalesce((SELECT jsonb_agg(entry ORDER BY started DESC) FROM (
      SELECT e.started,jsonb_build_object('at',to_char(e.started AT TIME ZONE 'America/Lima','DD/MM/YYYY HH24:MI:SS'),
        'duration',round(extract(epoch FROM coalesce(e.ended,statement_timestamp())-e.started)::numeric,2),
        'manual',e.manual,'calendar',e.window_day IS NOT NULL,'actions',e.action_id IS NOT NULL,
        'status',c.latest,'captures',coalesce(c.items,'[]'),
        'state',CASE WHEN e.ended IS NULL THEN CASE WHEN c.lost OR
          e.started<=statement_timestamp()-interval '45 minutes' THEN 'uncertain' ELSE 'running' END
          WHEN e.reconciliation IS NOT NULL THEN 'reconciled' WHEN c.items IS NULL THEN 'idle' WHEN c.failed THEN 'error' ELSE c.state END) entry
      FROM routine_execution e CROSS JOIN LATERAL (
        SELECT jsonb_agg(jsonb_build_object('step',w.step_no,'status',w.result->>'status',
          'duration',round(extract(epoch FROM w.finished-w.began)::numeric,2),
          'state',phase) ORDER BY w.step_no) items,
          bool_or(w.finished IS NULL AND w.began<=statement_timestamp()-interval '30 seconds') lost,
          bool_or(w.result->>'status'<>'200' OR w.result?'issue') failed,
          (array_agg(w.result->>'status' ORDER BY w.step_no DESC))[1] latest,
          (array_agg(phase ORDER BY w.step_no DESC))[1] state
        FROM routine_run w CROSS JOIN LATERAL (SELECT CASE WHEN w.finished IS NULL THEN 'pending'
          WHEN w.result->>'issue'='transport' THEN 'uncertain' WHEN w.result?'issue' THEN 'review' ELSE coalesce(w.result->>'state',
            CASE WHEN w.result->>'status'='200' THEN 'recorded' ELSE 'hold' END) END phase) d
        WHERE w.station=e.station AND w.execution=e.execution) c
      WHERE e.station=n ORDER BY e.started DESC LIMIT 10) h),'[]'),$new$);
  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  original:='week_mask=coalesce(mask,127),configured_at=';
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Edición incompatible'; END IF;
  definition:=replace(definition,original,$new$week_mask=coalesce(mask,127),
          last_sunday=CASE WHEN NOT args?'lastSunday' THEN false
            WHEN jsonb_typeof(args->'lastSunday')='boolean' THEN (args->>'lastSunday')::boolean END,
          configured_at=$new$);
  original:='ELSE ''schedule/''||';
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Auditoría incompatible'; END IF;
  definition:=replace(definition,original,$new$ELSE (CASE WHEN args->'lastSunday'='true' THEN 'monthly/' ELSE 'schedule/' END)||$new$);
  original:=$old$ELSIF op='settings' THEN$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Panel incompatible'; END IF;
  definition:=replace(definition,original,$new$ELSIF op='settings' AND args->>'action'='run' THEN
    PERFORM pg_advisory_xact_lock(28031407);
    IF business IS DISTINCT FROM 'admin' OR EXISTS(SELECT FROM pilot_night) OR EXISTS(SELECT FROM pilot_order)
      OR (args->>'station' IN ('FG1','FG2','FG3') AND args-ARRAY['action','station','scheduleRevision']='{}') IS NOT TRUE
      THEN RAISE insufficient_privilege; END IF;
    INSERT INTO flow_control(station,max_attempts,budget) VALUES(args->>'station',1,1) ON CONFLICT DO NOTHING;
    UPDATE flow_control SET requested_at=clock_timestamp() WHERE station=args->>'station'
      AND station||':'||coalesce(extract(epoch FROM configured_at)::text,'0')=args->>'scheduleRevision'
      AND (requested_at IS NULL OR requested_at<clock_timestamp()-interval '5 minutes')
      AND (claimed_at IS NULL OR completed_at IS NOT NULL OR claimed_at>=date_trunc('minute',clock_timestamp()))
      AND NOT EXISTS(SELECT FROM routine_run u WHERE u.station=args->>'station' AND u.finished IS NULL
        AND u.began<=clock_timestamp()-interval '30 seconds');
    IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
    UPDATE routine_execution SET manual=true WHERE station=args->>'station'
      AND started>=date_trunc('minute',clock_timestamp()) AND NOT manual
      AND execution=(SELECT ticket FROM flow_control WHERE station=args->>'station');
    IF FOUND THEN
      UPDATE flow_control SET requested_at=claimed_at WHERE station=args->>'station';
    END IF;
    result:=accounts('setting',jsonb_build_object('name','run','station',args->>'station','reason','Ejecución manual desde el portal'),who);
  ELSIF op='settings' THEN$new$);
  original:=$old$'issues',(SELECT coalesce(jsonb_agg$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Cola incompatible'; END IF;
  EXECUTE replace(definition,original,$new$'issues',(SELECT coalesce(jsonb_agg(jsonb_build_object(
    'institution',i.name,'reason',CASE WHEN w.result->>'state'='date_changed' THEN 'date'
      ELSE 'evidence' END,'source',w.address)),'[]')
    FROM (SELECT DISTINCT ON (address) * FROM routine_run rr WHERE rr.station IN ('FG2','FG3')
      AND (rr.station='FG2' OR rr.result->>'state' IN ('date_changed','retired','current'))
      ORDER BY address,began DESC) w JOIN routine_source src ON src.id=w.source JOIN institutions i ON i.id=src.institution
      WHERE src.enabled AND w.result->>'state' IN ('review','date_changed')) ||
    (SELECT coalesce(jsonb_agg$new$);
  definition:=pg_get_functiondef('public.sm_night(text,text)'::regprocedure);
  IF array_length(string_to_array(definition,'20261230093015'),1)<>2 THEN RAISE EXCEPTION 'RPC incompatible'; END IF;
  EXECUTE replace(definition,'20261230093015','20261230150016');
  SET LOCAL ROLE NONE;
  REVOKE CREATE ON SCHEMA public FROM sm_catalog_owner;
  SET LOCAL search_path=pg_catalog;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261230150016'::text AS version;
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
  IF actual IS DISTINCT FROM 'c54919db0ddb42bf4b33711650d8d9cd40a9bba00ca109edfad3f30639773838' THEN RAISE EXCEPTION 'Inventario 016 %',actual; END IF;
END
$certificacion$;
