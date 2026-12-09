ALTER TABLE public.staging_raw
    ADD COLUMN fg2_sitemap_pending_receipt jsonb
    CHECK (
        fg2_sitemap_pending_receipt IS NULL
        OR jsonb_typeof(fg2_sitemap_pending_receipt) = 'object'
    );

COMMENT ON COLUMN public.staging_raw.fg2_sitemap_pending_receipt IS
    'Scheduled sitemap receipt written atomically with a pending staging promotion.';
