CREATE TABLE public.fg2_sitemap_windows (
    id uuid PRIMARY KEY REFERENCES public.institutions(id) ON DELETE CASCADE,
    state jsonb CHECK (state IS NULL OR jsonb_typeof(state) = 'object')
);
ALTER TABLE public.fg2_sitemap_windows ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.fg2_sitemap_windows FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON public.fg2_sitemap_windows TO service_role;
CREATE POLICY fg2_sitemap_windows_service ON public.fg2_sitemap_windows
    FOR ALL TO service_role USING (true) WITH CHECK (true);
