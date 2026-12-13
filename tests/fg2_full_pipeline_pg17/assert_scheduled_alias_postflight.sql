\set ON_ERROR_STOP on
DO $$
DECLARE
  _institution uuid := '25000000-0000-0000-0000-000000000001';
  _selected uuid := '45000000-0000-0000-0000-000000000001';
  _alias uuid := '45000000-0000-0000-0000-000000000002';
  _holder_course uuid := '75000000-0000-0000-0000-000000000001';
  _alias_course uuid := '75000000-0000-0000-0000-000000000002';
  _current_html text := '<!doctype html><html><head><title>Oferta sintética actualizada</title><meta name="description" content="Programa sintético actualizado, duración 9 meses, modalidad virtual."><link rel="canonical" href="https://synthetic-alias.example/programas/oferta/"></head><body><main><h1>Oferta sintética actualizada</h1><p>Duración: 9 meses. Modalidad virtual. Inversión total S/ 1250.</p><h2>Requisitos</h2><p>Conocimientos básicos de hojas de cálculo.</p><h2>Objetivos</h2><p>Modelar datos y explicar resultados.</p></main></body></html>';
  _selected_actual jsonb;
BEGIN
  IF (SELECT count(*) FROM public.staging_raw WHERE institution_id = _institution) <> 11
     OR (SELECT count(*) FROM public.staging_raw WHERE institution_id = _institution AND status = 'processed') <> 9
     OR (SELECT count(*) FROM public.staging_raw WHERE institution_id = _institution AND status = 'discovered') <> 2
     OR (SELECT count(*) FROM public.cleansed_programs WHERE institution_id = _institution) <> 9
     OR (SELECT count(*) FROM public.enriched_programs WHERE institution_id = _institution) <> 9
     OR (SELECT count(*) FROM public.courses WHERE institution_id = _institution) <> 9 THEN
    RAISE EXCEPTION 'scheduled_alias_downstream_cardinality_changed';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE institution_id = _institution AND status = 'discovered'
      AND url = 'https://synthetic-alias.example/programas/extra-07'
  ) OR NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE institution_id = _institution AND status = 'discovered'
      AND url = 'https://synthetic-alias.example/programas/extra-08'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_two_deferred_details_missing';
  END IF;

  SELECT jsonb_build_object(
    'id', id, 'url', url, 'status', status, 'institution_id', institution_id,
    'content_hash', content_hash,
    'raw_html_sha256', encode(digest(raw_html, 'sha256'), 'hex'),
    'effective_url', effective_url, 'canonical_url', canonical_url
  ) INTO _selected_actual
  FROM public.staging_raw WHERE id = _selected;
  IF NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE id = _selected AND institution_id = _institution
      AND url = 'https://synthetic-alias.example/programas/oferta'
      AND status = 'processed' AND raw_html = _current_html
      AND content_hash = encode(digest(_current_html, 'sha256'), 'hex')
      AND effective_url = 'https://synthetic-alias.example/programas/oferta'
      AND canonical_url = 'https://synthetic-alias.example/programas/oferta'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_selected_staging_not_refreshed_by_cas actual=%', _selected_actual;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE id = _alias AND institution_id = _institution
      AND url = 'https://synthetic-alias.example/programas/oferta-legacy/'
      AND status = 'processed'
      AND raw_html = '<html><body><h1>Oferta previa alias</h1></body></html>'
      AND content_hash = encode(digest('<html><body><h1>Oferta previa alias</h1></body></html>', 'sha256'), 'hex')
      AND effective_url = 'https://synthetic-alias.example/programas/oferta/'
      AND canonical_url = 'https://synthetic-alias.example/programas/oferta/'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_source_staging_was_changed';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.cleansed_programs
    WHERE id = '55000000-0000-0000-0000-000000000001'
      AND staging_id = _selected AND institution_id = _institution
      AND status = 'enriched'
      AND url = 'https://synthetic-alias.example/programas/oferta/'
      AND clean_name = 'Oferta sintética actualizada'
      AND clean_description LIKE '%duración 9 meses%'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_selected_cleansed_chain_not_refreshed';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.enriched_programs
    WHERE id = '65000000-0000-0000-0000-000000000001'
      AND cleansed_id = '55000000-0000-0000-0000-000000000001'
      AND institution_id = _institution AND status = 'synced'
      AND url = 'https://synthetic-alias.example/programas/oferta/'
      AND official_name = 'Programa sintético verificado'
      AND provider_used = 'fixture-provider' AND is_mock_data IS FALSE
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_selected_enrichment_chain_not_refreshed';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.cleansed_programs
    WHERE id = '55000000-0000-0000-0000-000000000002'
      AND staging_id = _alias AND institution_id = _institution
      AND status = 'enriched'
      AND url = 'https://synthetic-alias.example/programas/oferta-legacy/'
      AND clean_name = 'Oferta sintética histórica'
      AND metadata->>'chain' = 'ignored_alias'
  ) OR NOT EXISTS (
    SELECT 1 FROM public.enriched_programs
    WHERE id = '65000000-0000-0000-0000-000000000002'
      AND cleansed_id = '55000000-0000-0000-0000-000000000002'
      AND institution_id = _institution AND status = 'synced'
      AND url = 'https://synthetic-alias.example/programas/oferta-legacy/'
      AND official_name = 'Oferta sintética histórica'
      AND metadata->>'chain' = 'ignored_alias'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_ignored_downstream_chain_changed';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.courses
    WHERE id = _holder_course AND institution_id = _institution
      AND rtrim(url, '/') = 'https://synthetic-alias.example/programas/oferta'
      AND name = 'Programa sintético verificado'
      AND is_active IS FALSE AND is_verified IS TRUE
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_selected_course_not_synced';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.courses
    WHERE id = _alias_course AND institution_id = _institution
      AND url = 'https://synthetic-alias.example/programas/oferta-legacy/'
      AND name = 'Oferta sintética histórica'
      AND is_active IS FALSE AND is_verified IS FALSE
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_ignored_course_changed';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.course_editorial_state
    WHERE course_id = _holder_course AND editorial_status = 'pending_review'
      AND manual_overrides->>'name' = 'Título manual sintético preservado'
      AND field_sources->>'name' = 'manual_override'
  ) OR NOT EXISTS (
    SELECT 1 FROM public.course_editorial_state
    WHERE course_id = _alias_course AND editorial_status = 'pending_review'
      AND manual_overrides->>'name' = 'Título manual histórico del alias'
      AND field_sources->>'name' = 'manual_override'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_editorial_state_changed';
  END IF;
  IF EXISTS (SELECT 1 FROM public.courses_public_effective WHERE institution_id = _institution) THEN
    RAISE EXCEPTION 'scheduled_alias_public_effective_before_editorial_publication';
  END IF;
END;
$$;
SELECT 'phase=scheduled_alias_postflight|result=PASS|staging=11|processed=9|deferred=2|cleansed=9|enriched=9|courses=9|selected_cas=refreshed|ignored_chain=preserved|editorial=pending_review|public=0' AS result;
