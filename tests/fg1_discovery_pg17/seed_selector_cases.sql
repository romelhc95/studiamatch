\set ON_ERROR_STOP on
INSERT INTO public.institutions (id, name, slug, website_url, status, type) VALUES
('31000000-0000-0000-0000-000000000001', 'Reviewed Fixture', 'reviewed-fixture', 'https://reviewed.example.edu.pe/', 'Activa', 'Univ'),
('31000000-0000-0000-0000-000000000002', 'Disabled Fixture', 'disabled-fixture', 'https://disabled.example.edu.pe/', 'Activa', 'Univ'),
('31000000-0000-0000-0000-000000000003', 'Invalid Fixture', 'invalid-fixture', 'https://invalid.example.edu.pe/', 'Activa', 'Univ'),
('31000000-0000-0000-0000-000000000004', 'Circuit Fixture', 'circuit-fixture', 'https://circuit.example.edu.pe/', 'Activa', 'Univ');
INSERT INTO public.institution_site_profiles (
  institution_id, profile_status, site_type, discovery_mode, seed_urls,
  discovery_enabled, pipeline_enabled, production_enabled, circuit_open,
  circuit_opened_at
) VALUES
('31000000-0000-0000-0000-000000000001', 'active', 'traditional_ssr', 'sitemap_bfs', '["https://reviewed.example.edu.pe/sitemap.xml"]', true, true, false, false, NULL),
('31000000-0000-0000-0000-000000000002', 'active', 'traditional_ssr', 'sitemap_bfs', '["https://disabled.example.edu.pe/sitemap.xml"]', false, false, false, false, NULL),
('31000000-0000-0000-0000-000000000003', 'active', 'traditional_ssr', 'hardcoded_urls', '[]', true, true, false, false, NULL),
('31000000-0000-0000-0000-000000000004', 'active', 'traditional_ssr', 'sitemap_bfs', '["https://circuit.example.edu.pe/sitemap.xml"]', true, true, false, true, now() - interval '1 minute');
