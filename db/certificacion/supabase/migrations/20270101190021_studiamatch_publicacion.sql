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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='cdf4d6ea236a90a399a666c5cb10cdf3250b31039b6a04eb333fa1136b3b0cff' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941','20261230033611','20261230053014','20261230093015','20261230150016','20261231010017','20270101010018','20270101020019','20270101030020')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07', '20261230033611:studiamatch_ordenes:1:52b77ba5ee77a58502ab78694f44ffe86201b52f6a737fcb57dd51183b304855', '20261230053014:studiamatch_piloto_nocturno:1:fa4df6dfe58105d785572136b1242639ef83c9d0fa39541eaedc15c1d84e3e69', '20261230093015:studiamatch_visibilidad:1:a22d96e9915654e7f065e687f083e42fca4f1b5d835ee0bf8feffac38abb9b51', '20261230150016:studiamatch_inspeccion:1:5fbd4dcb66be1f6bcf44ad59b0fbd7de58b448c4edb749c4cfe6486e5b4826c9', '20261231010017:studiamatch_fuentes:1:aec1f1ba77e2e7706179825cc2a9a7d5e7d9a2b6c751f3ffaffbb479f8ef1273', '20270101010018:studiamatch_catalogo_admin:1:da59ee0d0cec653911daa2fde3e9a77d6079a1d4217bf104af27dc7df3e5370a', '20270101020019:studiamatch_monitor:1:d93a686c471636e59d9346b7a445a70e5eb336cbb5bea1edc68b871f3f888da0', '20270101030020:studiamatch_enriquecimiento:1:24f1e44c21bd26891113da6880ce55dff151043e430684ca22aec61b043b4545']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727')) IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 020 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  PERFORM pg_advisory_xact_lock(28031407);
  GRANT sm_admin_reader,sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT CREATE ON SCHEMA public TO sm_admin_reader,sm_catalog_owner;
  SET LOCAL ROLE sm_admin_reader;
  EXECUTE replace(pg_get_functiondef('public.sm_release(text,text)'::regprocedure),'20270101030020','20270101190021');
  SET LOCAL ROLE sm_catalog_owner;
  FOREACH fn IN ARRAY ARRAY['public.sm_routine(text,text)'::regprocedure,'public.sm_night(text,text)'::regprocedure,
    'catalogo_privado.inspect_cut(text,text,text)'::regprocedure] LOOP
    EXECUTE replace(pg_get_functiondef(fn),'20270101030020','20270101190021');
  END LOOP;

  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  IF EXISTS(SELECT FROM routine_run WHERE finished IS NULL OR result ?| ARRAY['scope021','decision021']) THEN
    RAISE EXCEPTION 'Se necesita corte limpio';
  END IF;
  -- Solo cambios demostrables. La huella de documento sigue siendo necesaria para current.
  CREATE FUNCTION catalogo_privado.material_change(base jsonb, seen jsonb)
    RETURNS boolean LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path=pg_catalog AS $change$
    SELECT coalesce(seen->>'status'='200' AND (
      (jsonb_typeof(seen->'fields')='object' AND base->'fields' IS DISTINCT FROM seen->'fields')
      OR (base->>'terms' ~ '^t2:[a-f0-9]{64}$' AND seen->>'terms' ~ '^t2:[a-f0-9]{64}$'
          AND base->>'terms'<>seen->>'terms')),false)
  $change$;
  REVOKE ALL ON FUNCTION material_change(jsonb,jsonb) FROM PUBLIC,anon,authenticated,service_role;

  -- La identidad técnica no incluye el reloj, la cuota ni el contador de revisiones.
  CREATE FUNCTION catalogo_privado.source_scope(s routine_source, addr text)
    RETURNS text LANGUAGE sql STABLE SECURITY INVOKER SET search_path=pg_catalog AS $id$
    SELECT encode(sha256(convert_to(jsonb_build_array(s.id,s.origin,s.institution,encode(s.pair_hash,'hex'),v)::text,'UTF8')),'hex')
    FROM jsonb_array_elements(s.rules) v WHERE v->>'url'=addr AND v->>'institution'=s.institution::text
      AND btrim(v->>'authority')<>'' AND v->>'zone'='America/Lima'
  $id$;
  REVOKE ALL ON FUNCTION catalogo_privado.source_scope(routine_source,text) FROM PUBLIC,anon,authenticated,service_role;

  -- La política nueva solo nace al terminar una lectura de detalle después del corte.
  definition:=pg_get_functiondef('catalogo_privado.routine_step(text,jsonb)'::regprocedure);
  definition:=replace(definition,$old$output:=a->'data';$old$,$new$output:=(a->'data')-ARRAY['scope021','decision021'];$new$);
  definition:=replace(definition,$old$UPDATE routine_run SET result=output,finished=t WHERE job=b.job;$old$,$new$
    IF st='FG2' AND code=200 AND NOT output?'issue' AND output?'fields'
       AND s.publish_until IS NULL AND output->>'document' ~ '^v1:[a-f0-9]{64}$'
       AND source_scope(s,b.address) IS NOT NULL THEN
      output:=output||jsonb_build_object('scope021',source_scope(s,b.address));
      IF output->>'state'='qualified' AND NOT EXISTS(SELECT FROM routine_run WHERE address=b.address AND result->>'state'='retired') THEN
        output:=output||jsonb_build_object('decision021',gen_random_uuid(),'policy','quality-021');
      END IF;
    END IF;
    UPDATE routine_run SET result=output,finished=t WHERE job=b.job;$new$);
  definition:=replace(definition,$old$x.publish_until IS NULL OR x.publish_until<=t OR$old$,
    $new$((x.publish_until IS NULL OR x.publish_until<=t) AND (x.daily<jsonb_array_length(x.rules)+
       CASE WHEN EXISTS(SELECT FROM jsonb_array_elements(x.rules) z WHERE z->>'url'=x.seed) THEN 1 ELSE 2 END
       OR NOT EXISTS(
       SELECT FROM jsonb_array_elements(x.rules) rule WHERE source_scope(x,rule->>'url') IS NOT NULL))) OR$new$);
  -- La presencia HTTP rompe la ausencia incluso si no acredita equivalencia.
  definition:=replace(definition,'ELSIF routine_match(r,output) THEN gone:=NULL;', 'ELSIF code=200 THEN gone:=NULL;');
  definition:=replace(definition,'routine_match(r,output)','(routine_match(r,output) AND NOT material_change(r,output))');
  -- Seguimiento de una edición corregida sin simular que la lectura original era completa.
  definition:=replace(definition,$old$w.result->>'state'='qualified' AND w.policy=sha256(convert_to(to_jsonb(x)::text,'UTF8'))$old$,
    $new$((w.result->>'state'='qualified' AND w.policy=sha256(convert_to(to_jsonb(x)::text,'UTF8')))
      OR (w.result->>'scope021'=source_scope(x,w.address) AND (w.result?'decision021' OR EXISTS(
        SELECT FROM routine_draft d WHERE d.job=w.job AND d.changes#>>'{publication,after}'='publish'))))$new$);
  definition:=replace(definition,$old$SELECT CASE WHEN policy=b.policy THEN result END INTO r$old$,
    $new$SELECT CASE WHEN result->>'scope021'=source_scope(s,b.address) AND (result?'decision021' OR EXISTS(
      SELECT FROM routine_draft d WHERE d.job=routine_run.job AND d.changes#>>'{publication,after}'='publish'))
      THEN result||'{"state":"qualified"}' WHEN policy=b.policy THEN result END INTO r$new$);
  EXECUTE replace(definition,$old$u.policy=b.policy AND u.result->>'state'='qualified'$old$,
    $new$(u.policy=b.policy OR u.result->>'scope021'=source_scope(s,addr)) AND u.result->>'state'='qualified'$new$);

CREATE OR REPLACE VIEW catalogo_privado.routine_catalog WITH (security_invoker=true) AS
WITH captures AS (
 SELECT src.institution,i.name institution_name,i.slug institution_slug,r.source,r.address,r.policy,r.result,r.began,r.job,
   r.result->'fields' f,r.result#>>'{fields,course}' course_key,
   (CASE WHEN r.result?'scope021' THEN r.result->>'scope021'=source_scope(src,r.address) ELSE r.policy=sha256(convert_to(to_jsonb(src)::text,'UTF8')) AND src.enabled AND src.until_at>clock_timestamp() END)
   AND src.publish_until IS NULL AND r.result->>'hash' ~ '^[a-f0-9]{64}$'
   AND src.pair_hash=sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
   AND EXISTS(SELECT FROM jsonb_array_elements(src.rules) rule
     WHERE rule->>'url'=r.address AND rule->>'institution'=src.institution::text
     AND rule->>'course'=r.result#>>'{fields,course}' AND rule->>'edition'=r.result#>>'{fields,edition}'
     AND rule->>'zone'='America/Lima' AND rule->>'category'=r.result#>>'{fields,category}' AND rule->>'slug'=r.result#>>'{fields,slug}'
     AND rule->>'category_name'=r.result#>>'{fields,category_name}' AND r.result#>>'{fields,zone}'='America/Lima'
     AND rule->>'authority' IS NOT DISTINCT FROM r.result#>>'{fields,authority}') AS valid
 FROM routine_run r JOIN routine_source src ON src.id=r.source JOIN institutions i ON i.id=src.institution
 JOIN institution_profiles p ON p.institution_id=i.id
 WHERE r.station='FG2' AND r.finished IS NOT NULL AND r.result->>'state' IN ('review','qualified')
 AND r.result->>'status'='200' AND starts_with(r.address,src.origin||'/') AND r.address !~ '[?#[:space:]]'
 AND r.result#>>'{fields,course}' ~ '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$'
 AND coalesce(r.result#>>'{fields,institution}',src.institution::text)=src.institution::text
 AND coalesce(r.result#>>'{fields,url}',r.address)=r.address
 -- El origen y la institución son inmutables en 016. La regla vigente solo habilita edición.
 AND NOT (r.result?'issue')
), ranked AS (
 SELECT x.*,row_number() OVER w pos,count(*) OVER w readings FROM captures x
 WINDOW w AS (PARTITION BY institution,course_key ORDER BY began DESC,job DESC ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
)
SELECT x.*,CASE WHEN d.matches THEN d.patch END patch,
 d.version IS NOT NULL AND d.matches IS NOT TRUE AS changed,
 CASE WHEN d.matches THEN d.author END author,CASE WHEN d.matches THEN d.reason END reason,d.recorded_at,coalesce(d.version,0) version,
 valid AND f->>'edition' ~ '^[1-9][0-9]{0,18}$' AND
 CASE WHEN f->>'start' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND pg_input_is_valid(f->>'start','date')
 THEN (f->>'start')::date>=(clock_timestamp() AT TIME ZONE 'America/Lima')::date ELSE false END
 AND NOT EXISTS(SELECT FROM routine_run m WHERE m.source=x.source AND m.address=x.address AND
   (m.result->>'state'='retired' OR m.began>x.began AND (m.station='FG2' AND (NOT x.result?'scope021' OR m.result?'fields' AND NOT m.result?'issue') OR m.station='FG3' AND (NOT x.result?'scope021' OR material_change(x.result,m.result)) AND
   (m.result->>'state' IS DISTINCT FROM 'current' OR m.policy IS DISTINCT FROM x.policy OR NOT routine_match(x.result,m.result)))))
 AND NOT EXISTS(SELECT FROM captures y WHERE y.course_key=x.course_key AND (y.address<>x.address OR y.institution<>x.institution))
 AND NOT EXISTS(SELECT FROM courses c WHERE c.id::text=x.course_key OR c.url=x.address) AS editable
FROM ranked x LEFT JOIN LATERAL (
 SELECT z.*, x.valid AND prior.source=x.source AND prior.address=x.address AND prior.policy=x.policy
   AND prior.result->>'hash'=x.result->>'hash' AND prior.result->'fields'=x.f
   AND z.address=x.address AND z.edition=x.f->>'edition' AND z.start_day=x.f->>'start'
   AND NOT EXISTS(SELECT FROM captures v WHERE v.institution=x.institution AND v.course_key=x.course_key
     AND (v.began,v.job)>(prior.began,prior.job) AND (v.source,v.address,v.policy,v.result->>'hash',v.f)
       IS DISTINCT FROM (x.source,x.address,x.policy,x.result->>'hash',x.f)) AS matches
 FROM routine_draft z JOIN routine_run prior ON prior.job=z.job
 WHERE z.institution=x.institution AND z.course::text=x.course_key ORDER BY z.version DESC LIMIT 1
) d ON true WHERE pos=1;

  -- Solo las decisiones expresas modifican lo publicado. Guardar un borrador no cambia la ficha.
  CREATE VIEW catalogo_privado.service_catalog WITH (security_invoker=true) AS
  WITH evaluated AS (
    SELECT x.job,x.editable,x.source,x.address,x.course_key,x.institution,x.institution_name,x.f,x.result,x.began,
      x.valid AND x.result->>'scope021'=source_scope(s,x.address)
        AND x.f->>'edition' ~ '^[1-9][0-9]{0,18}$'
        AND x.f->>'category' ~ '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$'
        AND NOT EXISTS(SELECT FROM routine_run y WHERE y.station='FG2' AND y.result#>>'{fields,course}'=x.course_key
          AND (y.address<>x.address OR y.source<>x.source)) AS authorized,
      CASE WHEN d.action='publish' AND d.matches THEN x.f||d.patch ELSE x.f END fields,
      CASE WHEN d.action='withdraw' THEN NULL WHEN d.action='publish' AND d.matches THEN d.request
        WHEN d.action IS NULL OR (d.action='publish' AND NOT d.matches) THEN (x.result->>'decision021')::uuid END decision,
      d.action='withdraw' veto,
      CASE WHEN x.f->>'start' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND pg_input_is_valid(x.f->>'start','date')
        THEN ((x.f->>'start')::date+1)::timestamp AT TIME ZONE 'America/Lima' END deadline
    FROM routine_catalog x JOIN routine_source s ON s.id=x.source
    LEFT JOIN LATERAL (
      SELECT z.*,z.changes#>>'{publication,after}' action,
        prior.source=x.source AND prior.address=x.address AND prior.result->>'scope021'=x.result->>'scope021'
        AND prior.result->'fields'=x.f AND prior.result->>'document'=x.result->>'document'
        AND NOT EXISTS(SELECT FROM routine_run w WHERE w.source=x.source AND w.address=x.address AND w.began>prior.began
          AND w.began<x.began AND material_change(prior.result,w.result)) matches
      FROM routine_draft z JOIN routine_run prior ON prior.job=z.job
      WHERE z.institution=x.institution AND z.course::text=x.course_key AND z.changes?'publication'
      ORDER BY z.version DESC LIMIT 1
    ) d ON true
  ), checked AS (
  SELECT e.*,quality_gaps(fields||jsonb_build_object('url',address,'institution_name',institution_name)) missing,
    coalesce(authorized AND decision IS NOT NULL AND deadline>clock_timestamp()
      AND concat_ws(' ',fields->>'name',fields->>'duration',fields->>'mode',fields->>'description_long',
          fields->>'category_name',institution_name) !~* '[@<>]|https?://|www[.]|[+]?[0-9]{9,}'
      AND quality_gaps(fields||jsonb_build_object('url',address,'institution_name',institution_name))='{}'
      AND NOT EXISTS(SELECT FROM pair_event WHERE institution_id=e.institution)
      AND NOT EXISTS(SELECT FROM courses c WHERE c.url=e.address OR c.id::text=e.course_key)
      AND NOT EXISTS(SELECT FROM routine_run r WHERE r.address=e.address AND
        (r.result->>'state'='retired' OR (r.began>e.began AND r.finished IS NOT NULL AND
          (r.result->>'state'='date_changed' OR (r.result->>'status'='200' AND
           (r.station='FG2' AND r.result?'fields' AND NOT r.result?'issue' AND NOT r.result?'links' OR r.station='FG3' AND material_change(e.result,r.result)))))))
    ,false) visible
  FROM evaluated e)
  SELECT c.*,coalesce(c.authorized AND c.editable AND c.veto IS NOT TRUE AND NOT c.visible
    AND c.result->>'state'='review' AND c.missing<>'{}',false) reviewable
  FROM checked c;
  REVOKE ALL ON service_catalog FROM PUBLIC,anon,authenticated,service_role;

  -- Misma proyección de 28 columnas. La clave del alcance 021 no admite el lector temporal.
  definition:=pg_get_functiondef('catalogo_privado.routine_cut(uuid,bytea)'::regprocedure);
  definition:=replace(definition,$old$pin=sha256(convert_to('service-016/'$old$,
    $new$pin=sha256(convert_to((CASE WHEN pin=sha256(convert_to('service-021/'||encode(s.pair_hash,'hex'),'UTF8'))
      THEN 'service-021/' ELSE 'service-016/' END)$new$);
  definition:=replace(definition,'WHERE s.enabled AND s.publish_until',
    $new$WHERE pin=sha256(convert_to('service-016/'||encode(s.pair_hash,'hex'),'UTF8')) AND s.enabled AND s.publish_until$new$);
  definition:=replace(definition,$old$AND NOT EXISTS(SELECT FROM pair_event e WHERE e.institution_id=inst)$old$,
    $new$AND NOT EXISTS(SELECT FROM pair_event e WHERE e.institution_id=inst)
      UNION ALL
      SELECT s.id,c.address,c.fields,c.job,c.result->>'hash',r.finished,c.decision::text,NULL::uuid,NULL::timestamptz,c.deadline
        FROM sources s JOIN service_catalog c ON c.source=s.id JOIN routine_run r ON r.job=c.job
        WHERE c.visible AND pin=sha256(convert_to('service-021/'||encode(s.pair_hash,'hex'),'UTF8'))$new$);
  definition:=replace(definition,$old$'service','016'$old$,$new$'service',CASE WHEN pin=sha256(convert_to('service-021/'||encode(s.pair_hash,'hex'),'UTF8')) THEN '021' ELSE '016' END$new$);
  EXECUTE replace(definition,'((SELECT count(*) FROM routine_run)+1)','((SELECT count(*) FROM routine_run)+(SELECT count(*) FROM routine_draft)+1)');

  -- No hay nuevos GRANT. Solo panel_command puede registrar el rol acreditado.
  ALTER TABLE routine_draft DROP CONSTRAINT routine_draft_actor_role_check,
    ADD CONSTRAINT routine_draft_actor_role_check CHECK(actor_role IN ('admin','user'));
  ALTER POLICY draft_add ON routine_draft WITH CHECK(actor_role='admin' OR
    (actor_role='user' AND current_setting('sm.panel_role',true)='user'
      AND (NOT changes?'publication' OR changes#>>'{publication,after}'='publish')));

  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  -- La cola y la escritura comparten el mismo alcance, bajo bloqueo al guardar.
  definition:=replace(definition,$old$IF business IS DISTINCT FROM 'admin' THEN RAISE insufficient_privilege; END IF;
     PERFORM pg_advisory_xact_lock(28031407);$old$,$new$IF business IS DISTINCT FROM 'admin' AND
       (business='user' AND (NOT delta?'publication' OR delta->>'publication'='publish')) IS NOT TRUE
       THEN RAISE insufficient_privilege; END IF;
     PERFORM pg_advisory_xact_lock(28031407);$new$);
  definition:=replace(definition,$old$AND editable AND version=(args->>'p_version')::int;$old$,$new$AND editable AND version=(args->>'p_version')::int;
     IF business='user' AND NOT EXISTS(SELECT FROM service_catalog z WHERE z.job=item.job AND z.reviewable)
       THEN RAISE insufficient_privilege; END IF;$new$);
  definition:=replace(definition,$old$'analysis',CASE WHEN business='admin' THEN$old$,
    $new$'analysis',CASE WHEN business='admin' OR (business='user' AND EXISTS(SELECT FROM identified)) THEN$new$);
  definition:=replace(definition,$old$'history',(
     SELECT coalesce(jsonb_agg(jsonb_build_object('edition',h.edition$old$,
    $new$'history',CASE WHEN business='user' THEN '[]'::jsonb ELSE (
     SELECT coalesce(jsonb_agg(jsonb_build_object('edition',h.edition$new$);
  definition:=replace(definition,$old$ORDER BY z.version DESC LIMIT 5) h),$old$,$new$ORDER BY z.version DESC LIMIT 5) h) END,$new$);
  definition:=replace(definition,$old$'author',u.author,'reason',u.reason$old$,
    $new$'author',CASE WHEN business='admin' THEN u.author END,'reason',CASE WHEN business='admin' THEN u.reason END$new$);
  definition:=replace(definition,$old$delta-ARRAY['name','mode','duration','description_long']$old$,
    $new$delta-ARRAY['name','mode','duration','description_long','publication']$new$);
  definition:=replace(definition,$old$result:=jsonb_build_object('committed',true,'version',item.version+1);$old$,$new$
     IF delta->>'publication'='publish' AND NOT EXISTS(SELECT FROM service_catalog WHERE job=item.job AND visible)
       THEN RAISE insufficient_privilege; END IF;
     result:=jsonb_build_object('committed',true,'version',item.version+1);$new$);
  definition:=replace(definition,'INSERT INTO routine_draft(request',$new$
     IF delta?'publication' THEN
       IF NOT EXISTS(SELECT FROM service_catalog WHERE job=item.job AND authorized)
         OR delta->>'publication' NOT IN ('withdraw','publish')
         OR (delta->>'publication'='publish' AND quality_gaps(item.f||coalesce(item.patch,'{}')||delta||
           jsonb_build_object('url',item.address,'institution_name',item.institution_name))<>'{}')
       THEN RAISE insufficient_privilege; END IF;
     END IF;
     INSERT INTO routine_draft(request$new$);
  definition:=replace(definition,$old$coalesce(item.patch,'{}')||delta);$old$,$new$coalesce(item.patch,'{}')||(delta-'publication'));$new$);
  definition:=replace(definition,'SELECT r.*, (SELECT m.result',$new$SELECT r.*,pub.authorized,pub.visible,pub.missing,pub.veto, (SELECT m.result$new$);
  definition:=replace(definition,$old$WHERE (src.enabled OR business='admin') AND NOT EXISTS$old$,
    $new$WHERE business='admin' AND NOT EXISTS$new$);
  definition:=replace(definition,$old$FROM routine_catalog r WHERE business='admin'$old$,
    $new$FROM routine_catalog r JOIN service_catalog pub USING(job)
      WHERE (business='admin' OR (business='user' AND pub.reviewable))$new$);
  definition:=replace(definition,$old$CASE WHEN x.result->>'state'='review' THEN$old$,$new$CASE WHEN x.visible THEN 'complete' WHEN x.result->>'state'='review' THEN$new$);
  definition:=replace(definition,$old$CASE WHEN x.result->>'state'='review' OR x.changed$old$,$new$CASE WHEN x.visible THEN 'published' WHEN x.veto THEN 'draft' WHEN x.result->>'state'='review' OR x.changed$new$);
  definition:=replace(definition,$old$'private',locked$old$,$new$'private',locked AND NOT x.visible$new$);
  definition:=replace(definition,$old$'gaps',x.result->'gaps'$old$,$new$'gaps',CASE WHEN x.visible THEN '[]'::jsonb ELSE x.result->'gaps' END$new$);
  definition:=replace(definition,$old$WHEN x.veto THEN 'draft'$old$,
    $new$WHEN x.veto THEN 'draft' WHEN x.authorized AND monitor='hold' AND NOT x.visible THEN 'pending_review'$new$);
  definition:=replace(definition,$old$'automatic',x.result?'approval'$old$,$new$'automatic',x.result?'approval' OR (x.visible AND x.result?'decision021')$new$);
  EXECUTE replace(definition,$old$'job',u.job,'course'$old$,$new$'job',u.job,'reviewer',business='user','service',coalesce(u.authorized,false),'visible',u.visible,'course'$new$);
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
    AS SELECT '20270101190021'::text AS version;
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
  IF actual IS DISTINCT FROM 'b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea' THEN RAISE EXCEPTION 'Inventario 021 %',actual; END IF;
END
$certificacion$;
