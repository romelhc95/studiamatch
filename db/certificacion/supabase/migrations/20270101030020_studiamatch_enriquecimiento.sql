DO $certificacion$
DECLARE
  actual text;
  definition text;
  fn regprocedure;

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
  IF ((((SELECT count(*)=5 AND bool_and(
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='24b47d8060c43695300a40ee4cf2f62f6c1e594a8481607af51e7d4bf31cf1f7' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941','20261230033611','20261230053014','20261230093015','20261230150016','20261231010017','20270101010018','20270101020019')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07', '20261230033611:studiamatch_ordenes:1:52b77ba5ee77a58502ab78694f44ffe86201b52f6a737fcb57dd51183b304855', '20261230053014:studiamatch_piloto_nocturno:1:fa4df6dfe58105d785572136b1242639ef83c9d0fa39541eaedc15c1d84e3e69', '20261230093015:studiamatch_visibilidad:1:a22d96e9915654e7f065e687f083e42fca4f1b5d835ee0bf8feffac38abb9b51', '20261230150016:studiamatch_inspeccion:1:5fbd4dcb66be1f6bcf44ad59b0fbd7de58b448c4edb749c4cfe6486e5b4826c9', '20261231010017:studiamatch_fuentes:1:aec1f1ba77e2e7706179825cc2a9a7d5e7d9a2b6c751f3ffaffbb479f8ef1273', '20270101010018:studiamatch_catalogo_admin:1:da59ee0d0cec653911daa2fde3e9a77d6079a1d4217bf104af27dc7df3e5370a', '20270101020019:studiamatch_monitor:1:d93a686c471636e59d9346b7a445a70e5eb336cbb5bea1edc68b871f3f888da0']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727')) IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 019 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  PERFORM pg_advisory_xact_lock(28031407);
  GRANT sm_admin_reader,sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT CREATE ON SCHEMA public TO sm_admin_reader,sm_catalog_owner;
  SET LOCAL ROLE sm_admin_reader;
  EXECUTE replace(pg_get_functiondef('public.sm_release(text,text)'::regprocedure),'20270101020019','20270101030020');
  SET LOCAL ROLE sm_catalog_owner;
  FOREACH fn IN ARRAY ARRAY['public.sm_routine(text,text)'::regprocedure,'public.sm_night(text,text)'::regprocedure,
    'catalogo_privado.inspect_cut(text,text,text)'::regprocedure] LOOP
    EXECUTE replace(pg_get_functiondef(fn),'20270101020019','20270101030020');
  END LOOP;

  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  -- No cambiar el alcance de permisos antiguos ni abrir una fuente al migrar.
  IF EXISTS(SELECT FROM routine_source WHERE origin='https://posgrado.utec.edu.pe' AND publish_until IS NOT NULL)
    THEN RAISE EXCEPTION 'Revisar permiso UTEC anterior'; END IF;

  CREATE FUNCTION catalogo_privado.routine_public_window() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $window$
  DECLARE t timestamptz:=clock_timestamp();
  BEGIN
    IF NEW.origin='https://posgrado.utec.edu.pe' AND NEW.publish_until IS NOT NULL AND
      (NEW.enabled AND NEW.publish_until>t AND NEW.publish_until=NEW.until_at
        AND NEW.until_at<=t+interval '24 hours' AND NEW.daily=2 AND NEW.spacing>=10
        AND NEW.seed='https://posgrado.utec.edu.pe/cursos/programa-en-python'
        AND jsonb_array_length(NEW.rules)=1 AND NEW.rules#>>'{0,url}'=NEW.seed
        AND NEW.rules#>>'{0,institution}'=NEW.institution::text
        AND NEW.rules->0 @> $rule${"topic":"Programa en Python","category_name":"Programación","zone":"America/Lima","reader":{"type":"traditional_ssr","format":"facts","config":{"version":1,"root":"section.relative > div.template__container > div","title":"h1","description":"div.flex.flex-col > p > span","facts":{"start":{"path":"div.flex.flex-col.border-b > div > p","label":"Inicio:"},"duration":{"path":"div.flex.flex-col.border-b > div > p","label":"Duración:"},"mode":{"path":"div.flex.flex-col.border-b > div > p","label":"Modalidad:"}},"date":"es","schedule":{"block":"div.border-t","heading":"p.font-medium","label":"Horario de clases","line":"div.flex.flex-col > p.flex.items-center","exception":"Sesión presencial:"}}}}$rule$::jsonb) IS NOT TRUE
    THEN RAISE EXCEPTION 'Ventana pública no acreditada'; END IF;
    RETURN NEW;
  END $window$;
  REVOKE ALL ON FUNCTION catalogo_privado.routine_public_window() FROM PUBLIC,anon,authenticated,service_role;
  CREATE TRIGGER public_window BEFORE INSERT OR UPDATE ON catalogo_privado.routine_source
    FOR EACH ROW EXECUTE FUNCTION catalogo_privado.routine_public_window();

  definition:=pg_get_functiondef('catalogo_privado.routine_seeds(catalogo_privado.routine_source,text,text,jsonb)'::regprocedure);
  EXECUTE replace(definition,'x.directory OR x.publish_until IS NOT NULL OR',
    $new$x.directory OR (x.publish_until IS NOT NULL AND x.origin<>'https://posgrado.utec.edu.pe') OR$new$);

  -- La cadena sellada solo sale por la toma autenticada de FG2. El monitor
  -- recibe los dos valores anteriores, nunca el motor ni sus sobres.
  definition:=pg_get_functiondef('catalogo_privado.routine_step(text,jsonb)'::regprocedure);
  definition:=replace(definition,$old$'spacing',s.spacing,$old$,$new$'spacing',s.spacing,
        'enginePin',CASE WHEN st='FG2' AND r IS NOT NULL THEN (SELECT encode(sha256(convert_to(engine::text,'UTF8')),'hex') FROM flow_control WHERE station='FG2') END,
        'engine',CASE WHEN st='FG2' AND r IS NOT NULL THEN (SELECT engine FROM flow_control WHERE station='FG2') END,
        'replay',CASE WHEN st='FG3' THEN (
          SELECT CASE WHEN u.policy=b.policy AND u.result->>'state'='qualified' AND u.result#>>'{inference,used}'='true'
          THEN jsonb_build_object('document',u.result->>'document',
            'mode',CASE WHEN u.result#>>'{inference,mode}'='true' THEN u.result#>>'{fields,mode}' END,
            'duration',CASE WHEN u.result#>>'{inference,duration}'='true' THEN u.result#>>'{fields,duration}' END) END
          FROM routine_run u WHERE u.source=s.id AND u.address=addr AND u.station='FG2' ORDER BY u.began DESC LIMIT 1) END,$new$);
  EXECUTE replace(definition,$old$output:=a->'data';$old$,$new$output:=a->'data';
    IF output?'inference' THEN
      IF st<>'FG2' OR output->>'enginePin' IS DISTINCT FROM
        (SELECT encode(sha256(convert_to(engine::text,'UTF8')),'hex') FROM flow_control WHERE station='FG2')
        OR output->>'enginePin' IS NULL THEN RAISE insufficient_privilege; END IF;
    END IF;$new$);
  SET LOCAL ROLE NONE;
  REVOKE CREATE ON SCHEMA public FROM sm_catalog_owner,sm_admin_reader;
  REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
  SET LOCAL search_path=pg_catalog;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20270101030020'::text AS version;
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
  IF actual IS DISTINCT FROM 'cdf4d6ea236a90a399a666c5cb10cdf3250b31039b6a04eb333fa1136b3b0cff' THEN RAISE EXCEPTION 'Inventario 020 %',actual; END IF;
END
$certificacion$;
