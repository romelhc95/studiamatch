"""Only synthetic fixtures. Run through h1.sh, never against an existing cluster."""
import os
from pathlib import Path
import sys
import time
from concurrent.futures import ThreadPoolExecutor
import unittest
from uuid import UUID

import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.h1.runner import Response, Target, execute, digest
from scripts.h1.postgres import Store


def connect(runner=False):
    path = Path(os.environ['PGHOST'])
    assert path.parent == Path('/tmp') and path.name.startswith('ca1.') and (path/'data/postmaster.pid').exists()
    c = psycopg2.connect(host=str(path), dbname='h1_disposable', port=55417)
    if runner:
        with c, c.cursor() as cursor:
            cursor.execute('SET ROLE lab_h1')
    return c


def sql(c, query, *params):
    with c, c.cursor() as cursor:
        cursor.execute(query, params)
        if cursor.description:
            return cursor.fetchone()


def target(i=1, school=500):
    return Target(str(UUID(int=school)), f'https://campus.invalid/test-{i}', str(UUID(int=i)))


def discovery(t):
    return Target(t.institution, 'https://campus.invalid/catalog')


def card(t, date='2032-01-01'):
    return dict(id=t.course, url=t.url, institution_id=t.institution, start_date=date)


def answer(t):
    return Response(200, card(t))


def inventory(t):
    return Response(200, dict(institution_id=t.institution, origin=t.origin))


def ingest(t):
    return Response(200, dict(**card(t), category_id=str(UUID(int=800)), name='Synthetic course',
                              slug=t.url.split('/')[-1], mode='virtual', duration='8 horas', verified=True))


def decision(c, course, state):
    with c.cursor() as cursor:
        cursor.execute("""SET LOCAL ROLE authenticated;
          SET LOCAL "request.jwt.claim.sub"='10000000-0000-4000-8000-000000000001';
          SET LOCAL "request.jwt.claim.aal"='aal2';
          SELECT public.fixture_transition(%s,%s)""", (course, state))


