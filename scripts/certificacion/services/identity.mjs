// Contrato interno de la transacción 007. Sin transporte ni entradas de red.
export const grants={
  enrol:['enrol(text,jsonb)'],
  panel:['panel_command(text,text)'],
  site:['live_edition(uuid)','contact(text,jsonb)','edition_cut(uuid,bytea)'],
  flow:['pair_context(uuid)','authorized_job(jsonb)','engine_for(uuid)','run_station(jsonb)'],
  approve:['admit_station(jsonb)','approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamp with time zone)'],
};
// pg_stat_ssl solo muestra el estado al login de la conexión antes de SET ROLE.
export const connection=`SELECT session_user=$1 AND current_user=session_user AS login,
 pg_catalog.current_database() AS db, EXISTS(SELECT FROM pg_catalog.pg_stat_ssl
 WHERE pid=pg_catalog.pg_backend_pid() AND ssl) AS tls`;
export const identity=`SELECT session_user=$1 AND current_user=$2
 AND current_setting('server_version_num')::int/10000=17
 AND (SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',current_setting('cluster_name'),
   current_database(),c.oid::text),'UTF8')),'hex') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='admin_privado' AND c.relname='signing_keys' AND c.relkind='r')=$3
 AND (SELECT trim(pg_get_viewdef(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='public' AND c.relname='studiamatch_version_certificacion' AND c.relkind='v')
   ='SELECT ''20261228144341''::text AS version;'
 AND (SELECT count(*)=1 AND bool_and(m.grantor='postgres'::regrole AND m.roleid=g.oid
    AND (u.rolvaliduntil IS NULL OR u.rolvaliduntil>clock_timestamp())
    AND m.set_option AND NOT m.inherit_option AND NOT m.admin_option AND u.rolcanlogin AND NOT g.rolcanlogin
    AND NOT (u.rolinherit OR u.rolsuper OR u.rolcreaterole OR u.rolcreatedb OR u.rolreplication OR u.rolbypassrls
      OR g.rolinherit OR g.rolsuper OR g.rolcreaterole OR g.rolcreatedb OR g.rolreplication OR g.rolbypassrls)
    AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=g.oid)
      AND (SELECT count(*)=1 AND bool_and(a.grantor=10 AND a.member='postgres'::regrole
        AND a.admin_option AND NOT a.inherit_option AND NOT a.set_option)
        FROM pg_auth_members a WHERE a.roleid=u.oid))
    FROM pg_roles u JOIN pg_auth_members m ON u.oid=m.member JOIN pg_roles g ON g.rolname=current_user
    WHERE u.rolname=session_user)
 AND has_schema_privilege(current_user,'catalogo_privado','USAGE')
 AND NOT has_schema_privilege(current_user,'catalogo_privado','CREATE')
 AND NOT has_schema_privilege(current_user,'admin_privado','USAGE,CREATE')
 AND (SELECT bool_and(has_function_privilege(current_user,('catalogo_privado.'||fn)::regprocedure,'EXECUTE')
      AND NOT has_function_privilege(session_user,('catalogo_privado.'||fn)::regprocedure,'EXECUTE'))
   FROM unnest($4::text[]) fn)
 AND NOT EXISTS(SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname IN ('catalogo_privado','admin_privado') AND c.relkind='r' AND
      (has_any_column_privilege(current_user,c.oid,'SELECT,INSERT,UPDATE,REFERENCES') OR
       has_any_column_privilege(session_user,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')))
 AS ok`;
