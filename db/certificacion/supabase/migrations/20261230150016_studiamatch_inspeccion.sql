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
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  GRANT CREATE ON SCHEMA catalogo_privado TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  ALTER TABLE admin_privado.https_keys DROP CONSTRAINT https_keys_scope_check,
    ADD CHECK(scope IN ('enrol','panel','flow','site','approve','night','observe_operator','observe_verifier'));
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
  IF actual IS DISTINCT FROM '3e864faae75c374642895b15749015b98c36e8e5aa95443a3ca6928166e9bfbb' THEN RAISE EXCEPTION 'Inventario 016 %',actual; END IF;
END
$certificacion$;