class CA1(unittest.TestCase):
    def setUp(self):
        self.admin = connect()
        self.addCleanup(self.admin.close)
        self.db = Store(connect(True))
        self.addCleanup(self.db.db.close)
        self.q("""TRUNCATE h1.observation,h1.receipt,h1.attempt,h1.run,h1.profile,
                   public.course_editorial_audit,public.course_editorial_state,public.courses;
                   UPDATE h1.control SET paused=true,pipeline_ready=false,station=NULL,tick='2030-01-01Z'""")
        self.t = target()
        self.calls = []

    def q(self, query, *args):
        return sql(self.admin, query, *args)

    def advance(self, seconds):
        self.q("UPDATE h1.control SET tick=tick+%s * interval '1 second'", seconds)

    def station(self, name):
        self.q('UPDATE h1.control SET pipeline_ready=true,paused=false,station=%s', name)

    def go(self, stage, batch, items, fake, expected='completed', **opts):
        def fetch(t):
            self.calls.append(t)
            return fake(t)
        result = execute(stage, batch, items, db=self.db, transport=fetch, sleep=self.advance,
                         enabled=True, **opts)
        self.assertEqual(result['state'], expected, result)
        self.assertEqual(result['batch'], digest(batch))
        return result['outcomes']

    def approved(self):
        self.station('FG1')
        self.go('FG1', 'seed', [discovery(self.t)], inventory)
        self.q("UPDATE h1.profile SET profile_status='approved',pipeline_enabled=true")
        self.station('FG2')

    def published(self, items=None):
        items = items or [self.t]
        self.approved()
        self.go('FG2', 'courses', items, ingest)
        with self.admin:
            for t in items:
                decision(self.admin, t.course, 'published')
        self.station('FG3')

    def observe(self, batch, code, outcome, state='completed'):
        fn = code if callable(code) else lambda _: Response(code)
        self.assertEqual(self.go('FG3', batch, [self.t], fn, state), {outcome: 1})

    def flags(self):
        return self.q("""SELECT is_active,last_404_at IS NOT NULL,
                 EXISTS(SELECT FROM h1.visible),EXISTS(SELECT FROM h1.reviewable)
                 FROM public.courses WHERE id=%s""", self.t.course)

    def test_disabled_and_preflight(self):
        for stage in ('FG1','FG2','FG3'):
            self.assertEqual(execute(stage,'x',[])['state'], 'paused')
            self.assertEqual(execute(stage,'x',[],enabled=True)['state'], 'blocked')
            self.station(stage)
            items = [discovery(self.t) if stage == 'FG1' else self.t]
            self.go(stage,'x',items,answer,'preflight-only',preflight=True)
            self.go(stage,'x',[],answer,'skipped')
            self.q('UPDATE h1.control SET paused=true')
            self.go(stage,'x',items,answer,'paused')
            self.q('UPDATE h1.control SET pipeline_ready=false,paused=false')
            self.go(stage,'x',items,answer,'blocked')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.q('SELECT count(*) FROM h1.run'), (0,))

    def test_inventory_and_exclusion(self):
        self.station('FG1')
        item = [discovery(self.t)]
        self.assertEqual(self.go('FG1','one',item,inventory), {'inventoried':1})
        self.go('FG1','one',item,inventory,'replayed')
        self.assertEqual(self.go('FG1','again',item,inventory), {'unchanged':1})
        self.assertEqual(self.q('SELECT profile_status,discovery_enabled,pipeline_enabled,production_enabled FROM h1.profile'),
                         ('pending_review',False,False,False))
        self.station('FG2')
        self.go('FG2','new',[self.t],ingest,'skipped')
        self.assertEqual(len(self.calls),2)
        self.go('FG2','one',[self.t],ingest,'conflict')
        self.assertEqual(self.q('SELECT count(*) FROM public.courses'),(0,))

    def test_h2_replay_and_manual(self):
        self.approved()
        self.go('FG2','a',[self.t],ingest)
        self.q("""UPDATE public.course_editorial_state SET manual_overrides='{"name":"Manual"}'""")
        before = self.q('SELECT version,(SELECT count(*) FROM public.course_editorial_audit) FROM public.course_editorial_state')
        self.go('FG2','a',[self.t],ingest,'replayed')
        self.assertEqual(self.go('FG2','b',[self.t],ingest), {'unchanged':1})
        self.assertEqual(self.q('SELECT version,(SELECT count(*) FROM public.course_editorial_audit) FROM public.course_editorial_state'),before)
        self.go('FG2','changed',[self.t],lambda t:Response(200,{**ingest(t).card,'name':'New'}))
        self.assertEqual(self.q("SELECT editorial_status,manual_overrides->>'name',field_sources->>'name' FROM public.course_editorial_state"),
                         ('pending_review','Manual','manual'))
        self.station('FG3')
        self.observe('c',answer,'review_only')
        self.assertEqual(self.flags(),(True,False,False,True))

    def test_grace_before_at_after_and_no_resurrection(self):
        self.published()
        self.observe('live',answer,'verified')
        self.assertEqual(self.flags(),(True,False,True,True))
        self.advance(1)
        self.observe('first',404,'grace_started')
        self.assertEqual(self.flags(),(True,True,False,False))
        self.advance(259199)
        self.observe('less',410,'grace_pending')
        self.advance(1)
        self.observe('equal',404,'grace_pending')
        self.assertEqual(self.flags(),(True,True,False,False))
        self.advance(1)
        self.observe('after',410,'withdrawn')
        self.go('FG3','after',[self.t],answer,'replayed')
        self.advance(1)
        self.observe('again',answer,'inactive','incomplete')
        self.station('FG2')
        self.go('FG2','again2',[self.t],ingest,'skipped')
        self.assertEqual(self.flags(),(False,True,False,False))
        self.assertEqual(self.q("SELECT count(*) FROM h1.receipt WHERE outcome='withdrawn'"),(1,))

    def test_recovery_and_incident(self):
        self.published()
        self.observe('a',503,'inconclusive','incomplete')
        self.assertEqual(self.flags(),(True,False,False,False))
        self.advance(1)
        self.observe('b',410,'grace_started')
        self.advance(259201)
        for i, fail in enumerate((503, 403, 204, 0, lambda t:answer(target(2)))):
            self.advance(1)
            self.observe(str(i),fail,'inconclusive','incomplete')
            self.assertEqual(self.flags(),(True,True,False,False))
        self.advance(1)
        self.observe('c',answer,'recovered')
        self.assertEqual(self.flags(),(True,False,True,True))
        self.advance(1)
        self.observe('d',404,'grace_started')
        self.assertTrue(self.flags()[0])

    def test_edition_expiry_and_new_date(self):
        self.published()
        self.advance(800*86400)
        self.observe('old',answer,'verified')
        self.assertEqual(self.flags(),(True,False,False,True))
        self.station('FG2')
        self.go('FG2','new',[self.t],lambda t:Response(200,{**ingest(t).card,'start_date':'2035-01-01'}))
        self.station('FG3')
        self.advance(1)
        self.observe('new-date',lambda t: Response(200,card(t,'2035-01-01')),'verified')
        self.assertEqual(self.flags(),(True,False,False,True))
        self.assertEqual(self.q("SELECT published_editorial_values->>'start_date' FROM public.course_editorial_state"), ('2032-01-01',))

    def test_contention_between_stations(self):
        self.approved()
        other = connect(True)
        self.addCleanup(other.close)
        with self.db.exclusive('FG2'):
            for stage in ('FG1','FG2','FG3'):
                result = execute(stage, 'busy', [], db=Store(other), transport=answer, sleep=self.advance, enabled=True)
                self.assertEqual(result['state'],'busy')
        self.go('FG2','ok',[self.t],ingest)

    def test_revocation_while_fg3_waits_on_row(self):
        self.published()
        self.observe('first',404,'grace_started')
        self.advance(259201)
        editor = connect()
        self.addCleanup(editor.close)
        decision(editor,self.t.course,'pending_review')
        # The application sees the prior committed state and then blocks on the
        # real editorial row. Release only after proving that exact wait.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.observe,'race',410,'stale','incomplete')
            deadline = time.monotonic()+3
            try:
                while not self.q('SELECT %s=ANY(pg_blocking_pids(%s))',
                                 editor.get_backend_pid(),self.db.db.get_backend_pid())[0]:
                    self.assertLess(time.monotonic(),deadline)
                    time.sleep(0.01)
            finally:
                editor.commit()
            pending.result()
        self.assertEqual(self.flags(),(True,True,False,False))
        self.advance(1)
        self.observe('post',answer,'review_only')
        self.assertEqual(self.flags(),(True,True,False,True))
        self.assertEqual(self.q("SELECT count(*) FROM public.course_editorial_audit WHERE action='published'"),(1,))

    def test_revoke_profile_and_wrong_card(self):
        self.approved()
        self.go('FG2','bad',[self.t],lambda _:ingest(target(2)),'invalid')
        def revoke(t):
            self.q('UPDATE h1.profile SET pipeline_enabled=false')
            return ingest(t)
        self.assertEqual(self.go('FG2','race',[self.t],revoke,'incomplete'),{'stale':1})
        self.assertEqual(self.q('SELECT count(*) FROM public.courses'),(0,))

    def test_stop_and_resume_checkpoint(self):
        self.approved()
        targets = [target(),target(2)]
        def halt(t):
            if t == targets[1]:
                self.q('UPDATE h1.control SET paused=true')
            return ingest(t)
        self.go('FG2','resume',targets,halt,'paused')
        self.assertEqual(self.q('SELECT count(*) FROM public.courses'),(1,))
        self.station('FG2')
        self.db.db.close()
        self.db = Store(connect(True))
        self.addCleanup(self.db.db.close)
        self.go('FG2','resume',targets,ingest)
        self.assertEqual(self.calls[1:], targets + targets[1:])
        self.assertEqual(self.q('SELECT count(*) FROM public.course_editorial_audit'),(2,))
        self.assertEqual(self.q('SELECT count(*) FROM h1.attempt WHERE batch=%s',digest('resume')),(3,))
        self.go('FG2','resume',targets,ingest,'replayed')

    def test_no_retry_after_uncertain_commit(self):
        self.approved()
        original = self.db.apply
        def lose(*args):
            original(*args)
            raise ConnectionError()
        self.db.apply = lose
        self.go('FG2','lost',[self.t],ingest,'uncertain')
        other = Store(connect(True))
        self.addCleanup(other.db.close)
        self.db = other
        self.assertEqual(other.completed(digest('lost'),self.t),('ingested',))
        self.go('FG2','lost',[self.t],ingest,'replayed')
        self.assertEqual(self.calls.count(self.t),1)
        self.assertEqual(self.q('SELECT count(*) FROM public.course_editorial_audit'),(1,))

    def test_circuit_bounded_and_shared_quota(self):
        self.approved()
        items = [target(i) for i in range(1,11)]
        self.go('FG2','wide',items+[target(11)],ingest,'invalid')
        self.go('FG2','dup',items+[items[0]],ingest,'invalid')
        self.go('FG2','forbidden',items,lambda _: Response(403),'source-stopped')
        self.assertEqual(self.calls[1:],items[:1])
        self.go('FG2','redirect',items,lambda _:Response(302),'source-stopped')
        self.go('FG2','defer',items,lambda _:Response(429,retry_after=31),'deferred')
        attempts = {}
        def third(t):
            attempts[t] = attempts.get(t,0)+1
            if attempts[t] == 1:
                raise TimeoutError()
            return Response(503,retry_after=7) if attempts[t] == 2 else ingest(t)
        self.go('FG2','cap',items,third,'quota')
        self.go('FG2','cap',items,third,'quota')
        self.assertEqual(sum(attempts.values()),20)
        self.assertEqual(max(attempts.values()),3)
        self.assertEqual(self.q('SELECT count(*) FROM public.courses'),(6,))
        self.assertEqual(self.q("""SELECT count(*) FROM (
            SELECT sent,lag(resume_at) over(order by sent) due FROM h1.attempt WHERE batch=%s
            ) x WHERE sent < due""", digest('cap')), (0,))

    def test_pending_network_receipt_stays_blocked(self):
        self.approved()
        def lost(t):
            raise ConnectionError()
        self.go('FG2','cut',[self.t],lost,'uncertain')
        self.go('FG2','cut',[self.t],ingest,'uncertain')
        self.assertEqual(self.calls.count(self.t),1)
        self.assertEqual(self.q('SELECT count(*) FROM public.courses'),(0,))

    def test_alert_holds_removal(self):
        items=[target(i) for i in (1,2,3)]
        self.published(items)
        self.observe('first',410,'grace_started')
        self.advance(259201)
        def outage(t):
            return Response(404 if t==self.t else 503)
        result=self.go('FG3','alarm',items,outage,'incomplete')
        self.assertEqual(result,{'held':1,'inconclusive':2})
        self.assertEqual(self.flags(),(True,True,False,False))

    def test_atomic_failure_at_receipt(self):
        self.published()
        self.observe('first',404,'grace_started')
        self.advance(259201)
        self.q("ALTER TABLE h1.receipt ADD CONSTRAINT simulated_failure CHECK (outcome <> 'withdrawn')")
        try:
            self.observe_failure()
        finally:
            self.q('ALTER TABLE h1.receipt DROP CONSTRAINT simulated_failure')
        self.assertEqual(self.flags(),(True,True,False,False))
        self.assertEqual(self.q('SELECT batch FROM h1.observation'),(digest('first'),))
        self.assertEqual(self.q('SELECT count(*) FROM h1.receipt WHERE batch=%s',digest('failure')),(0,))

    def observe_failure(self):
        self.go('FG3','failure',[self.t],lambda _:Response(410),'uncertain')

    def test_acl(self):
        self.assertEqual(self.q("""SELECT bool_and(NOT has_function_privilege(r, p.oid,'EXECUTE'))
          FROM pg_proc p CROSS JOIN unnest(ARRAY['anon','authenticated','service_role']) r
          WHERE p.pronamespace='h1'::regnamespace"""),(True,))
        self.assertEqual(self.q("""SELECT rolsuper,rolcanlogin,rolbypassrls,
          has_table_privilege(rolname,'public.course_editorial_state','UPDATE'),
          has_column_privilege(rolname,'public.courses','is_active','UPDATE'),
          has_table_privilege(rolname,'h1.control','UPDATE')
          FROM pg_roles WHERE rolname='lab_h1'"""), (False,)*6)
        with self.assertRaises(psycopg2.errors.InsufficientPrivilege):
            sql(self.db.db,"UPDATE h1.profile SET pipeline_enabled=true")

    def test_pause_fg3_between_probe_and_commit(self):
        self.published()
        self.observe('a',410,'grace_started')
        self.advance(259201)
        def stop(t):
            self.q('UPDATE h1.control SET paused=true')
            return Response(404)
        self.go('FG3','b',[self.t],stop,'paused')
        self.assertEqual(self.flags(),(True,True,False,False))
        self.station('FG3')
        self.observe('b',answer,'recovered')
        self.assertEqual(self.flags(),(True,False,True,True))
        self.assertEqual(self.q('SELECT count(*) FROM h1.attempt WHERE batch=%s',digest('b')),(2,))

    def test_changed_url_503_then_first_404(self):
        self.published()
        self.observe('A',410,'grace_started')
        self.advance(259201)
        self.t = Target(self.t.institution,'https://campus.invalid/b',self.t.course)
        self.q('UPDATE public.courses SET url=%s WHERE id=%s', self.t.url, self.t.course)
        editorial = self.q('SELECT to_jsonb(s) FROM public.course_editorial_state s')
        self.observe('B-outage',503,'inconclusive','incomplete')
        self.assertEqual(self.q('SELECT location,status FROM h1.observation'), (self.t.url,503))
        self.advance(1)
        self.observe('B-first',404,'grace_started')
        self.assertEqual(self.q('SELECT is_active,last_404_at=tick FROM public.courses CROSS JOIN h1.control'),
                         (True,True))
        self.assertEqual(self.q('SELECT to_jsonb(s) FROM public.course_editorial_state s'),editorial)
        self.advance(259199)
        self.observe('B-before',410,'grace_pending')
        self.advance(1)
        self.observe('B-at',404,'grace_pending')
        self.assertEqual(self.flags(),(True,True,False,False))
        self.advance(1)
        self.go('FG3','B-at',[self.t],answer,'replayed')
        self.assertTrue(self.flags()[0])
        self.observe('B-after',410,'withdrawn')
        self.assertEqual(self.flags(),(False,True,False,False))
        self.assertEqual(self.q('SELECT to_jsonb(s) FROM public.course_editorial_state s'),editorial)
        self.assertEqual(self.q("SELECT count(*) FROM h1.receipt WHERE outcome='withdrawn'"),(1,))

    def first_b_failure(self, boundary):
        self.published()
        self.observe('first-a',410,'grace_started')
        initial = self.q('SELECT tick FROM h1.control')[0]
        self.t = Target(self.t.institution,'https://campus.invalid/b',self.t.course)
        self.q('UPDATE public.courses SET url=%s',self.t.url)
        self.advance(1)
        self.observe('outage-b',503,'inconclusive','incomplete')
        self.assertEqual(self.q('SELECT last_404_at,last_404_url FROM public.courses'),(initial,target().url))
        elapsed = (self.q('SELECT tick FROM h1.control')[0]-initial).total_seconds()
        self.advance(boundary - elapsed)
        self.observe('first-b',404,'grace_started')
        self.assertEqual(self.q('SELECT is_active,last_404_at=tick,last_404_url=url FROM public.courses CROSS JOIN h1.control'),
                         (True,True,True))

    def test_b_before_a_boundary(self):
        self.first_b_failure(259199)

    def test_b_at_a_boundary(self):
        self.first_b_failure(259200)

    def test_b_after_a_boundary(self):
        self.first_b_failure(259201)

    def test_same_url_outage_preserves_incident(self):
        self.published()
        self.observe('first',404,'grace_started')
        initial = self.q('SELECT last_404_at FROM public.courses')
        self.advance(259201)
        self.observe('outage',503,'inconclusive','incomplete')
        self.assertEqual(self.q('SELECT last_404_at FROM public.courses'),initial)
        self.advance(1)
        self.observe('confirmed',410,'withdrawn')
        self.assertFalse(self.flags()[0])

    def test_incident_pair_atomic_and_recovery(self):
        self.published()
        def pair():
            return self.q('SELECT last_404_at,last_404_url FROM public.courses')
        def fail_receipt(batch, code, outcome):
            self.q('ALTER TABLE h1.receipt ADD CONSTRAINT fail_pair CHECK (outcome <> %s)',outcome)
            try:
                self.go('FG3',batch,[self.t],code,'uncertain')
            finally:
                self.q('ALTER TABLE h1.receipt DROP CONSTRAINT fail_pair')
            self.assertEqual(self.q('SELECT count(*) FROM h1.receipt WHERE batch=%s',digest(batch)),(0,))
        fail_receipt('start-cut',lambda _: Response(410),'grace_started')
        self.assertEqual(pair(),(None,None))
        self.observe('start',410,'grace_started')
        original = pair()
        self.assertEqual(original,(self.q('SELECT tick FROM h1.control')[0],self.t.url))
        self.advance(259201)
        self.observe('wrong-identity',lambda _: answer(target(2)),'inconclusive','incomplete')
        self.assertEqual(pair(),original)
        self.advance(1)
        fail_receipt('recovery-cut',answer,'recovered')
        self.assertEqual(pair(),original)
        self.observe('recovery',answer,'recovered')
        self.assertEqual(pair(),(None,None))
        self.advance(1)
        self.observe('restart',404,'grace_started')
        self.assertEqual(pair(),(self.q('SELECT tick FROM h1.control')[0],self.t.url))
        self.assertTrue(self.flags()[0])
        with self.assertRaises(psycopg2.errors.CheckViolation):
            self.q('UPDATE public.courses SET last_404_url=NULL')

    def test_observation_bound_to_url(self):
        self.published()
        self.observe('first',410,'grace_started')
        self.advance(259201)
        new = Target(self.t.institution,'https://campus.invalid/change',self.t.course)
        self.q('UPDATE public.courses SET url=%s',(new.url))
        self.go('FG3','wrong',[self.t],answer,'skipped')
        self.t = new
        self.observe('new',404,'grace_started')
        self.assertEqual(self.flags(),(True,True,False,False))

    def test_shared_origin_and_status_limits(self):
        self.approved()
        second = target(2,501)
        self.q("""INSERT INTO h1.profile (institution_id,origin,profile_status,pipeline_enabled)
                  VALUES (%s,%s,'approved',true)""", second.institution,second.origin)
        items=[self.t,second]
        self.go('FG2','blocked',items,lambda t:Response(429),'source-stopped')
        self.go('FG2','blocked',items,ingest,'source-stopped')
        self.assertNotIn(second,self.calls)
        self.go('FG2','shared',items,ingest)
        self.assertEqual(self.q('SELECT extract(epoch FROM max(sent)-min(sent)) FROM h1.attempt WHERE batch=%s',
                                digest('shared')), (5,))
        self.station('FG3')
        self.observe('503',503,'unconfirmed','incomplete')
        self.assertEqual(self.q('SELECT count(*) FROM h1.attempt WHERE batch=%s',digest('503')), (3,))
        self.go('FG3','503',[self.t],answer,'replayed')
        self.assertEqual(self.q('SELECT count(*) FROM h1.receipt WHERE batch=%s',digest('503')), (1,))

    def test_no_foreign_destination_or_manifest_swap(self):
        self.approved()
        wrong = Target(self.t.institution, 'https://foreign.invalid/test-1', self.t.course)
        self.go('FG2','skip',[wrong],ingest,'skipped')
        bad = Target(self.t.institution, 'http://campus.invalid/test-1', self.t.course)
        self.go('FG2','invalid',[bad],ingest,'invalid')
        self.go('FG2','immutable',[self.t],ingest)
        self.go('FG2','immutable',[target(2)],ingest,'conflict')
        self.assertEqual(self.calls[1:], [self.t])

    def test_maximum_retry_delay(self):
        self.published()
        self.go('FG3','delay',[self.t],lambda _:Response(503,retry_after=20),'deferred')
        self.go('FG3','delay',[self.t],answer,'deferred')
        self.assertEqual(self.q('SELECT count(*) FROM h1.attempt WHERE batch=%s',digest('delay')),(2,))
        self.assertEqual(self.q('SELECT count(*) FROM h1.observation'),(0,))

    def test_repeated_same_code(self):
        for code in (404,410):
            with self.subTest(code=code):
                if code == 404:
                    self.published()
                else:
                    # Independent approved course. No reset of the retired one.
                    self.t = target(2)
                    self.station('FG2')
                    self.go('FG2','second',[self.t],ingest)
                    with self.admin:
                        decision(self.admin,self.t.course,'published')
                    self.station('FG3')
                self.observe(f'start-{code}',code,'grace_started')
                for offset, reason in ((259199,'grace_pending'),(1,'grace_pending'),(1,'withdrawn')):
                    self.advance(offset)
                    self.observe(f'{code}-{reason}-{offset}',code,reason)
                self.assertEqual(self.q('SELECT is_active FROM public.courses WHERE id=%s',self.t.course),(False,))

    def test_disabled_template(self):
        import yaml
        data = yaml.safe_load(Path('.github/disabled/h1.yml').read_text())
        self.assertEqual(set(data['on']),{'workflow_dispatch'})
        inputs = data['on']['workflow_dispatch']['inputs']
        self.assertEqual(inputs['station']['options'],['FG1','FG2','FG3'])
        self.assertIs(inputs['rehearsal']['default'],False)
        self.assertEqual(data['permissions'],{})
        self.assertFalse(data['concurrency']['cancel-in-progress'])
        self.assertNotIn('station',data['concurrency']['group'])
        self.assertIn('inputs.rehearsal == true', data['jobs']['station']['if'])


