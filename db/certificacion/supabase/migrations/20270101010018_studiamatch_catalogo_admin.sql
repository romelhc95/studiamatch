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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='c57bbd548a38f4d5ed29fd103b2f198416517e0fd9fa25541763f61bd109d402' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941','20261230033611','20261230053014','20261230093015','20261230150016','20261231010017')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07', '20261230033611:studiamatch_ordenes:1:52b77ba5ee77a58502ab78694f44ffe86201b52f6a737fcb57dd51183b304855', '20261230053014:studiamatch_piloto_nocturno:1:fa4df6dfe58105d785572136b1242639ef83c9d0fa39541eaedc15c1d84e3e69', '20261230093015:studiamatch_visibilidad:1:a22d96e9915654e7f065e687f083e42fca4f1b5d835ee0bf8feffac38abb9b51', '20261230150016:studiamatch_inspeccion:1:5fbd4dcb66be1f6bcf44ad59b0fbd7de58b448c4edb749c4cfe6486e5b4826c9', '20261231010017:studiamatch_fuentes:1:aec1f1ba77e2e7706179825cc2a9a7d5e7d9a2b6c751f3ffaffbb479f8ef1273']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727')
) IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 017 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  PERFORM pg_advisory_xact_lock(28031407);
  GRANT sm_admin_reader,sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT CREATE ON SCHEMA public TO sm_admin_reader,sm_catalog_owner;
  SET LOCAL ROLE sm_admin_reader;
  EXECUTE replace(pg_get_functiondef('public.sm_release(text,text)'::regprocedure),'20261231010017','20270101010018');
  SET LOCAL ROLE sm_catalog_owner;
  FOREACH fn IN ARRAY ARRAY['public.sm_routine(text,text)'::regprocedure,'public.sm_night(text,text)'::regprocedure,
    'catalogo_privado.inspect_cut(text,text,text)'::regprocedure] LOOP
    EXECUTE replace(pg_get_functiondef(fn),'20261231010017','20270101010018');
  END LOOP;

  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
