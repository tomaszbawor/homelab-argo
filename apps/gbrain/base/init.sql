\getenv app_password APP_PASSWORD
CREATE ROLE gbrain LOGIN BYPASSRLS PASSWORD :'app_password';
CREATE DATABASE gbrain OWNER gbrain;
\connect gbrain
CREATE EXTENSION vector;
CREATE EXTENSION pg_trgm;
CREATE EXTENSION pgcrypto;
CREATE EXTENSION btree_gin;

-- GBrain migration 35 requires the cluster administrator to install the event
-- trigger. The function remains owned by the app for later schema migrations.
SET ROLE gbrain;
CREATE FUNCTION public.auto_enable_rls() RETURNS event_trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
DECLARE
  item record;
BEGIN
  FOR item IN SELECT * FROM pg_event_trigger_ddl_commands()
              WHERE object_type = 'table' AND schema_name = 'public'
  LOOP
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', item.object_identity);
  END LOOP;
END;
$$;
RESET ROLE;
CREATE EVENT TRIGGER auto_rls_on_create_table ON ddl_command_end
  WHEN TAG IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
  EXECUTE FUNCTION public.auto_enable_rls();
