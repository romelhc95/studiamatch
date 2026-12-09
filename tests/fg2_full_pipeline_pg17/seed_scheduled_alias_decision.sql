\set ON_ERROR_STOP on

-- Config-only synthetic institution. The three staging records represent one
-- course identity through distinct URLs; the selected holder is explicit in
-- the versioned decision built from these rows after the seed commits.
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

INSERT INTO public.courses (
  id, institution_id, name, slug, url, mode, duration, description_long,
  provider_used, is_mock_data, is_active, is_verified, updated_at
)
VALUES (
  '75000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'Oferta sintética previa', 'fg2-scheduled-alias-offer',
  'https://synthetic-alias.example/programas/oferta/',
  'Online', '6 meses', 'Descripción sintética previa',
  'fixture-prior', false, false, false, '2026-12-01T00:00:00Z'
), (
  '75000000-0000-0000-0000-000000000002',
  '25000000-0000-0000-0000-000000000001',
  'Oferta sintética histórica A', 'fg2-scheduled-alias-offer-a',
  'https://synthetic-alias.example/programas/oferta/presentacion',
  'Online', '6 meses', 'Descripción sintética previa A',
  'fixture-prior', false, true, false, '2026-12-01T00:00:00Z'
), (
  '75000000-0000-0000-0000-000000000003',
  '25000000-0000-0000-0000-000000000001',
  'Oferta sintética histórica B', 'fg2-scheduled-alias-offer-b',
  'https://synthetic-alias.example/programas/oferta/beneficios',
  'Online', '6 meses', 'Descripción sintética previa B',
  'fixture-prior', false, true, false, '2026-12-01T00:00:00Z'
);

INSERT INTO public.staging_raw (
  id, institution_id, url, raw_name, raw_description, raw_html, status,
  content_hash, effective_url, canonical_url, metadata
)
SELECT
  ('45000000-0000-0000-0000-' || lpad(n::text, 12, '0'))::uuid,
  '25000000-0000-0000-0000-000000000001'::uuid,
  CASE n
    WHEN 1 THEN 'https://synthetic-alias.example/programas/oferta'
    WHEN 2 THEN 'https://synthetic-alias.example/programas/oferta-legacy-a'
    ELSE 'https://synthetic-alias.example/programas/oferta-legacy-b'
  END,
  'Oferta sintética previa', 'Descripción sintética previa',
  '<html><body><h1>Oferta sintética previa</h1></body></html>',
  'processed',
  encode(digest('<html><body><h1>Oferta sintética previa</h1></body></html>', 'sha256'), 'hex'),
  'https://synthetic-alias.example/programas/oferta',
  'https://synthetic-alias.example/programas/oferta',
  jsonb_build_object('fixture_case', 'scheduled_alias_decision', 'ordinal', n)
FROM generate_series(1, 3) AS g(n);

INSERT INTO public.cleansed_programs (
  id, staging_id, institution_id, url, effective_url, canonical_url,
  clean_name, clean_description, modality, status, metadata
)
VALUES (
  '55000000-0000-0000-0000-000000000001',
  '45000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta/',
  'https://synthetic-alias.example/programas/oferta',
  'https://synthetic-alias.example/programas/oferta',
  'Oferta sintética previa', 'Descripción sintética previa', 'Online', 'pending',
  '{"fixture_case":"scheduled_alias_decision"}'::jsonb
);

INSERT INTO public.enriched_programs (
  id, cleansed_id, institution_id, url, official_name, duration_text,
  duration_months, total_cost_est, requirements, graduate_profile,
  curriculum_summary, modality, degree_type, start_date, categories,
  ai_summary, status, provider_used, is_mock_data, metadata
)
VALUES (
  '65000000-0000-0000-0000-000000000001',
  '55000000-0000-0000-0000-000000000001',
  '25000000-0000-0000-0000-000000000001',
  'https://synthetic-alias.example/programas/oferta/',
  'Oferta sintética previa', '6 meses', 6, 100,
  'Requisito sintético previo', 'Perfil sintético previo', '[]'::jsonb,
  'Online', 'Certificado', '2027-01-01', '[]'::jsonb,
  'Resumen sintético previo', 'synced', 'fixture-prior', false,
  '{"fixture_case":"scheduled_alias_decision"}'::jsonb
);

INSERT INTO public.course_editorial_state (
  course_id, editorial_status, quality_status, manual_overrides,
  field_sources, manual_updated_at, manual_updated_by
)
VALUES (
  '75000000-0000-0000-0000-000000000001',
  'pending_review', 'pending',
  '{"name":"Título manual sintético preservado"}'::jsonb,
  '{"name":"manual_override"}'::jsonb,
  '2026-12-01T00:00:00Z',
  '30000000-0000-0000-0000-000000000001'
);

SELECT 'phase=scheduled_alias_seed|result=PASS|institution=synthetic|staging=3|provider=none' AS result;
