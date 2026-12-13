\set ON_ERROR_STOP on

-- Isolated fixture: one selected holder and one complete historical alias chain.
-- The hypothetical v4 decision is built from these live PG17 rows only after
-- the no-decision negative has proved that the redirect remains fail-closed.
TRUNCATE TABLE public.institution_site_profiles, public.institutions CASCADE;

INSERT INTO public.institutions (id, name, slug, website_url)
VALUES (
  '25000000-0000-0000-0000-000000000001',
  'Fixture Scheduled Alias Institute',
  'fg2-scheduled-alias',
  'https://synthetic-alias.example'
);

INSERT INTO public.institution_site_profiles (
  institution_id, pipeline_ready, pipeline_enabled, discovery_enabled,
  production_enabled, website_url, site_type, discovery_mode, seed_urls,
  allowed_url_patterns, exclusion_patterns, allowed_resource_origins,
  catalog_url_patterns, catalog_max_pages, catalog_scroll_iterations,
  catalog_link_selector, field_defaults, section_keywords, profile_status,
  diagnostic_status, auto_generated, requires_stealth,
  requires_cloudflare_bypass, detail_wait_ms, max_courses_per_run
)
VALUES (
  '25000000-0000-0000-0000-000000000001', true, true, true,
  false, 'https://synthetic-alias.example', 'traditional_ssr', 'sitemap_bfs',
  '["https://synthetic-alias.example/sitemap.xml"]'::jsonb,
  '["re:^/programas/"]'::jsonb, '[]'::jsonb, '[]'::jsonb,
  '[]'::jsonb, 1, 0, NULL,
  '{"price_status":"publicado"}'::jsonb,
  '{"Requisitos":"requirements","Objetivos":"objectives"}'::jsonb,
  'active', 'verified', false, false, false, 0, 10
);

INSERT INTO public.staging_raw (
  id, institution_id, url, raw_name, raw_description, raw_html, status,
  content_hash, effective_url, canonical_url, metadata
)
VALUES
(
  '45000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta',
  'Oferta sintética previa', 'Descripción previa del titular',
  '<html><body><h1>Oferta previa titular</h1></body></html>',
  'processed',
  encode(digest('<html><body><h1>Oferta previa titular</h1></body></html>', 'sha256'), 'hex'),
  'https://synthetic-alias.example/programas/oferta/',
  'https://synthetic-alias.example/programas/oferta/',
  '{"fixture_case":"scheduled_alias_decision","chain":"holder"}'::jsonb
),
(
  '45000000-0000-0000-0000-000000000002',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta-legacy/',
  'Oferta sintética histórica', 'Descripción previa de la cadena alias',
  '<html><body><h1>Oferta previa alias</h1></body></html>',
  'processed',
  encode(digest('<html><body><h1>Oferta previa alias</h1></body></html>', 'sha256'), 'hex'),
  'https://synthetic-alias.example/programas/oferta/',
  'https://synthetic-alias.example/programas/oferta/',
  '{"fixture_case":"scheduled_alias_decision","chain":"ignored_alias"}'::jsonb
);

INSERT INTO public.cleansed_programs (
  id, staging_id, institution_id, url, effective_url, canonical_url,
  clean_name, clean_description, modality, status, metadata
)
VALUES
(
  '55000000-0000-0000-0000-000000000001',
  '45000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta/',
  'https://synthetic-alias.example/programas/oferta/',
  'https://synthetic-alias.example/programas/oferta/',
  'Oferta sintética previa', 'Descripción previa del titular', 'Online', 'enriched',
  '{"fixture_case":"scheduled_alias_decision","chain":"holder"}'::jsonb
),
(
  '55000000-0000-0000-0000-000000000002',
  '45000000-0000-0000-0000-000000000002',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta-legacy/',
  'https://synthetic-alias.example/programas/oferta',
  'https://synthetic-alias.example/programas/oferta',
  'Oferta sintética histórica', 'Descripción previa de la cadena alias', 'Online', 'enriched',
  '{"fixture_case":"scheduled_alias_decision","chain":"ignored_alias"}'::jsonb
);

INSERT INTO public.enriched_programs (
  id, cleansed_id, institution_id, url, official_name, duration_text,
  duration_months, total_cost_est, requirements, graduate_profile,
  curriculum_summary, modality, degree_type, start_date, categories,
  ai_summary, status, provider_used, is_mock_data, metadata
)
VALUES
(
  '65000000-0000-0000-0000-000000000001',
  '55000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta/',
  'Oferta sintética previa', '6 meses', 6, 100,
  'Requisito previo del titular', 'Perfil previo del titular', '[]'::jsonb,
  'Online', 'Certificado', '2027-01-01', '[]'::jsonb,
  'Resumen previo del titular', 'synced', 'fixture-prior', false,
  '{"fixture_case":"scheduled_alias_decision","chain":"holder"}'::jsonb
),
(
  '65000000-0000-0000-0000-000000000002',
  '55000000-0000-0000-0000-000000000002',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta-legacy/',
  'Oferta sintética histórica', '6 meses', 6, 100,
  'Requisito previo del alias', 'Perfil previo del alias', '[]'::jsonb,
  'Online', 'Certificado', '2027-01-01', '[]'::jsonb,
  'Resumen previo del alias', 'synced', 'fixture-prior', false,
  '{"fixture_case":"scheduled_alias_decision","chain":"ignored_alias"}'::jsonb
);

INSERT INTO public.courses (
  id, institution_id, name, slug, url, mode, duration, description_long,
  provider_used, is_mock_data, is_active, is_verified, updated_at
)
VALUES
(
  '75000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'Oferta sintética previa', 'fg2-scheduled-alias-holder',
  'https://synthetic-alias.example/programas/oferta/',
  'Online', '6 meses', 'Descripción previa del titular',
  'fixture-prior', false, false, false, '2026-12-01T00:00:00Z'
),
(
  '75000000-0000-0000-0000-000000000002',
  '25000000-0000-0000-0000-000000000001',
  'Oferta sintética histórica', 'fg2-scheduled-alias-ignored',
  'https://synthetic-alias.example/programas/oferta-legacy/',
  'Online', '6 meses', 'Descripción previa de la cadena alias',
  'fixture-prior', false, false, false, '2026-12-01T00:00:00Z'
);

INSERT INTO public.course_editorial_state (
  course_id, editorial_status, quality_status, manual_overrides,
  field_sources, manual_updated_at, manual_updated_by
)
VALUES
(
  '75000000-0000-0000-0000-000000000001', 'pending_review', 'pending',
  '{"name":"Título manual sintético preservado"}'::jsonb,
  '{"name":"manual_override"}'::jsonb,
  '2026-12-01T00:00:00Z', '30000000-0000-0000-0000-000000000001'
),
(
  '75000000-0000-0000-0000-000000000002', 'pending_review', 'pending',
  '{"name":"Título manual histórico del alias"}'::jsonb,
  '{"name":"manual_override"}'::jsonb,
  '2026-12-01T00:00:00Z', '30000000-0000-0000-0000-000000000001'
);

SELECT 'phase=scheduled_alias_seed|result=PASS|institution=synthetic|staging=2|cleansed=2|enriched=2|courses=2|provider=none' AS result;