def simulate(stage, mode):
    import json
    fixture = CA1()
    try:
        fixture.setUp()
        t = fixture.t
        if mode == '--synthetic':
            if stage == 'FG2':
                fixture.approved()
            elif stage == 'FG3':
                fixture.published()
        fixture.station(stage)
        out = execute(stage, 'demo', [discovery(t) if stage == 'FG1' else t], db=fixture.db,
                      transport={'FG1':inventory,'FG2':ingest,'FG3':answer}[stage],
                      sleep=fixture.advance, enabled=True, preflight=mode=='--preflight-only')
        expected = 'completed' if mode == '--synthetic' else 'preflight-only'
        calls, receipts = fixture.q("""SELECT (SELECT count(*) FROM h1.attempt WHERE batch=%s),
                (SELECT count(*) FROM h1.receipt WHERE batch=%s)""",digest('demo'),digest('demo'))
        print(json.dumps(dict(out, lab=True, calls=calls, receipts=receipts),sort_keys=True))
        if out['state'] != expected or calls != receipts or receipts != int(mode=='--synthetic'):
            raise SystemExit(1)
        if mode == '--preflight-only':
            raise SystemExit(75)
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if sys.argv[1:2] == ['station']:
        simulate(*sys.argv[2:])
    else:
        unittest.main(verbosity=2)
