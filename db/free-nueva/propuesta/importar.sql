-- Sigue a entrada.sql. Importación inicial de un corte completo, nunca sincronización o publicación.
DO $load$
DECLARE
  src text;
  original pg_auth_members[];
  owner_id oid := 'sm_catalog_owner'::regrole;
  present boolean;
BEGIN
  IF current_database()<>'catalog_lab' OR current_setting('listen_addresses')<>'' OR
     current_user<>'postgres' OR session_user<>current_user OR current_setting('role')<>'none'
     OR current_setting('search_path')<>'pg_catalog' OR pg_has_role(owner_id,'SET') OR pg_has_role(owner_id,'USAGE')
     OR (SELECT count(*) FROM pg_auth_members WHERE roleid=owner_id OR member=owner_id)<>1
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
         AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR NOT EXISTS (SELECT FROM pg_roles WHERE oid=owner_id AND NOT (rolcanlogin OR rolsuper OR rolbypassrls))
  THEN RAISE EXCEPTION 'Se requiere el perfil de laboratorio'; END IF;
  SELECT sha256 INTO STRICT src FROM pg_temp.sm_cut;
  IF src <> encode(sha256(convert_to(jsonb_build_array(
    (SELECT jsonb_agg(i ORDER BY id) FROM pg_temp.sm_institutions i),
    (SELECT jsonb_agg(k ORDER BY id) FROM pg_temp.sm_categories k),
    (SELECT jsonb_agg(c ORDER BY id) FROM pg_temp.sm_courses c),
    (SELECT jsonb_agg(e ORDER BY edition_id) FROM pg_temp.sm_editions e))::text,'UTF8')),'hex')
    OR NOT EXISTS (SELECT FROM pg_temp.sm_courses WHERE NOT is_mock_data)
  THEN RAISE EXCEPTION 'Corte incompleto o discordante'; END IF;

  IF EXISTS (SELECT FROM pg_temp.sm_editions e JOIN pg_temp.sm_courses c ON c.id=e.course_id
             WHERE NOT e.is_mock_data AND NOT c.is_mock_data AND e.is_active AND NOT c.is_active)
  THEN RAISE EXCEPTION 'Edición activa en curso inactivo'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO original FROM pg_auth_members m;
  GRANT SELECT ON pg_temp.sm_institutions,pg_temp.sm_categories,pg_temp.sm_courses,pg_temp.sm_editions TO sm_catalog_owner;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.categories,catalogo_privado.courses,
    catalogo_privado.course_origin,catalogo_privado.course_editions IN ACCESS EXCLUSIVE MODE;
  IF (SELECT count(*) FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace AND relkind='r'
        AND relowner=owner_id AND relrowsecurity AND relforcerowsecurity AND row_security_active(oid))<>5
    OR EXISTS (SELECT FROM pg_policy p JOIN pg_class c ON p.polrelid=c.oid
               WHERE c.relnamespace='catalogo_privado'::regnamespace)
    OR EXISTS (SELECT FROM pg_trigger t JOIN pg_class c ON t.tgrelid=c.oid
               WHERE c.relnamespace='catalogo_privado'::regnamespace AND NOT t.tgisinternal)
  THEN RAISE EXCEPTION 'Perfil privado discordante'; END IF;
  SET LOCAL ROLE NONE;
  -- postgres solo lee por sus facultades previas. Una repetición debe ser idéntica.
  present := EXISTS (SELECT FROM catalogo_privado.institutions) OR EXISTS (SELECT FROM catalogo_privado.categories)
    OR EXISTS (SELECT FROM catalogo_privado.courses) OR EXISTS (SELECT FROM catalogo_privado.course_origin)
    OR EXISTS (SELECT FROM catalogo_privado.course_editions);
  IF NOT present THEN
    SET LOCAL ROLE sm_catalog_owner;
    CREATE POLICY carga ON catalogo_privado.institutions FOR INSERT TO sm_catalog_owner WITH CHECK (true);
    CREATE POLICY carga ON catalogo_privado.categories FOR INSERT TO sm_catalog_owner WITH CHECK (true);
    CREATE POLICY carga ON catalogo_privado.courses FOR INSERT TO sm_catalog_owner WITH CHECK (true);
    CREATE POLICY carga ON catalogo_privado.course_origin FOR INSERT TO sm_catalog_owner WITH CHECK (editorial_status IN ('pending_review','withdrawn'));
    CREATE POLICY carga ON catalogo_privado.course_editions FOR INSERT TO sm_catalog_owner WITH CHECK (editorial_status IN ('pending_review','withdrawn'));
    INSERT INTO catalogo_privado.institutions(id,name,slug)
      SELECT id,name,slug FROM pg_temp.sm_institutions WHERE NOT is_mock_data;
    INSERT INTO catalogo_privado.categories(id,name)
      SELECT id,name FROM pg_temp.sm_categories WHERE NOT is_mock_data;
    INSERT INTO catalogo_privado.courses(id,institution_id,category_id,name,slug,url,price_pen,price_status,mode,duration,
      description_long,syllabus,target_audience,requirements,certification,benefits,objectives,
      start_date,start_date_text,course_type,brochure_url,expected_monthly_salary,seniority_level,
      roi_months,view_count,comparison_count,created_at,updated_at)
      SELECT id,institution_id,category_id,name,slug,url,price_pen,price_status,mode,duration,
      description_long,syllabus,target_audience,requirements,certification,benefits,objectives,
      start_date,start_date_text,course_type,brochure_url,expected_monthly_salary,seniority_level,
      roi_months,view_count,comparison_count,created_at,updated_at
      FROM pg_temp.sm_courses WHERE NOT is_mock_data;
    INSERT INTO catalogo_privado.course_origin(course_id,source_sha256,row_sha256,is_active,editorial_status,withdrawn_at)
      SELECT id,src,encode(sha256(convert_to(to_jsonb(c)::text,'UTF8')),'hex'),is_active,editorial_status,withdrawn_at
      FROM pg_temp.sm_courses c WHERE NOT is_mock_data;
    INSERT INTO catalogo_privado.course_editions(edition_id,course_id,start_date,is_active,editorial_status,withdrawn_at,revision,source_sha256)
      SELECT edition_id,course_id,start_date,is_active,editorial_status,withdrawn_at,revision,src
      FROM pg_temp.sm_editions WHERE NOT is_mock_data;
    DROP POLICY carga ON catalogo_privado.course_editions;
    DROP POLICY carga ON catalogo_privado.course_origin;
    DROP POLICY carga ON catalogo_privado.courses;
    DROP POLICY carga ON catalogo_privado.categories;
    DROP POLICY carga ON catalogo_privado.institutions;
    SET LOCAL ROLE NONE;
  END IF;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;

  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM original
    OR EXISTS (SELECT FROM pg_policy p JOIN pg_class c ON p.polrelid=c.oid WHERE c.relnamespace='catalogo_privado'::regnamespace)
    OR (SELECT count(*) FROM catalogo_privado.institutions)<>(SELECT count(*) FROM pg_temp.sm_institutions WHERE NOT is_mock_data)
    OR EXISTS (SELECT id,name,slug FROM pg_temp.sm_institutions WHERE NOT is_mock_data EXCEPT TABLE catalogo_privado.institutions)
    OR (SELECT count(*) FROM catalogo_privado.categories)<>(SELECT count(*) FROM pg_temp.sm_categories WHERE NOT is_mock_data)
    OR EXISTS (SELECT id,name FROM pg_temp.sm_categories WHERE NOT is_mock_data EXCEPT TABLE catalogo_privado.categories)
    OR (SELECT count(*) FROM catalogo_privado.courses)<>(SELECT count(*) FROM pg_temp.sm_courses WHERE NOT is_mock_data)
    OR (SELECT count(*) FROM catalogo_privado.course_origin)<>(SELECT count(*) FROM catalogo_privado.courses)
    OR EXISTS (SELECT id,institution_id,category_id,name,slug,url,price_pen,price_status,mode,duration,
      description_long,syllabus,target_audience,requirements,certification,benefits,objectives,
      start_date,start_date_text,course_type,brochure_url,expected_monthly_salary,seniority_level,
      roi_months,view_count,comparison_count,created_at,updated_at FROM pg_temp.sm_courses WHERE NOT is_mock_data
          EXCEPT TABLE catalogo_privado.courses)
    OR EXISTS (SELECT id,src,encode(sha256(convert_to(to_jsonb(c)::text,'UTF8')),'hex'),is_active,editorial_status,withdrawn_at
          FROM pg_temp.sm_courses c WHERE NOT is_mock_data
          EXCEPT SELECT course_id,source_sha256,row_sha256,is_active,editorial_status,withdrawn_at FROM catalogo_privado.course_origin)
    OR (SELECT count(*) FROM catalogo_privado.course_editions)<>(SELECT count(*) FROM pg_temp.sm_editions WHERE NOT is_mock_data)
    OR EXISTS (SELECT edition_id,course_id,start_date,is_active,editorial_status,withdrawn_at,revision,src
          FROM pg_temp.sm_editions WHERE NOT is_mock_data EXCEPT TABLE catalogo_privado.course_editions)
    OR EXISTS (SELECT FROM public.courses_public_effective) OR EXISTS (SELECT FROM public.institutions)
    OR EXISTS (SELECT FROM public.categories)
  THEN RAISE EXCEPTION 'Conflicto de carga o de cierre'; END IF;
END
$load$;
COMMIT;
