-- Solo después de 001 R4. Confirmar externamente el proyecto y la ventana sin escritores.
-- Las proyecciones permanecen vacías hasta contar con otro contrato editorial.
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';

DO $adjust$
DECLARE
  owner_id oid := 'sm_catalog_owner'::regrole;
  memberships pg_auth_members[];
  public_acl aclitem[];
  database_acl aclitem[];
  api record;
  obj record;
  priv text;
  allowed boolean;
  matches boolean;
  original boolean;
  corrected boolean;
  initial_objects jsonb;
  objects_now jsonb;
  initial_rules jsonb;
  rules_now jsonb;
  -- OID, dueño, permisos y contrato completo de columnas deben sobrevivir al reemplazo.
  identity_check CURSOR FOR
    SELECT jsonb_agg(jsonb_build_array(c.oid,c.reltype,c.relnamespace,c.relname,c.relkind,c.relowner,c.relacl,
             c.relrowsecurity,c.relforcerowsecurity,
             (SELECT jsonb_agg(jsonb_build_array(a.attnum,a.attname,a.atttypid,a.atttypmod,a.attcollation,
                       a.attnotnull,a.attisdropped,a.attacl) ORDER BY a.attnum)
              FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0)) ORDER BY c.oid),
           jsonb_agg(jsonb_build_array(c.oid,c.reloptions,
             (SELECT jsonb_agg(jsonb_build_array(w.oid,w.xmin,w.ev_enabled,w.ev_action::text) ORDER BY w.oid)
              FROM pg_rewrite w WHERE w.ev_class=c.oid)) ORDER BY c.oid)
    FROM pg_class c WHERE c.relnamespace IN ('public'::regnamespace,'catalogo_privado'::regnamespace)
      AND c.relkind IN ('r','v');
  platform_matrix CURSOR FOR
    WITH targets AS (
      SELECT oid,rolname FROM pg_roles
      WHERE rolname IN ('anon','authenticated','service_role','authenticator')
    ), expected_roles(name,can_login,can_create) AS (
      VALUES ('authenticator',true,false), ('supabase_realtime_admin',false,false),
             ('supabase_storage_admin',true,true)
    ), expected_links AS (
      SELECT t.oid AS roleid, r.oid AS member, 'supabase_admin'::regrole::oid AS grantor,
             r.rolname='postgres' AS admin_option, r.rolname='postgres' AS inherit_option,
             true AS set_option
      FROM targets t CROSS JOIN pg_roles r
      WHERE r.rolname='postgres'
         OR (t.rolname='authenticator' AND r.rolname='supabase_storage_admin')
         OR (t.rolname<>'authenticator' AND r.rolname IN ('authenticator','supabase_realtime_admin'))
    ), actual_links AS (
      SELECT roleid,member,grantor,admin_option,inherit_option,set_option
      FROM pg_auth_members WHERE roleid IN (SELECT oid FROM targets)
         OR roleid IN ('supabase_realtime_admin'::regrole,'supabase_storage_admin'::regrole)
    ), effective AS (
      -- La única ruta adicional es storage → authenticator → cada uno de los tres roles API.
      SELECT member,roleid FROM expected_links
      UNION ALL
      SELECT 'supabase_storage_admin'::regrole::oid,oid FROM targets WHERE rolname<>'authenticator'
    )
    SELECT (SELECT count(*) FROM expected_links)=11
       AND (SELECT count(*) FROM expected_roles e JOIN pg_roles r ON r.rolname=e.name
            WHERE r.rolcanlogin=e.can_login AND r.rolcreaterole=e.can_create
              AND NOT r.rolsuper AND NOT r.rolbypassrls AND NOT r.rolinherit
              AND NOT r.rolcreatedb AND NOT r.rolreplication
              AND NOT pg_has_role(r.oid,'postgres','MEMBER'))=3
       AND NOT EXISTS (
         (TABLE expected_links EXCEPT ALL TABLE actual_links)
         UNION ALL (TABLE actual_links EXCEPT ALL TABLE expected_links)
       )
       AND NOT EXISTS (
         SELECT FROM targets t CROSS JOIN pg_roles r
         LEFT JOIN effective e ON e.member=r.oid AND e.roleid=t.oid
         WHERE NOT r.rolsuper AND r.oid<>t.oid
           AND (pg_has_role(r.oid,t.oid,'MEMBER') IS DISTINCT FROM (e.member IS NOT NULL)
             OR pg_has_role(r.oid,t.oid,'SET') IS DISTINCT FROM (e.member IS NOT NULL)
             OR pg_has_role(r.oid,t.oid,'USAGE') IS DISTINCT FROM (r.rolname='postgres')
             OR pg_has_role(r.oid,t.oid,'MEMBER WITH ADMIN OPTION') IS DISTINCT FROM (r.rolname='postgres'))
       );
