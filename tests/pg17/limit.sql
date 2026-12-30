-- Solo ensayo efímero. El turno siguiente debe priorizar el origen aún sin visita.
BEGIN;
SET LOCAL search_path=catalogo_privado,pg_catalog;
DO $$ BEGIN
  EXECUTE replace(pg_get_functiondef('routine_step(text,jsonb)'::regprocedure),
    'clock_timestamp()', 'current_setting(''qa.t'')::timestamptz');
END $$;
ALTER TABLE routine_run ALTER COLUMN began SET DEFAULT current_setting('qa.t')::timestamptz;
INSERT INTO routine_source(origin,seed,directory,rules,enabled,until_at,daily,spacing)
 SELECT u,u||'/index',true,'[]',true,'2090-01-01',1,2 FROM
 (SELECT 'https://s'||i||'.invalid' u FROM generate_series(1,@N) i) x;
INSERT INTO flow_control(station,max_attempts,budget) VALUES ('FG1',1,1) ON CONFLICT DO NOTHING;
DO $$
DECLARE t timestamptz:='2029-01-01 09:00-05'; a jsonb; b jsonb; r jsonb; id text;
BEGIN
  FOR turn IN 1..2 LOOP
    PERFORM set_config('qa.t',t::text,true);
    IF turn=1 THEN
      UPDATE flow_control SET maintenance=true,requested_at=t WHERE station='FG1';
      a:=routine_step('poll','{"station":"FG1"}');
      IF a->>'slot' IS DISTINCT FROM 'admin' THEN RAISE EXCEPTION 'admin'; END IF;
    ELSE
      a:='{"slot":null,"run":"9002"}';
    END IF;
    id:=a->>'run';
    FOR j IN 1..100 LOOP
      IF turn=1 AND j>1 AND j%10=1 THEN
        PERFORM routine_step('park',a||jsonb_build_object('station','FG1','seq',j));
        t:=t+interval '1 minute';
        PERFORM set_config('qa.t',t::text,true);
        a:=routine_step('poll','{"station":"FG1"}');
        IF a->>'run' IS DISTINCT FROM id THEN RAISE EXCEPTION 'cursor'; END IF;
      END IF;
      a:=a||jsonb_build_object('station','FG1','seq',j);
      b:=routine_step('take',a);
      IF b='null' THEN EXIT; END IF;
      IF turn=2 AND j=1 AND @N=101 AND EXISTS(
        SELECT FROM routine_run WHERE execution<>id AND address=b->>'url') THEN RAISE EXCEPTION 'inanición'; END IF;
      r:=routine_step('finish',a||jsonb_build_object('job',b->>'job','data','{"status":503}'::jsonb));
      IF (r?'closed')<>(j=100) OR (j=100 AND r->'closed' IS DISTINCT FROM 'true'::jsonb)
        THEN RAISE EXCEPTION 'acuse'; END IF;
    END LOOP;
    IF NOT EXISTS(SELECT FROM routine_execution e JOIN flow_control f ON f.ticket=e.execution AND f.station=e.station
      WHERE e.execution=id AND e.ended=f.completed_at AND e.reconciliation IS NULL)
      OR (SELECT count(DISTINCT address) FROM routine_run WHERE execution=id AND finished IS NOT NULL)<>least(@N,100)
      THEN RAISE EXCEPTION 'cierre %',turn; END IF;
    t:=t+interval '1 day';
  END LOOP;
  IF (SELECT count(DISTINCT address) FROM routine_run)<>@N THEN RAISE EXCEPTION 'cobertura'; END IF;
END $$;
SELECT 'limit',@N,count(*) FROM routine_execution WHERE ended IS NOT NULL;
ROLLBACK;
