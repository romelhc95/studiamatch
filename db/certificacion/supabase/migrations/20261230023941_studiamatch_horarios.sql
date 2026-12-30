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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='b31566ac1f1e60fcd3d3d732dee7560ed6ceb3df42dcdf99acda41352634536b' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053')
       AND right(statements[1],15)=('$certifica'||'cion$') THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 011 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;

  -- Una hora previa conserva sus siete días. Sin hora, la máscara queda inactiva.
  ALTER TABLE catalogo_privado.flow_control ADD COLUMN week_mask smallint NOT NULL DEFAULT 127
    CHECK(week_mask BETWEEN 1 AND 127 AND (local_minute IS NOT NULL OR week_mask=127));

  -- Lunes = bit 0, domingo = bit 6. La hora de entrada ya está en Lima.
  CREATE FUNCTION catalogo_privado.next_slot(local_now timestamp, minute_of_day int, mask int, last_used date)
    RETURNS timestamp LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $fn$
    SELECT min(slot)
    FROM (SELECT local_now::date + n + make_time(minute_of_day/60,minute_of_day%60,0) AS slot
          FROM generate_series(0,7) n) candidates
    WHERE slot>local_now AND (last_used IS NULL OR slot::date>last_used)
      AND (mask & (1 << (extract(isodow FROM slot)::int-1)))<>0
  $fn$;
  REVOKE ALL ON FUNCTION catalogo_privado.next_slot(timestamp,int,int,date) FROM PUBLIC,anon,authenticated,service_role;

  -- Mantener la proyección sellada de motores de 011. No devolver sobres al navegador.
  definition:=pg_get_functiondef('catalogo_privado.schedule_status()'::regprocedure);
  original:=$old$'next',CASE WHEN local_minute IS NOT NULL AND NOT maintenance THEN
    (today+CASE WHEN last_slot>=today OR localtime_lima::time>=make_time(local_minute/60,local_minute%60,0) THEN 1 ELSE 0 END)
     +make_time(local_minute/60,local_minute%60,0) END$old$;
  replacement:=$new$'next',CASE WHEN local_minute IS NOT NULL AND NOT maintenance THEN
    next_slot(localtime_lima,local_minute,week_mask,last_slot) END,
  'days',ARRAY(SELECT d FROM generate_series(1,7) d WHERE local_minute IS NOT NULL
                AND (week_mask & (1 << (d-1)))<>0 ORDER BY d),
  'scheduleRevision',n||':'||coalesce(extract(epoch FROM configured_at)::text,'0')$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Lectura incompatible'; END IF;
  EXECUTE replace(definition,original,replacement);

  -- Ya bajo bloqueo 28031407. Sin revisión vinculada a la estación no hay escritura.
  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  original:=$old$      IF (jsonb_typeof(args->'paused')='boolean' AND (args->'minute'='null' OR
          (args->>'minute' ~ '^[0-9]{1,4}$' AND (args->>'minute')::int BETWEEN 0 AND 1439))) IS NOT TRUE
      THEN RAISE EXCEPTION 'Horario inválido'; END IF;
      UPDATE flow_control SET maintenance=(args->>'paused')::boolean,local_minute=(args->>'minute')::int,
        configured_at=clock_timestamp() WHERE station=args->>'station';$old$;
  replacement:=$new$      DECLARE mask int; selected int;
      BEGIN
        -- Contar solo días ISO distintos. Rechaza repetidos, fracciones, nulos y cadenas.
        SELECT sum(1 << (n-1)),count(*) INTO mask,selected
          FROM generate_series(1,7) n WHERE args->'days' @> jsonb_build_array(n);
        IF (jsonb_typeof(args->'paused')='boolean' AND jsonb_typeof(args->'days')='array'
          AND jsonb_array_length(args->'days')=selected AND jsonb_typeof(args->'reason')='string'
          AND ((args->'minute'='null' AND selected=0) OR (selected>0 AND jsonb_typeof(args->'minute')='number'
            AND args->>'minute' ~ '^[0-9]{1,4}$' AND (args->>'minute')::int BETWEEN 0 AND 1439))) IS NOT TRUE
        THEN RAISE EXCEPTION 'Horario inválido'; END IF;
        UPDATE flow_control SET maintenance=(args->>'paused')::boolean,local_minute=(args->>'minute')::int,
          week_mask=coalesce(mask,127),configured_at=greatest(clock_timestamp(),configured_at+interval '1 microsecond')
          WHERE station=args->>'station'
            AND station||':'||coalesce(extract(epoch FROM configured_at)::text,'0')=args->>'scheduleRevision';
        IF NOT FOUND THEN RAISE EXCEPTION 'Horario desactualizado' USING ERRCODE='P0002'; END IF;
      END;$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Escritura incompatible'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$ELSE 'schedule' END$old$;
  replacement:=$new$ELSE 'schedule/'||(args->>'scheduleRevision')||'/'||(args->'days')::text||'/'||
      coalesce(args->>'minute','manual')||'/'||(args->>'paused') END$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Auditoría incompatible'; END IF;
  EXECUTE replace(definition,original,replacement);

  -- Una ventana por fecha local, incluso tras editar o reanudar. Las órdenes
  -- manuales siguen pasando por todos los controles de origen, cuota y pausa.
  definition:=pg_get_functiondef('catalogo_privado.admit_station(jsonb)'::regprocedure);
  original:=$old$WHERE station=st AND q->'scheduled'='true'$old$;
  replacement:=$new$WHERE station=st AND q->'scheduled'='true'
        AND (week_mask & (1 << (extract(isodow FROM t AT TIME ZONE 'America/Lima')::int-1)))<>0$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Admisión incompatible'; END IF;
  EXECUTE replace(definition,original,replacement);

  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261230023941'::text AS version;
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
  IF actual IS DISTINCT FROM 'eec6858af324d5aeb93384724899cda57868b43220ec1ed8ecdcd92d11c9ce99' THEN RAISE EXCEPTION 'Inventario 012 %',actual; END IF;
END
$certificacion$;
