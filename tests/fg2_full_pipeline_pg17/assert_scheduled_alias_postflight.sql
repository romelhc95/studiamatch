\set ON_ERROR_STOP on
DO $$
DECLARE
  _institution uuid := '25000000-0000-0000-0000-000000000001';
  _selected uuid := '45000000-0000-0000-0000-000000000001';
  _course uuid := '75000000-0000-0000-0000-000000000001';
  _expected_html text := '<!doctype html><html><head><title>Oferta sintética actualizada</title><meta name="description" content="Programa sintético actualizado, duración 9 meses, modalidad virtual."><link rel="canonical" href="https://synthetic-alias.example/programas/oferta"></head><body><main><h1>Oferta sintética actualizada</h1><p>Duración: 9 meses. Modalidad virtual. Inversión total S/ 1250.</p><h2>Requisitos</h2><p>Conocimientos básicos de hojas de cálculo.</p><h2>Objetivos</h2><p>Modelar datos y explicar resultados.</p></main></body></html>';
  _manual_name text := 'Título manual sintético preservado';
  _actual_course_url text;
  _actual_course_active boolean;
  _actual_course_verified boolean;
BEGIN
  IF (SELECT count(*) FROM public.staging_raw WHERE institution_id = _institution) <> 3
     OR (SELECT count(*) FROM public.cleansed_programs WHERE institution_id = _institution) <> 1
     OR (SELECT count(*) FROM public.enriched_programs WHERE institution_id = _institution) <> 1
     OR (SELECT count(*) FROM public.courses WHERE institution_id = _institution) <> 3 THEN
    RAISE EXCEPTION 'scheduled_alias_downstream_cardinality_changed';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE id = _selected AND institution_id = _institution
      AND status = 'processed' AND raw_html = _expected_html
      AND content_hash = encode(digest(_expected_html, 'sha256'), 'hex')
      AND canonical_url = 'https://synthetic-alias.example/programas/oferta'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_selected_staging_not_refreshed';
  END IF;
  IF EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE institution_id = _institution
      AND id <> _selected
      AND (status <> 'processed'
        OR content_hash <> encode(digest('<html><body><h1>Oferta sintética previa</h1></body></html>', 'sha256'), 'hex'))
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_ignored_staging_changed';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.courses
    WHERE id = '75000000-0000-0000-0000-000000000002'
      AND institution_id = _institution
      AND url = 'https://synthetic-alias.example/programas/oferta/presentacion'
      AND is_active IS TRUE AND is_verified IS FALSE
  ) OR NOT EXISTS (
    SELECT 1 FROM public.courses
    WHERE id = '75000000-0000-0000-0000-000000000003'
      AND institution_id = _institution
      AND url = 'https://synthetic-alias.example/programas/oferta/beneficios'
      AND is_active IS TRUE AND is_verified IS FALSE
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_ignored_courses_changed';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.cleansed_programs
    WHERE id = '55000000-0000-0000-0000-000000000001'
      AND staging_id = _selected AND institution_id = _institution
      AND status = 'enriched'
      AND url = 'https://synthetic-alias.example/programas/oferta/'
      AND canonical_url = 'https://synthetic-alias.example/programas/oferta'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_cleansed_lineage_not_consumed';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.enriched_programs
    WHERE id = '65000000-0000-0000-0000-000000000001'
      AND cleansed_id = '55000000-0000-0000-0000-000000000001'
      AND institution_id = _institution AND status = 'synced'
      AND url = 'https://synthetic-alias.example/programas/oferta/'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_enriched_lineage_not_consumed';
  END IF;
  SELECT url, is_active, is_verified
    INTO _actual_course_url, _actual_course_active, _actual_course_verified
  FROM public.courses
  WHERE id = _course AND institution_id = _institution;
  IF _actual_course_url IS DISTINCT FROM 'https://synthetic-alias.example/programas/oferta/'
     OR _actual_course_active IS DISTINCT FROM false
     OR _actual_course_verified IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'scheduled_alias_course_state_mismatch url=% active=% verified=%',
      COALESCE(_actual_course_url, '<missing>'),
      COALESCE(_actual_course_active::text, '<null>'),
      COALESCE(_actual_course_verified::text, '<null>');
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.course_editorial_state
    WHERE course_id = _course AND editorial_status = 'pending_review'
      AND manual_overrides->>'name' = _manual_name
      AND field_sources->>'name' = 'manual_override'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_editorial_state_changed';
  END IF;
  IF EXISTS (SELECT 1 FROM public.courses_public_effective WHERE id = _course) THEN
    RAISE EXCEPTION 'scheduled_alias_public_effective_before_editorial_publication';
  END IF;
END;
$$;
SELECT 'phase=scheduled_alias_postflight|result=PASS|identity=single_holder|editorial=pending_review|public=0' AS result;
