-- Only this role can be used by the viewer. Keep the underlying GBrain tables
-- protected by RLS. The views run as the owner of the source tables.
\getenv reader_password READER_PASSWORD
BEGIN;
SELECT 'CREATE ROLE gbrain_viewer LOGIN' WHERE NOT EXISTS (
  SELECT FROM pg_roles WHERE rolname = 'gbrain_viewer'
) \gexec
ALTER ROLE gbrain_viewer PASSWORD :'reader_password';
ALTER ROLE gbrain_viewer SET default_transaction_read_only = on;
CREATE SCHEMA IF NOT EXISTS webui AUTHORIZATION gbrain;
SET LOCAL ROLE gbrain;
CREATE OR REPLACE VIEW webui.pages WITH (security_barrier) AS
  SELECT id, source_id, slug, type, title, created_at, updated_at, deleted_at, compiled_truth
  FROM public.pages p WHERE source_id = 'default' AND deleted_at IS NULL
    AND page_readers IS NULL AND NOT EXISTS (
      SELECT FROM public.tags t WHERE t.page_id = p.id AND t.tag = 'brain-map'
    );
CREATE OR REPLACE VIEW webui.sources AS
  SELECT id, name FROM public.sources WHERE id = 'default';
CREATE OR REPLACE VIEW webui.tags AS
  SELECT page_id, tag FROM public.tags JOIN webui.pages p ON p.id = page_id;
CREATE OR REPLACE VIEW webui.links AS
  SELECT l.id, from_page_id, to_page_id, link_type, link_source
  FROM public.links l JOIN webui.pages a ON a.id = from_page_id
  JOIN webui.pages b ON b.id = to_page_id;
CREATE OR REPLACE VIEW webui.content_chunks AS
  SELECT c.id, page_id, embedding FROM public.content_chunks c
  JOIN webui.pages p ON p.id = page_id WHERE retired_generation IS NULL;
CREATE OR REPLACE VIEW webui.page_versions AS
  SELECT v.id, page_id, snapshot_at, v.compiled_truth FROM public.page_versions v
  JOIN webui.pages p ON p.id = page_id;
GRANT USAGE ON SCHEMA webui TO gbrain_viewer;
GRANT SELECT ON webui.pages, webui.tags, webui.sources, webui.links,
  webui.content_chunks, webui.page_versions TO gbrain_viewer;
COMMIT;