CREATE TABLE catalogo_privado.routine_draft (
 request uuid PRIMARY KEY, job uuid NOT NULL REFERENCES routine_run(job),
 institution uuid NOT NULL REFERENCES institutions(id), course uuid NOT NULL, address text NOT NULL,
 edition text NOT NULL, start_day text NOT NULL, version integer NOT NULL CHECK(version>0),
 actor bytea NOT NULL, author text NOT NULL, actor_role text NOT NULL CHECK(actor_role='admin'),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), reason text NOT NULL,
 changes jsonb NOT NULL, patch jsonb NOT NULL, UNIQUE(institution,course,version)
);
ALTER TABLE routine_draft ENABLE ROW LEVEL SECURITY;
ALTER TABLE routine_draft FORCE ROW LEVEL SECURITY;
REVOKE ALL ON routine_draft FROM PUBLIC,anon,authenticated,service_role;
CREATE POLICY draft_read ON routine_draft FOR SELECT TO sm_catalog_owner USING(true);
CREATE POLICY draft_add ON routine_draft FOR INSERT TO sm_catalog_owner WITH CHECK(actor_role='admin');
CREATE VIEW catalogo_privado.routine_catalog WITH (security_invoker=true) AS
WITH captures AS (
 SELECT src.institution,i.name institution_name,i.slug institution_slug,r.source,r.address,r.policy,r.result,r.began,r.job,
   r.result->'fields' f,r.result#>>'{fields,course}' course_key,
   r.policy=sha256(convert_to(to_jsonb(src)::text,'UTF8')) AND src.enabled AND src.until_at>clock_timestamp()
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
   (m.result->>'state'='retired' OR m.began>x.began AND (m.station='FG2' OR m.station='FG3' AND
   (m.result->>'state' IS DISTINCT FROM 'current' OR m.result->>'hash' IS DISTINCT FROM x.result->>'hash'))))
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
REVOKE ALL ON routine_catalog FROM PUBLIC,anon,authenticated,service_role;
DECLARE def text:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
 anchor text:=$a$'issues',(SELECT coalesce(jsonb_agg(jsonb_build_object($a$;
BEGIN
 IF position('WITH queue AS (' in def)=0 OR position('), filtered AS (' in def)=0 OR position(anchor in def)=0 OR position('IF op=''identity'' THEN' in def)=0 THEN RAISE EXCEPTION 'Panel incompatible'; END IF;
 def:=replace(def,'IF op=''identity'' THEN',$body$
 IF op='admin_update_course' AND args->'p_manual_overrides'?'capture' THEN
   DECLARE item routine_catalog; delta jsonb:=(args->'p_manual_overrides')-'capture'; why text:=btrim(args->>'p_reason');
   BEGIN
     IF business IS DISTINCT FROM 'admin' THEN RAISE insufficient_privilege; END IF;
     PERFORM pg_advisory_xact_lock(28031407);
     SELECT * INTO STRICT item FROM routine_catalog WHERE job=(args#>>'{p_manual_overrides,capture}')::uuid
        AND course_key=cid::text AND editable AND version=(args->>'p_version')::int;
     IF (length(why) BETWEEN 8 AND 500 AND why ~ '[^[:space:]]' AND jsonb_typeof(delta)='object'
       AND delta<> '{}' AND delta-ARRAY['name','mode','duration','description_long']='{}'
       AND NOT EXISTS(SELECT FROM jsonb_each(delta) j WHERE jsonb_typeof(j.value)<>'string'
         OR length(btrim(delta->>j.key)) NOT BETWEEN 1 AND (CASE WHEN j.key='description_long' THEN 10000 ELSE 500 END) OR delta->>j.key ~ '[@[:cntrl:]<>]'
         OR delta->>j.key IS NOT DISTINCT FROM coalesce(item.patch->>j.key,item.f->>j.key))) IS NOT TRUE
       THEN RAISE EXCEPTION 'Revisar campos y motivo'; END IF;
     INSERT INTO routine_draft(request,job,institution,course,address,edition,start_day,version,actor,author,actor_role,reason,changes,patch)
     VALUES(request,item.job,item.institution,cid,item.address,item.f->>'edition',item.f->>'start',item.version+1,
       who,member_label(who),business,why,
       (SELECT jsonb_object_agg(k,jsonb_build_object('before',coalesce(item.patch->k,item.f->k),'after',delta->k))
        FROM jsonb_object_keys(delta) k),coalesce(item.patch,'{}')||delta);
     result:=jsonb_build_object('committed',true,'version',item.version+1);
   END;
 ELSIF op='identity' THEN$body$);
 def:=replace(def,'WITH queue AS (',$union$WITH legacy AS ($union$);
 def:=replace(def,'), filtered AS (',$union$), identified AS (
   SELECT r.*, (SELECT m.result->>'state' FROM routine_run m WHERE m.station='FG3' AND m.source=r.source
     AND m.address=r.address AND m.finished IS NOT NULL AND (m.began>=r.began OR m.result->>'state'='retired')
     ORDER BY (m.result->>'state'='retired') DESC,m.began DESC,m.job DESC LIMIT 1) monitor
   FROM routine_catalog r WHERE business='admin'
   AND NOT EXISTS(SELECT FROM legacy l JOIN courses c ON c.id=l.course_id WHERE c.id::text=r.course_key OR c.url=r.address)
 ), queue AS (
   SELECT l.*,NULL::jsonb capture FROM legacy l
   UNION ALL
   SELECT job,coalesce(nullif(btrim(coalesce(x.patch->>'name',x.f->>'name')),''),'Nombre por revisar'),
     institution_name,institution_slug,
     CASE WHEN x.result->>'state'='review' THEN 'pending' ELSE 'complete' END,
     CASE WHEN x.result->>'state'='review' OR x.changed OR monitor='date_changed' THEN 'pending_review'
          WHEN x.result?'approval' AND monitor='current' AND NOT locked THEN 'published' ELSE 'draft' END,
     greatest(began,recorded_at),jsonb_build_object('source',address,'readings',readings,'monitor',monitor,
       'changed',x.changed,'gaps',x.result->'gaps','editable',coalesce(editable,false),'private',locked,'automatic',x.result?'approval')
   FROM (SELECT r.*,coalesce(origin_row.publish_until IS NULL OR origin_row.publish_until<=clock_timestamp() OR NOT origin_row.enabled OR origin_row.until_at<=clock_timestamp() OR NOT EXISTS(SELECT FROM jsonb_array_elements(routine_cut(origin_row.institution,sha256(convert_to('service-016/'||encode(origin_row.pair_hash,'hex'),'UTF8')))->'rows') entry WHERE entry#>>'{projection,0,id}'=r.course_key AND entry#>>'{projection,0,url}'=r.address),true) locked
         FROM identified r JOIN routine_source origin_row ON origin_row.id=r.source) x
 ), filtered AS ($union$);
 def:=replace(def,'FROM institutions WHERE is_active),','FROM institutions WHERE is_active OR slug IN (SELECT institution_slug FROM identified)),');
 def:=replace(def,'WHERE src.enabled AND w.result', 'WHERE (src.enabled OR business=''admin'') AND NOT EXISTS(SELECT FROM identified t WHERE t.job=w.job) AND w.result');
 def:=replace(def,'''total'',count(*)','''total'',count(*),''readings'',coalesce(sum((capture->>''readings'')::bigint),0)');
 EXECUTE replace(def,anchor,$facets$
'analysis',CASE WHEN business='admin' THEN (
 SELECT coalesce(jsonb_agg(jsonb_build_object('job',u.job,'course',u.course_key,'version',u.version,'editable',coalesce(u.editable,false),
   'changed',u.changed,'history',(
     SELECT coalesce(jsonb_agg(jsonb_build_object('edition',h.edition,'start',h.start_day,'version',h.version,'date',h.recorded_at,'author',h.author,'role',h.actor_role,
       'reason',h.reason,'source',h.address,'changes',h.changes) ORDER BY h.version DESC),'[]')
     FROM (SELECT * FROM routine_draft z WHERE z.institution=u.institution AND z.course::text=u.course_key
       AND (args->>'before' IS NULL OR z.version<(args->>'before')::int)
       ORDER BY z.version DESC LIMIT 5) h),
   'fields',jsonb_build_object('name',coalesce(u.patch->>'name',u.f->>'name'),'mode',coalesce(u.patch->>'mode',u.f->>'mode'),
   'duration',coalesce(u.patch->>'duration',u.f->>'duration'),'description_long',coalesce(u.patch->>'description_long',u.f->>'description_long')),
   'price_pen',u.f->'price_pen','price_status',u.f->>'price_status','start',u.f->>'start','category',u.f->>'category_name','author',u.author,'reason',u.reason,
   'institution',institution_name,'source',address)),'[]')
 FROM identified u WHERE u.job::text=args->>'capture') END,
'readings',(SELECT coalesce(sum((capture->>'readings')::bigint),0) FROM filtered),
$facets$||anchor);
END;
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
    AS SELECT '20270101010018'::text AS version;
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
  IF actual IS DISTINCT FROM '45714305b60fb707441b4b52b1388ad51474e6b6066391d562f9992c13511a31' THEN RAISE EXCEPTION 'Inventario 018 %',actual; END IF;
END
$certificacion$;
