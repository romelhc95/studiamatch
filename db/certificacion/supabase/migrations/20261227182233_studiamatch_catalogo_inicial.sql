-- Candidato específico para una base vacía con la matriz administrada descrita.
-- Único lote PG17. No ejecutar sobre un catálogo ni un historial vigente.
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';

DO $install$
DECLARE
  memberships pg_auth_members[];
  public_acl aclitem[];
  database_acl aclitem[];
  owner_id oid;
  api record;
  obj record;
  priv text;
  allowed boolean;
  -- El mismo SELECT estático se abre antes del alta y tras retirar los permisos temporales.
  matches boolean;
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
     OR to_regrole('sm_catalog_owner') IS NOT NULL
     OR EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace
                AND relkind IN ('r','v','m','p','f','S'))
     OR to_regnamespace('catalogo_privado') IS NOT NULL
     OR to_regclass('private.h3_admin_rpc_gateway_keys') IS NOT NULL
     OR EXISTS (SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace
                AND proname IN ('admin_signed_rpc','admin_current_user_role','h2_ingest_page')) THEN
    RAISE EXCEPTION 'Se requiere administrador PG17 previsto, propietario nuevo y catálogo vacío';
  END IF;

  OPEN platform_matrix;
  FETCH platform_matrix INTO matches;
  CLOSE platform_matrix;
  IF matches IS NOT TRUE OR (SELECT count(*) FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
      AND NOT rolsuper AND NOT rolcreaterole AND NOT rolcanlogin
      AND NOT pg_has_role(oid,'postgres','MEMBER')
      AND NOT pg_has_role(oid,'pg_read_all_data','MEMBER')
      AND NOT pg_has_role(oid,'pg_write_all_data','MEMBER')
      AND NOT has_schema_privilege(oid,'public','CREATE,USAGE WITH GRANT OPTION')) <> 3
     OR NOT has_schema_privilege('anon','public','USAGE') THEN
    RAISE EXCEPTION 'Matriz de plataforma incompatible';
  END IF;

  SELECT nspacl INTO public_acl FROM pg_namespace WHERE nspname='public';
  SELECT datacl INTO database_acl FROM pg_database WHERE datname=current_database();
  SELECT array_agg(m ORDER BY m.oid) INTO memberships FROM pg_auth_members m;

  CREATE ROLE sm_catalog_owner NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS;
  owner_id := 'sm_catalog_owner'::regrole;
  -- PG17 otorga ADMIN al creador en nombre del rol inicial (OID 10).
  IF (SELECT count(*) FROM pg_auth_members WHERE roleid=owner_id) <> 1
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
                    AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR has_database_privilege(owner_id,current_database(),'CREATE')
     OR has_schema_privilege(owner_id,'public','CREATE,USAGE WITH GRANT OPTION') THEN
    RAISE EXCEPTION 'Alta administrativa o privilegios iniciales incompatibles';
  END IF;

  -- Segunda arista solo SET. No conceder CREATE de base al propietario.
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  CREATE SCHEMA catalogo_privado AUTHORIZATION sm_catalog_owner;
  GRANT USAGE, CREATE ON SCHEMA public TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  IF current_user <> 'sm_catalog_owner' OR session_user <> 'postgres' THEN
    RAISE EXCEPTION 'Cambio de rol incompleto';
  END IF;

  REVOKE ALL ON SCHEMA catalogo_privado FROM PUBLIC, anon, authenticated, service_role;

  CREATE TABLE catalogo_privado.institutions (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> ''),
    slug varchar NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$')
  );
  CREATE TABLE catalogo_privado.categories (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> '')
  );
  CREATE TABLE catalogo_privado.courses (
    id uuid PRIMARY KEY,
    institution_id uuid NOT NULL REFERENCES catalogo_privado.institutions(id),
    category_id uuid REFERENCES catalogo_privado.categories(id),
    name text NOT NULL CHECK (btrim(name) <> ''),
    slug varchar NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    url text,
    price_pen numeric,
    price_status text,
    mode text,
    duration text,
    description_long text,
    syllabus text,
    target_audience text,
    requirements text,
    certification text,
    benefits text,
    objectives text,
    start_date date,
    start_date_text text,
    course_type text,
    brochure_url text,
    expected_monthly_salary numeric,
    seniority_level varchar,
    roi_months numeric,
    view_count integer,
    comparison_count integer,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    UNIQUE (institution_id, slug)
  );
  ALTER TABLE catalogo_privado.institutions ENABLE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.institutions FORCE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.categories ENABLE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.categories FORCE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.courses ENABLE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.courses FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON ALL TABLES IN SCHEMA catalogo_privado FROM PUBLIC, anon, authenticated, service_role;

  -- Sin decisión editorial instalada, la proyección siempre está cerrada.
  -- OFFSET 0 impide la actualización automática incluso si se deriva una concesión.
  CREATE VIEW public.courses_public_effective WITH (security_barrier=true) AS
   SELECT id, institution_id, category_id, name, slug, url, price_pen, price_status,
          mode, duration, description_long, syllabus, target_audience, requirements,
          certification, benefits, objectives, start_date, start_date_text, course_type,
          brochure_url, expected_monthly_salary, seniority_level, roi_months,
          view_count, comparison_count, created_at, updated_at
   FROM catalogo_privado.courses WHERE false OFFSET 0;
  CREATE VIEW public.institutions WITH (security_barrier=true) AS
   SELECT i.id, i.name, i.slug FROM catalogo_privado.institutions i
   WHERE EXISTS (SELECT FROM public.courses_public_effective c WHERE c.institution_id=i.id)
   OFFSET 0;
  CREATE VIEW public.categories WITH (security_barrier=true) AS
   SELECT k.id, k.name FROM catalogo_privado.categories k
   WHERE EXISTS (SELECT FROM public.courses_public_effective c WHERE c.category_id=k.id)
   OFFSET 0;

  REVOKE ALL ON public.courses_public_effective, public.institutions, public.categories
   FROM PUBLIC, anon, authenticated, service_role;
  GRANT SELECT ON public.courses_public_effective, public.institutions, public.categories TO anon;

  SET LOCAL ROLE NONE;
  REVOKE USAGE, CREATE ON SCHEMA public FROM sm_catalog_owner;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;

  -- Control final antes de confirmar. Solo puede quedar la arista automática.
  IF current_user <> 'postgres' OR session_user <> current_user OR current_setting('role') <> 'none'
     OR (SELECT nspacl FROM pg_namespace WHERE nspname='public') IS DISTINCT FROM public_acl
     OR (SELECT datacl FROM pg_database WHERE datname=current_database()) IS DISTINCT FROM database_acl
     OR (SELECT array_agg(m ORDER BY m.oid) FROM pg_auth_members m WHERE roleid<>owner_id)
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
END
$install$;
COMMIT;
