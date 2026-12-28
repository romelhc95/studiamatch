"""PG17 disposable adapter. The caller supplies a dedicated idle connection as lab_h1."""
from contextlib import contextmanager
from datetime import timedelta
import json

from .runner import Halt, INTERVAL, MAX_DELAY, MAX_REQUESTS, TRIES


class Store:
    def __init__(self, connection):
        self.db = connection
        self.station = None

    def one(self, query, *args):
        with self.db.cursor() as c:
            c.execute(query, args)
            return c.fetchone() if c.description else None

    @contextmanager
    def exclusive(self, station):
        with self.db:
            if not self.one("""SELECT current_database()='h1_disposable' AND current_user='lab_h1'
                AND inet_server_addr() IS NULL AND current_setting('listen_addresses')=''
                AND current_setting('server_version_num')::int/10000=17""")[0]:
                raise Halt('blocked')
            if self.station or not self.one('SELECT pg_try_advisory_lock(19001,1)')[0]:
                raise Halt('busy')
        self.station = station
        try:
            with self.db:
                self.guard()
            yield
        finally:
            self.station = None
            with self.db:
                self.one('SELECT pg_advisory_unlock(19001,1)')

    def guard(self):
        row = self.one('SELECT paused,pipeline_ready,station,tick FROM h1.control FOR SHARE')
        if not row or not row[1] or row[2] != self.station:
            raise Halt('blocked')
        if row[0]:
            raise Halt('paused')
        return row[3]

    def register(self, batch, manifest):
        with self.db:
            self.one('INSERT INTO h1.run VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                     batch, self.station, manifest, self.guard())
            if self.one('SELECT manifest FROM h1.run WHERE batch=%s', batch)[0] != manifest:
                raise Halt('conflict')

    def completed(self, batch, t):
        with self.db:
            return self.one('SELECT outcome FROM h1.receipt WHERE batch=%s AND item=%s', batch, t.key)

    def snapshot(self, t, lock=False):
        profile = self.one("""SELECT origin, profile_status, pipeline_enabled, production_enabled,
                            xmin::text FROM h1.profile WHERE institution_id=%s FOR SHARE""", t.institution)
        if self.station == 'FG1':
            return () if not profile else (profile,) if profile[0] == t.origin else None
        if not profile or profile[:4] != (t.origin, 'approved', True, False):
            return None
        if lock and self.station == 'FG2':
            self.one('SELECT h1.lock_ingest(%s)', t.course)
        row = self.one('SELECT institution_id,url,start_date,is_active,editorial_status,stamp FROM h1.source WHERE id=%s', t.course)
        if row is None:
            return (profile, None, None) if self.station == 'FG2' else None
        if row[:2] != (t.institution, t.url) or row[4] == 'archived' or (self.station == 'FG2' and not row[3]):
            return None
        return profile, row[2].isoformat() if row[2] else None, row[5]

    def select(self, t):
        with self.db:
            self.guard()
            return self.snapshot(t)

    def budget(self, batch, t):
        now = self.guard()
        total, attempts, pending, latest, stopped, waited = self.one("""SELECT count(*), count(*) FILTER(WHERE item=%s),
          bool_or(status IS NULL),max(resume_at),bool_or(status IN (403,429)),
          coalesce(sum(extract(epoch FROM resume_at-sent)) FILTER(WHERE item=%s),0)
          FROM h1.attempt WHERE batch=%s AND origin=%s""",
          t.key, t.key, batch, t.origin)
        if pending:
            raise Halt('uncertain')
        if stopped and self.station == 'FG2':
            raise Halt('source-stopped')
        if attempts >= TRIES or total >= MAX_REQUESTS:
            raise Halt('quota')
        if waited > MAX_DELAY or (latest and latest > now + timedelta(seconds=MAX_DELAY)):
            raise Halt('deferred')
        return now, attempts + 1, max(0, ((latest or now)-now).total_seconds())

    def delay(self, batch, t):
        with self.db:
            return self.budget(batch, t)[2]

    def reserve(self, batch, t):
        with self.db:
            now, number, delay = self.budget(batch, t)
            if delay or self.snapshot(t) is None:
                raise Halt('blocked')
            self.one('INSERT INTO h1.attempt(batch,item,origin,attempt,sent) VALUES(%s,%s,%s,%s,%s)',
                     batch, t.key, t.origin, number, now)
            return number

    def finish(self, batch, t, number, reply):
        with self.db:
            now = self.one('SELECT tick FROM h1.control')[0]
            delay = max(INTERVAL, reply.retry_after)
            row = self.one("""UPDATE h1.attempt SET status=%s,resume_at=%s
               WHERE batch=%s AND item=%s AND attempt=%s AND status IS NULL AND sent<=%s RETURNING attempt""",
               reply.status, now+timedelta(seconds=delay), batch, t.key, number, now)
            if not row:
                raise Halt('uncertain')
            return now

    def apply(self, batch, samples, hold):
        outcomes = []
        with self.db:
            for t, reply, at, previous, _ in samples:
                now = self.guard()
                if now < at:
                    raise Halt('stale')
                if self.snapshot(t, lock=True) != previous:
                    result = 'stale'
                elif self.station == 'FG1':
                    if reply.card != {'institution_id': t.institution, 'origin': t.origin}:
                        raise Halt('invalid')
                    inserted = self.one("""INSERT INTO h1.profile(institution_id,origin) VALUES(%s,%s)
                          ON CONFLICT DO NOTHING RETURNING institution_id""", t.institution, t.origin)
                    result = 'inventoried' if inserted else 'unchanged'
                elif self.station == 'FG2':
                    card = reply.card
                    if (not isinstance(card, dict) or card.get('id') != t.course
                            or card.get('url') != t.url or card.get('institution_id') != t.institution
                            or card.get('verified') is not True):
                        raise Halt('invalid')
                    change = self.one("SELECT public.h2_ingest_page(%s::jsonb)", json.dumps([card]))[0]
                    result = 'ingested' if change['changed'] else 'unchanged'
                else:
                    matches = reply.status == 200 and reply.card == {
                        'id': t.course, 'institution_id': t.institution, 'url': t.url, 'start_date': previous[1]}
                    result = self.one("""SELECT h1.transition(%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)""",
                        t.course, t.institution, t.url, json.dumps(previous[2]), batch, reply.status,
                        matches, at, hold)[0]
                    if result == 'review_only' and not matches:
                        result = 'unconfirmed'
                self.one('INSERT INTO h1.receipt VALUES(%s,%s,%s,%s)', batch, t.key, result, now)
                outcomes.append(result)
        return outcomes
