DO $certificacion$
DECLARE
  original pg_auth_members[];
  owner_id oid := 'sm_catalog_owner'::regrole;
  marker oid := 'public.studiamatch_version_certificacion'::regclass;
  original_acl aclitem[];
BEGIN
  SET LOCAL search_path = pg_catalog;
  SET LOCAL lock_timeout = '2s';
  IF current_setting('server_version_num')::int / 10000 <> 17
     OR current_user<>'postgres' OR session_user<>current_user OR current_setting('role')<>'none'
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole)
     OR pg_has_role(owner_id,'SET') OR pg_has_role(owner_id,'USAGE')
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
                     AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR (SELECT count(*) FROM pg_auth_members WHERE roleid=owner_id OR member=owner_id)<>1
     OR NOT EXISTS (SELECT FROM pg_class WHERE oid=marker AND relkind='v' AND relowner='postgres'::regrole
          AND reloptions @> ARRAY['security_invoker=true','security_barrier=true']
          AND pg_get_viewdef(oid,false)=' SELECT ''20261228023127''::text AS version;')
     OR NOT has_table_privilege('anon',marker,'SELECT')
     OR EXISTS (SELECT FROM catalogo_privado.courses)
     OR EXISTS (SELECT FROM catalogo_privado.institutions)
     OR EXISTS (SELECT FROM catalogo_privado.categories)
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
        CASE WHEN version='20261228023127' AND octet_length(statements[1])=3838 AND
          encode(sha256(convert_to(statements[1],'UTF8')),'hex')='c4143a8046dae23a5eda134ff438b3de0458dfc5ed30ca747670700121444c55'
          THEN encode(sha256(convert_to(statements[1]||E';\n','UTF8')),'hex')
          ELSE encode(sha256(convert_to(statements[1],'UTF8')),'hex') END ORDER BY version)
      FROM supabase_migrations.schema_migrations) IS DISTINCT FROM ARRAY[
        '20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23',
        '20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f',
        '20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941',
        '20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab'
      ] THEN RAISE EXCEPTION 'Historial previo incompatible'; END IF;

  SELECT relacl INTO original_acl FROM pg_class WHERE oid=marker;
  SELECT array_agg(m ORDER BY oid) INTO original FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  -- El estado se impone localmente. No se importa ningún indicador de actividad.
  ALTER TABLE catalogo_privado.institutions
    ADD COLUMN website_url text NOT NULL,
    ADD COLUMN official_website text CHECK (official_website IS NULL),
    ADD COLUMN type varchar NOT NULL,
    ADD COLUMN region text,
    ADD COLUMN is_active boolean NOT NULL DEFAULT false CHECK (NOT is_active),
    ADD CHECK (slug <> 'h3req1-test-fixture-20261026');
  CREATE TABLE catalogo_privado.institution_profiles (
    institution_id uuid PRIMARY KEY REFERENCES catalogo_privado.institutions(id),
    site_type text NOT NULL,
    discovery_mode text NOT NULL,
    seed_urls jsonb NOT NULL CHECK (jsonb_typeof(seed_urls)='array'),
    exclusion_patterns jsonb CHECK (jsonb_typeof(exclusion_patterns) IN ('array','object')),
    catalog_url_patterns jsonb CHECK (jsonb_typeof(catalog_url_patterns)='array'),
    catalog_link_selector text,
    catalog_max_pages int4 NOT NULL,
    catalog_scroll_iterations int4 NOT NULL,
    popup_close_selectors jsonb CHECK (jsonb_typeof(popup_close_selectors)='array'),
    detail_wait_ms int4 NOT NULL,
    section_keywords jsonb CHECK (jsonb_typeof(section_keywords)='object'),
    field_defaults jsonb CHECK (jsonb_typeof(field_defaults)='object'),
    section_mode_map jsonb CHECK (jsonb_typeof(section_mode_map)='object'),
    section_course_type_map jsonb CHECK (jsonb_typeof(section_course_type_map)='object'),
    title_prefix_removals jsonb CHECK (jsonb_typeof(title_prefix_removals)='array'),
    title_split_separators jsonb CHECK (jsonb_typeof(title_split_separators)='array'),
    price_regex text,
    duration_regex text,
    max_courses_per_run int4 NOT NULL,
    allowed_url_patterns jsonb CHECK (jsonb_typeof(allowed_url_patterns)='array'),
    max_consecutive_errors int4 NOT NULL,
    noise_patterns jsonb CHECK (jsonb_typeof(noise_patterns)='array'),
    field_selectors jsonb CHECK (jsonb_typeof(field_selectors)='object'),
    label_selectors jsonb CHECK (jsonb_typeof(label_selectors)='object'),
    url_type_rules jsonb CHECK (jsonb_typeof(url_type_rules)='array'),
    extraction_transforms jsonb CHECK (jsonb_typeof(extraction_transforms)='object'),
    extraction_confidence jsonb CHECK (jsonb_typeof(extraction_confidence)='object'),
    is_active boolean NOT NULL DEFAULT false CHECK (NOT is_active)
  );
  ALTER TABLE catalogo_privado.institution_profiles ENABLE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.institution_profiles FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON catalogo_privado.institution_profiles FROM PUBLIC, anon, authenticated, service_role;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM original
     OR EXISTS (SELECT FROM pg_class c, LATERAL aclexplode(c.relacl) a
         WHERE c.relnamespace='catalogo_privado'::regnamespace AND a.grantee<>owner_id)
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;
  IF EXISTS (SELECT FROM pg_class t CROSS JOIN pg_roles r
        WHERE t.relnamespace='catalogo_privado'::regnamespace AND t.relkind='r'
          AND r.rolname IN ('anon','authenticated','service_role','authenticator','supabase_storage_admin','supabase_realtime_admin')
          AND (has_schema_privilege(r.oid,t.relnamespace,'USAGE,CREATE')
            OR has_table_privilege(r.oid,t.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')))
  THEN RAISE EXCEPTION 'Exposición de catálogo'; END IF;
  CREATE OR REPLACE VIEW public.studiamatch_version_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261228031406'::text AS version;
  IF NOT EXISTS (SELECT FROM pg_class WHERE oid=marker AND relacl IS NOT DISTINCT FROM original_acl
      AND reloptions @> ARRAY['security_invoker=true','security_barrier=true'])
  THEN RAISE EXCEPTION 'Deriva del recibo'; END IF;
END
$certificacion$;