BEGIN
  IF current_setting('server_version_num')::integer / 10000 <> 17
     OR session_user <> 'postgres' OR current_user <> session_user
     OR current_setting('role') <> 'none' OR current_setting('createrole_self_grant') <> ''
     OR NOT EXISTS (SELECT FROM pg_roles r JOIN pg_database d ON d.datdba=r.oid
                    WHERE r.rolname=current_user AND NOT r.rolsuper AND r.rolcreaterole
                      AND r.rolbypassrls AND d.datname=current_database())
     OR NOT EXISTS (SELECT FROM pg_namespace WHERE nspname='public'
                    AND nspowner='pg_database_owner'::regrole)
     OR NOT EXISTS (SELECT FROM pg_class WHERE oid='supabase_migrations.schema_migrations'::regclass
                    AND relkind='r')
     OR NOT EXISTS (SELECT FROM supabase_migrations.schema_migrations
          WHERE version='20261227182233' AND name='studiamatch_catalogo_inicial'
            AND cardinality(statements)=1
            AND encode(sha256(convert_to(statements[1],'UTF8')),'hex')=
                '499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23')
  THEN RAISE EXCEPTION 'Identidad o antecedente de 001 R4 incompatible'; END IF;

  SELECT nspacl INTO public_acl FROM pg_namespace WHERE nspname='public';
  SELECT datacl INTO database_acl FROM pg_database WHERE datname=current_database();
  SELECT array_agg(m ORDER BY m.oid) INTO memberships FROM pg_auth_members m;

  FOR phase IN 0..1 LOOP
    -- Condiciones de cierre de 001 antes y después.
    IF current_user <> 'postgres' OR session_user <> current_user OR current_setting('role') <> 'none'
       OR (SELECT nspacl FROM pg_namespace WHERE nspname='public') IS DISTINCT FROM public_acl
       OR (SELECT datacl FROM pg_database WHERE datname=current_database()) IS DISTINCT FROM database_acl
       OR (SELECT array_agg(m ORDER BY m.oid) FROM pg_auth_members m)
          IS DISTINCT FROM memberships
       OR (SELECT count(*) FROM pg_auth_members WHERE roleid=owner_id) <> 1
       OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
                      AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
       OR NOT EXISTS (SELECT FROM pg_roles WHERE oid=owner_id AND rolname='sm_catalog_owner'
            AND NOT rolcanlogin AND NOT rolinherit AND NOT rolsuper AND NOT rolcreatedb
            AND NOT rolcreaterole AND NOT rolreplication AND NOT rolbypassrls)
       OR has_database_privilege(owner_id,current_database(),'CREATE')
       OR has_schema_privilege(owner_id,'public','CREATE,USAGE WITH GRANT OPTION')
       OR pg_has_role('postgres',owner_id,'SET') OR pg_has_role('postgres',owner_id,'USAGE')
       OR NOT pg_has_role('postgres',owner_id,'MEMBER WITH ADMIN OPTION')
       OR NOT EXISTS (SELECT FROM pg_namespace WHERE nspname='catalogo_privado' AND nspowner=owner_id)
       OR EXISTS (SELECT FROM pg_class WHERE relnamespace IN ('public'::regnamespace,'catalogo_privado'::regnamespace)
                  AND relkind IN ('r','v','i') AND relowner<>owner_id)
       OR EXISTS (SELECT FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid
                  WHERE c.relnamespace='catalogo_privado'::regnamespace) THEN
      RAISE EXCEPTION 'Deriva de propietario, membresías o ACL base';
    END IF;

    -- Volver a evaluar la matriz desde el administrador original.
    OPEN platform_matrix;
    FETCH platform_matrix INTO matches;
    CLOSE platform_matrix;
    IF matches IS NOT TRUE OR EXISTS (
      SELECT FROM pg_roles r
      WHERE NOT r.rolsuper AND r.oid<>owner_id AND r.rolname<>'postgres'
        AND (pg_has_role(r.oid,owner_id,'MEMBER') OR pg_has_role(r.oid,owner_id,'USAGE')
             OR pg_has_role(r.oid,owner_id,'SET') OR pg_has_role(r.oid,owner_id,'MEMBER WITH ADMIN OPTION'))
    ) THEN
      RAISE EXCEPTION 'Acceso indirecto incompatible';
    END IF;

    IF EXISTS (
      SELECT FROM pg_class c, LATERAL aclexplode(c.relacl) a
      WHERE c.relnamespace IN ('public'::regnamespace,'catalogo_privado'::regnamespace)
        AND c.relkind IN ('r','v') AND a.grantee <> c.relowner
        AND NOT (c.relkind='v' AND c.relnamespace='public'::regnamespace
                 AND a.grantee='anon'::regrole AND a.privilege_type='SELECT' AND NOT a.is_grantable)
    ) OR EXISTS (
      SELECT FROM pg_namespace n, LATERAL aclexplode(n.nspacl) a
      WHERE n.nspname='catalogo_privado' AND a.grantee<>n.nspowner
    ) OR EXISTS (
      SELECT FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
      WHERE c.relnamespace IN ('public'::regnamespace,'catalogo_privado'::regnamespace)
        AND c.relkind IN ('r','v') AND a.attacl IS NOT NULL
    ) THEN
      RAISE EXCEPTION 'Privilegios de catálogo incompatibles';
    END IF;

    -- Evaluar el resultado efectivo al final, incluidos privilegios heredados y delegables.
    IF (SELECT count(*) FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')) <> 3
       OR (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='v') <> 3
       OR (SELECT count(*) FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace
            AND relkind='r' AND relrowsecurity AND relforcerowsecurity) <> 3 THEN
      RAISE EXCEPTION 'Superficie de catálogo incompleta';
    END IF;
    FOR api IN SELECT oid,rolname,rolsuper FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role') LOOP
      IF api.rolsuper OR pg_has_role(api.oid,owner_id,'MEMBER')
         OR pg_has_role(api.oid,'pg_read_all_data','MEMBER')
         OR pg_has_role(api.oid,'pg_write_all_data','MEMBER')
         OR (api.rolname<>'anon' AND pg_has_role(api.oid,'anon','MEMBER'))
         OR has_schema_privilege(api.oid,'catalogo_privado','USAGE,CREATE')
         OR has_schema_privilege(api.oid,'public','CREATE,USAGE WITH GRANT OPTION')
         OR (api.rolname='anon' AND NOT has_schema_privilege(api.oid,'public','USAGE')) THEN
        RAISE EXCEPTION 'Alcance efectivo de esquema incompatible';
      END IF;
      FOR obj IN SELECT oid,relkind FROM pg_class
        WHERE relnamespace IN ('public'::regnamespace,'catalogo_privado'::regnamespace)
          AND relkind IN ('r','v') LOOP
        FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'] LOOP
          allowed := api.rolname='anon' AND obj.relkind='v' AND priv='SELECT';
          IF has_table_privilege(api.oid,obj.oid,priv) IS DISTINCT FROM allowed
             OR has_table_privilege(api.oid,obj.oid,priv||' WITH GRANT OPTION') IS DISTINCT FROM false THEN
            RAISE EXCEPTION 'Acceso efectivo o delegación de catálogo incompatible';
          END IF;
        END LOOP;
      END LOOP;
    END LOOP;
    IF EXISTS (SELECT FROM pg_auth_members WHERE member=owner_id)
       OR EXISTS (SELECT FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
                  AND (rolcanlogin OR rolcreaterole OR pg_has_role(oid,'postgres','MEMBER')))
       OR EXISTS (SELECT FROM pg_class c WHERE c.relnamespace='public'::regnamespace AND c.relkind='v'
           AND (c.relhastriggers OR EXISTS (SELECT FROM pg_rewrite w WHERE w.ev_class=c.oid AND w.rulename<>'_RETURN')
                OR EXISTS (SELECT FROM pg_attrdef a WHERE a.adrelid=c.oid)))
       OR (SELECT count(*) FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace
           AND relkind='r' AND relname IN ('courses','institutions','categories'))<>3
    THEN RAISE EXCEPTION 'Deriva de objetos o roles de 001'; END IF;

    OPEN identity_check;
    FETCH identity_check INTO objects_now,rules_now;
    CLOSE identity_check;
    IF phase=0 THEN
      initial_objects := objects_now;
      initial_rules := rules_now;
    ELSIF objects_now IS DISTINCT FROM initial_objects THEN
      RAISE EXCEPTION 'Cambio de identidad, columnas o ACL';
    END IF;

    -- Huellas de pg_get_viewdef(oid,false) en PG17 con search_path=pg_catalog.
    WITH pins(view_name,prior,target) AS (VALUES
      ('courses_public_effective','3ca3d5110f7f74943e1d76ae8a850c268f3f550ef1a66e7e12ac66b86e51a787',
                                  'e3791a350459452cf763f5d50f6a5698fe38166934df4fdcdc31c58eef3b7ec6'),
      ('institutions','d14b8eb54c187f0dd6ca37ece868891d5cc01e270405946c190f860cce50caf5',
                      'e3fa417180ceded93731c572de3a0fb72d67d8b16d5edb991941c754b8c702b9'),
      ('categories','d84f016c48c8fe45818c77d2f1d81fa23877356583f070c92e5881ba2ddf9bc5',
                    '60596c16559977e31c26096b7f8a6105f0d8436e75b5be3ff90e8da3257f25f0')
    ), observed AS (
      SELECT pins.*,c.reloptions,encode(sha256(convert_to(pg_get_viewdef(c.oid,false),'UTF8')),'hex') AS digest
      FROM pins JOIN pg_class c ON c.relname=pins.view_name AND c.relnamespace='public'::regnamespace AND c.relkind='v'
    )
    SELECT count(*)=3 AND bool_and(digest IS NOT DISTINCT FROM prior AND reloptions IS NOT DISTINCT FROM ARRAY['security_barrier=true']),
           count(*)=3 AND bool_and(digest IS NOT DISTINCT FROM target AND reloptions IS NOT DISTINCT FROM ARRAY['security_invoker=true','security_barrier=true'])
      INTO original,corrected FROM observed;

    IF corrected IS TRUE THEN
      IF EXISTS (SELECT FROM pg_class c JOIN pg_rewrite w ON w.ev_class=c.oid
                 JOIN pg_depend d ON d.classid='pg_rewrite'::regclass AND d.objid=w.oid
                 WHERE c.relnamespace='public'::regnamespace AND c.relkind='v'
                   AND NOT (d.refclassid='pg_class'::regclass AND d.refobjid=c.oid AND d.deptype='i'))
      THEN RAISE EXCEPTION 'Dependencias externas en las proyecciones cerradas'; END IF;
      RETURN;
    END IF;
    IF phase<>0 OR original IS NOT TRUE THEN
      RAISE EXCEPTION 'Definición de vistas no reconocida o estado mixto';
    END IF;
    IF (SELECT count(*) FROM supabase_migrations.schema_migrations)<>1 THEN
      RAISE EXCEPTION 'Historial posterior a 001, se requiere nueva revisión';
    END IF;

    GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    GRANT USAGE, CREATE ON SCHEMA public TO sm_catalog_owner;
    SET LOCAL ROLE sm_catalog_owner;
    LOCK TABLE ONLY public.categories, ONLY public.institutions, ONLY public.courses_public_effective,
               ONLY catalogo_privado.courses, ONLY catalogo_privado.institutions, ONLY catalogo_privado.categories
      IN ACCESS EXCLUSIVE MODE;
    OPEN identity_check;
    FETCH identity_check INTO objects_now,rules_now;
    CLOSE identity_check;
    IF current_user<>'sm_catalog_owner' OR objects_now IS DISTINCT FROM initial_objects
       OR rules_now IS DISTINCT FROM initial_rules THEN
      RAISE EXCEPTION 'Cambio durante la toma de bloqueos';
    END IF;

    CREATE OR REPLACE VIEW public.courses_public_effective
      WITH (security_invoker=true, security_barrier=true) AS
      SELECT NULL::uuid AS id, NULL::uuid AS institution_id, NULL::uuid AS category_id,
             NULL::text AS name, NULL::varchar AS slug, NULL::text AS url, NULL::numeric AS price_pen,
             NULL::text AS price_status, NULL::text AS mode, NULL::text AS duration,
             NULL::text AS description_long, NULL::text AS syllabus, NULL::text AS target_audience,
             NULL::text AS requirements, NULL::text AS certification, NULL::text AS benefits,
             NULL::text AS objectives, NULL::date AS start_date, NULL::text AS start_date_text,
             NULL::text AS course_type, NULL::text AS brochure_url, NULL::numeric AS expected_monthly_salary,
             NULL::varchar AS seniority_level, NULL::numeric AS roi_months, NULL::integer AS view_count,
             NULL::integer AS comparison_count, NULL::timestamptz AS created_at, NULL::timestamptz AS updated_at
      WHERE false;
    CREATE OR REPLACE VIEW public.institutions
      WITH (security_invoker=true, security_barrier=true) AS
      SELECT NULL::uuid AS id, NULL::text AS name, NULL::varchar AS slug WHERE false;
    CREATE OR REPLACE VIEW public.categories
      WITH (security_invoker=true, security_barrier=true) AS
      SELECT NULL::uuid AS id, NULL::text AS name WHERE false;

    SET LOCAL ROLE NONE;
    REVOKE USAGE, CREATE ON SCHEMA public FROM sm_catalog_owner;
    REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  END LOOP;
  RAISE EXCEPTION 'Ajuste incompleto';
END
$adjust$;
COMMIT;
