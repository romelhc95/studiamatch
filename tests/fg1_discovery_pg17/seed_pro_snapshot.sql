\set ON_ERROR_STOP on

INSERT INTO public.institutions (id, name, slug, website_url, status, type) VALUES
('9ec85305-64a6-4ea0-9d0a-1828e7b477aa', 'Universidad de Lima', 'universidad-de-lima', 'https://www.ulima.edu.pe/', 'Activa', 'Univ'),
('a4fd99a6-d161-4854-bdc8-6b5f1bd8163e', 'Universidad del Pacífico', 'universidad-del-pacifico', 'https://www.up.edu.pe/', 'Activa', 'Univ'),
('a7a77d2a-0b13-4dab-921f-707234cb0344', 'IDAT', 'idat', 'https://www.idat.edu.pe/', 'Activa', 'Inst'),
('1adeb662-b861-4e93-8245-335a619d701c', 'SENATI', 'senati', 'https://www.senati.edu.pe/', 'Activa', 'Inst'),
('19c4ec63-aca5-499d-b581-be1672e2fdf8', 'UPC', 'upc', 'https://www.upc.edu.pe/', 'Activa', 'Univ'),
('1f376ef7-fc40-49e4-b4dd-b0cc89fe7211', 'USIL', 'usil', 'https://www.usil.edu.pe/', 'Activa', 'Univ'),
('7dc17e61-b06f-4383-b076-6669be2f483c', 'Universidad Continental', 'universidad-continental', 'https://ucontinental.edu.pe/', 'Activa', 'Univ'),
('6c86caf1-e62f-4c9a-bdb7-e8811c352a6e', 'UTP', 'utp', 'https://www.utp.edu.pe/', 'Activa', 'Univ'),
('312d1aa3-69f2-4a46-87de-3f4f8f2d1352', 'UNMSM', 'unmsm', 'https://unmsm.edu.pe/', 'Activa', 'Univ'),
('2647058e-070a-4fa4-a4a0-e2ed69600cb7', 'UNI', 'uni', 'https://www.uni.edu.pe/', 'Activa', 'Univ');

INSERT INTO public.institution_site_profiles (
  institution_id, site_type, discovery_mode, seed_urls,
  profile_status, discovery_enabled, pipeline_enabled, production_enabled,
  circuit_open, diagnostic_status, diagnostic_observed, diagnostic_suggested,
  diagnostic_provenance, allowed_resource_origins
) VALUES
('9ec85305-64a6-4ea0-9d0a-1828e7b477aa', 'traditional_ssr', 'hardcoded_urls', (SELECT jsonb_agg('https://seed-fixture.invalid/' || n) FROM generate_series(1,101) n), 'active', true, true, true, false, 'not_requested', '{}', '{}', '{}', '[]'),
('a4fd99a6-d161-4854-bdc8-6b5f1bd8163e', 'traditional_ssr', 'hardcoded_urls', '[]', 'active', true, true, false, false, 'not_requested', '{}', '{}', '{}', '[]'),
('a7a77d2a-0b13-4dab-921f-707234cb0344', 'spa_js_heavy', 'hardcoded_urls', '[]', 'active', true, true, true, false, 'not_requested', '{}', '{}', '{}', '[]'),
('1adeb662-b861-4e93-8245-335a619d701c', 'traditional_ssr', 'hardcoded_urls', '[]', 'active', true, true, false, false, 'not_requested', '{}', '{}', '{}', '[]'),
('19c4ec63-aca5-499d-b581-be1672e2fdf8', 'spa_js_heavy', 'hardcoded_urls', '[]', 'active', true, true, true, false, 'not_requested', '{}', '{}', '{}', '[]'),
('1f376ef7-fc40-49e4-b4dd-b0cc89fe7211', 'traditional_ssr', 'hardcoded_urls', '[]', 'active', true, true, true, false, 'not_requested', '{}', '{}', '{}', '[]'),
('7dc17e61-b06f-4383-b076-6669be2f483c', 'traditional_ssr', 'hardcoded_urls', '[]', 'active', false, false, false, false, 'not_requested', '{}', '{}', '{}', '[]'),
('6c86caf1-e62f-4c9a-bdb7-e8811c352a6e', 'traditional_ssr', 'sitemap_bfs', (SELECT jsonb_agg('https://seed-fixture.invalid/utp/' || n) FROM generate_series(1,4) n), 'active', false, false, false, false, 'not_requested', '{}', '{}', '{}', '[]'),
('312d1aa3-69f2-4a46-87de-3f4f8f2d1352', 'traditional_ssr', 'hardcoded_urls', '[]', 'active', true, true, false, false, 'not_requested', '{}', '{}', '{}', '[]'),
('2647058e-070a-4fa4-a4a0-e2ed69600cb7', 'traditional_ssr', 'sitemap_bfs', '[]', 'active', false, false, false, false, 'not_requested', '{}', '{}', '{}', '[]');

DO $$
BEGIN
  IF (SELECT count(*) FROM public.institutions) <> 10
     OR (SELECT count(*) FROM public.institution_site_profiles) <> 10
     OR (SELECT jsonb_array_length(seed_urls) FROM public.institution_site_profiles WHERE institution_id='9ec85305-64a6-4ea0-9d0a-1828e7b477aa') <> 101
     OR (SELECT jsonb_array_length(seed_urls) FROM public.institution_site_profiles WHERE institution_id='6c86caf1-e62f-4c9a-bdb7-e8811c352a6e') <> 4 THEN
    RAISE EXCEPTION 'fg1_pro_snapshot_seed_mismatch';
  END IF;
END
$$;
