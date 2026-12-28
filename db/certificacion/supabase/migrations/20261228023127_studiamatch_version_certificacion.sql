DO $certificacion$
BEGIN
  -- Una sentencia atómica. El escritor nativo conserva el control de la transacción y el historial.
  SET LOCAL search_path = pg_catalog;
  SET LOCAL lock_timeout = '2s';
  IF current_setting('server_version_num')::int / 10000 <> 17
     OR to_regclass('public.studiamatch_version_certificacion') IS NOT NULL
     OR to_regprocedure('public.admin_signed_rpc(text,jsonb,text)') IS NULL
     OR to_regprocedure('admin_privado.hmac_sha256(bytea,bytea)') IS NULL
     OR (SELECT count(*) FROM pg_class c
          WHERE c.relkind='r' AND c.relrowsecurity AND c.relforcerowsecurity AND
            ((c.relnamespace='catalogo_privado'::regnamespace AND c.relowner='sm_catalog_owner'::regrole
              AND c.relname IN ('courses','institutions','categories')) OR
             (c.relnamespace='admin_privado'::regnamespace AND c.relowner='sm_admin_reader'::regrole
              AND c.relname IN ('memberships','signing_keys','used_nonces')))) <> 6
     OR (SELECT count(*) FROM pg_class c JOIN (VALUES
         ('categories','60596c16559977e31c26096b7f8a6105f0d8436e75b5be3ff90e8da3257f25f0'),
         ('institutions','e3fa417180ceded93731c572de3a0fb72d67d8b16d5edb991941c754b8c702b9'),
         ('courses_public_effective','e3791a350459452cf763f5d50f6a5698fe38166934df4fdcdc31c58eef3b7ec6')
        ) AS expected(view_name,pin) ON c.relname=expected.view_name
        WHERE c.relnamespace='public'::regnamespace AND c.relkind='v'
          AND c.relowner='sm_catalog_owner'::regrole
          AND c.reloptions @> ARRAY['security_invoker=true','security_barrier=true']
          AND encode(sha256(convert_to(pg_get_viewdef(c.oid,false),'UTF8')),'hex')=expected.pin) <> 3
  THEN RAISE EXCEPTION 'Esquema de certificación incompatible'; END IF;

  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  IF (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
        encode(sha256(convert_to(statements[1],'UTF8')),'hex') ORDER BY version)
      FROM supabase_migrations.schema_migrations) IS DISTINCT FROM ARRAY[
        '20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23',
        '20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f',
        '20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941'
      ] THEN RAISE EXCEPTION 'Historial previo incompatible'; END IF;

  CREATE VIEW public.studiamatch_version_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261228023127'::text AS version;
  REVOKE ALL ON public.studiamatch_version_certificacion FROM PUBLIC, anon, authenticated, service_role;
  GRANT SELECT ON public.studiamatch_version_certificacion TO anon;
  IF NOT has_schema_privilege('anon','public','USAGE')
     OR NOT has_table_privilege('anon','public.studiamatch_version_certificacion','SELECT')
     OR EXISTS (SELECT FROM pg_class c, LATERAL aclexplode(c.relacl) a
        WHERE c.oid='public.studiamatch_version_certificacion'::regclass AND a.grantee<>c.relowner
          AND (a.grantee<>'anon'::regrole OR a.privilege_type<>'SELECT' OR a.is_grantable))
     OR EXISTS (SELECT FROM pg_roles r
        WHERE r.rolname IN ('anon','authenticated','service_role','authenticator','supabase_realtime_admin','supabase_storage_admin')
          AND (has_table_privilege(r.oid,'public.studiamatch_version_certificacion','SELECT')
                 IS DISTINCT FROM (r.rolname='anon')
            OR has_table_privilege(r.oid,'public.studiamatch_version_certificacion',
                  'SELECT WITH GRANT OPTION,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')))
  THEN RAISE EXCEPTION 'Acceso a versión incompatible'; END IF;
END
$certificacion$;
