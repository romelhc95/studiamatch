-- Local additive candidate. Run after the pinned H2/H3 definitions.
CREATE OR REPLACE FUNCTION public.h2_ingest_page(p_items jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $ingest$
DECLARE
  item jsonb;
  row_data public.courses;
  state public.course_editorial_state;
  missing text[];
  origins jsonb;
  stamps jsonb;
  source_key text;
  fields text[] := ARRAY['name','institution','url','slug','category','mode','duration','start_date'];
  received integer := 0;
  changed integer := 0;
  pending integer := 0;
  fingerprint text;
BEGIN
  IF jsonb_typeof(p_items) IS DISTINCT FROM 'array' OR jsonb_array_length(p_items) NOT BETWEEN 1 AND 1000 THEN
    RAISE EXCEPTION 'CA3: página de 1 a 1000 registros requerida';
  END IF;
  IF (SELECT count(DISTINCT v->>'id') FROM jsonb_array_elements(p_items) AS t(v)) <> jsonb_array_length(p_items) THEN
    RAISE EXCEPTION 'CA3: ID incompleto o duplicado';
  END IF;
  FOR item IN SELECT value FROM jsonb_array_elements(p_items) ORDER BY value->>'id' LOOP
    IF jsonb_typeof(item) <> 'object'
       OR NOT (item ?& ARRAY['id','institution_id','category_id','slug','url','name','mode','duration','start_date','verified'])
       OR item - ARRAY['id','institution_id','category_id','slug','url','name','mode','duration','start_date','verified'] <> '{}'::jsonb
       OR jsonb_typeof(item->'verified') IS DISTINCT FROM 'boolean'
       OR NULLIF(btrim(item->>'slug'), '') IS NULL OR NULLIF(btrim(item->>'url'), '') IS NULL
       OR item->>'institution_id' IS NULL THEN
      RAISE EXCEPTION 'CA3: identidad o campos de origen inválidos';
    END IF;
    received := received + 1;
    PERFORM pg_advisory_xact_lock(hashtextextended('h2-ingest:' || (item->>'id')::uuid::text, 0));
    SELECT * INTO state FROM public.course_editorial_state WHERE course_id = (item->>'id')::uuid FOR UPDATE;
    SELECT * INTO row_data FROM public.courses WHERE id = (item->>'id')::uuid FOR UPDATE;
    IF row_data.id IS NOT NULL AND (
        row_data.institution_id IS DISTINCT FROM (item->>'institution_id')::uuid
        OR row_data.slug IS DISTINCT FROM item->>'slug' OR row_data.url IS DISTINCT FROM item->>'url'
    ) THEN
      RAISE EXCEPTION 'CA3: identidad de origen modificada';
    END IF;
    IF row_data.id IS NULL THEN
      INSERT INTO public.courses(id,institution_id,category_id,slug,url,name,mode,duration,start_date,is_verified)
      VALUES ((item->>'id')::uuid,(item->>'institution_id')::uuid,(item->>'category_id')::uuid,
              item->>'slug',item->>'url',coalesce(item->>'name',''),item->>'mode',item->>'duration',
              (item->>'start_date')::date,(item->>'verified')::boolean)
      RETURNING * INTO row_data;
    ELSIF state.course_id IS NOT NULL
      AND (row_data.name, row_data.mode, row_data.duration, row_data.category_id, row_data.start_date, row_data.is_verified)
          IS NOT DISTINCT FROM (coalesce(item->>'name',''),item->>'mode',item->>'duration',
                  (item->>'category_id')::uuid,(item->>'start_date')::date,(item->>'verified')::boolean)
      AND state.missing_fields = private.h2_required_missing_fields(row_data,state.manual_overrides) THEN
      IF state.quality_status = 'pending' THEN pending := pending + 1; END IF;
      CONTINUE;
    ELSE
      UPDATE public.courses SET name=coalesce(item->>'name',''), mode=item->>'mode',
        duration=item->>'duration', category_id=(item->>'category_id')::uuid,
        start_date=(item->>'start_date')::date, is_verified=(item->>'verified')::boolean, updated_at=now()
      WHERE id=row_data.id RETURNING * INTO row_data;
    END IF;
    IF state.quality_status = 'blocked' THEN
      RAISE EXCEPTION 'CA3: calidad bloqueada';
    END IF;
    missing := private.h2_required_missing_fields(row_data,coalesce(state.manual_overrides,'{}'::jsonb));
    origins := coalesce(state.field_sources,'{}'::jsonb);
    stamps := coalesce(state.field_timestamps,'{}'::jsonb);
    FOREACH source_key IN ARRAY fields LOOP
      IF state.manual_overrides ? source_key OR (source_key='start_date' AND state.manual_start_date IS NOT NULL) THEN
        origins := origins || jsonb_build_object(source_key,'manual');
        stamps := stamps || jsonb_build_object(source_key,state.manual_updated_at);
      ELSE
        origins := origins || jsonb_build_object(source_key,'pipeline');
        stamps := stamps || jsonb_build_object(source_key,now());
      END IF;
    END LOOP;
    fingerprint := encode(sha256(convert_to(item::text,'UTF8')),'hex');
    PERFORM public.h2_update_course_quality(row_data.id,missing,origins,stamps,
      'h2-ingest:' || row_data.id::text || ':' || coalesce(state.version,0)::text,fingerprint);
    changed := changed + 1;
    IF cardinality(missing) > 0 THEN pending := pending + 1; END IF;
  END LOOP;
  RETURN jsonb_build_object('received',received,'changed',changed,'pending',pending);
END;
$ingest$;
REVOKE ALL ON FUNCTION public.h2_ingest_page(jsonb) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.h2_ingest_page(jsonb) TO service_role;

-- Proposed sponsorship expiry is private. The historical 28-field reader stays intact.
CREATE OR REPLACE FUNCTION public.h2_set_presentation(p_id uuid, p_version integer,
  p_start date, p_priority integer, p_until timestamptz, p_cta boolean)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $presentation$
DECLARE
  previous public.course_editorial_state;
  actor uuid;
  changed public.course_editorial_state;
BEGIN
  actor := auth.uid();
  IF NOT (actor IS NOT NULL AND public.admin_has_aal2() IS TRUE
          AND public.admin_is_active_admin() IS TRUE) THEN
    RAISE EXCEPTION 'CA2: se requiere Admin activo con AAL2' USING ERRCODE='42501';
  END IF;
  PERFORM public.admin_require_aal2();
  IF p_priority IS NULL OR p_priority < 0 OR p_cta IS NULL
    OR (p_priority=0 AND p_until IS NOT NULL)
    OR (p_priority>0 AND (p_until IS NULL OR p_until <= now())) THEN
    RAISE EXCEPTION 'CA2: prioridad o vigencia inválida';
  END IF;
  SELECT * INTO previous FROM public.course_editorial_state WHERE course_id=p_id FOR UPDATE;
  IF previous.version IS NULL OR previous.version IS DISTINCT FROM p_version THEN
    RAISE EXCEPTION 'CA2: conflicto de versión';
  END IF;
  UPDATE public.course_editorial_state
    SET manual_start_date=p_start, is_sponsored=p_priority>0, sponsored_priority=p_priority,
        lead_cta_enabled=p_cta, editorial_metadata=editorial_metadata || jsonb_build_object('sponsored_until',p_until),
        manual_updated_by=actor,manual_updated_at=now(),updated_at=now(),version=version+1
    WHERE course_id=p_id RETURNING * INTO changed;
  INSERT INTO public.course_editorial_audit(course_id,actor_user_id,action,old_values,new_values,reason)
    VALUES (p_id,actor,'presentation',to_jsonb(previous),to_jsonb(changed),'CA2 presentación');
  RETURN changed.version;
END;
$presentation$;
REVOKE ALL ON FUNCTION public.h2_set_presentation(uuid,integer,date,integer,timestamptz,boolean)
  FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.h2_set_presentation(uuid,integer,date,integer,timestamptz,boolean)
  TO authenticated;

CREATE OR REPLACE FUNCTION private.h2_effective_priority(p_state public.course_editorial_state, p_at timestamptz)
RETURNS integer LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
AS $priority$
  SELECT CASE WHEN p_state.is_sponsored AND p_state.editorial_status='published'
                AND (p_state.editorial_metadata->>'sponsored_until')::timestamptz > p_at
    THEN p_state.sponsored_priority ELSE 0 END
$priority$;
REVOKE ALL ON FUNCTION private.h2_effective_priority(public.course_editorial_state,timestamptz)
  FROM PUBLIC, anon, authenticated, service_role;
