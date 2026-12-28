"""H1 local stations. No environment discovery, HTTP client, or connection factory."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re
from uuid import UUID

STATIONS = ('FG1', 'FG2', 'FG3')
TRIES = 3
MAX_URLS = 10
MAX_REQUESTS = 20
INTERVAL = 5
MAX_DELAY = 30


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class Target:
    institution: str
    url: str
    course: str | None = None

    @property
    def origin(self):
        return self.url.split('/', 3)[2]

    @property
    def key(self):
        return digest(asdict(self))


@dataclass(frozen=True)
class Response:
    status: int
    card: dict | None = None
    retry_after: int = 0


class Halt(Exception):
    pass


def validate(station, targets):
    for t in targets:
        if (not re.fullmatch(r'https://[a-z0-9-]+\.invalid/[a-z0-9-]+', t.url)
                or str(UUID(t.institution)) != t.institution
                or (station == 'FG1') != (t.course is None)
                or (t.course is not None and str(UUID(t.course)) != t.course)):
            raise Halt('invalid')
    if (len({(t.institution, t.url) for t in targets}) != len(targets)
            or len({t.course or t.institution for t in targets}) != len(targets)
            or max(Counter(t.institution for t in targets).values(), default=0) > MAX_URLS):
        raise Halt('invalid')


def concentrated(samples):
    affected = sum(alarm for _, _, _, _, alarm in samples)
    n = sum(bool(reply.status or alarm) for _, reply, _, _, alarm in samples)
    return ((affected >= 5 and affected * 100 >= 15 * n)
            or (2 <= n <= 4 and affected >= 2 and affected * 2 >= n))


def probe(db, batch, target, transport, sleep):
    alarm = False
    for _ in range(TRIES):
        # Reserve before the call. A restart cannot refund a lost attempt.
        delay = db.delay(batch, target)
        if delay:
            sleep(delay)
        number = db.reserve(batch, target)
        try:
            reply = transport(target)
        except TimeoutError:
            reply = Response(0)
        if (not isinstance(reply, Response) or type(reply.status) is not int
                or not (reply.status == 0 or 100 <= reply.status <= 599)
                or type(reply.retry_after) is not int or reply.retry_after < 0):
            raise Halt('invalid')
        retry = reply.status in (0, 429) or reply.status >= 500
        alarm |= reply.status in (403, 429) or reply.status >= 500
        observed = db.finish(batch, target, number, reply)
        if db.station == 'FG2' and reply.status in (403, 429) and reply.retry_after <= MAX_DELAY:
            raise Halt('source-stopped')
        if reply.retry_after > MAX_DELAY:
            raise Halt('deferred')
        if not retry or number == TRIES:
            return reply, observed, alarm
    raise Halt('quota')


def execute(station, batch, targets, *, db=None, transport=None, sleep=None, enabled=False, preflight=False):
    """Only a complete run with new, conclusive receipts is functional evidence."""
    counts = Counter()
    def report(state):
        return {'station': station, 'batch': digest(batch), 'state': state, 'outcomes': dict(counts)}

    if enabled is not True:
        return report('paused')
    if station not in STATIONS or db is None or not callable(transport) or not callable(sleep):
        return report('blocked')
    try:
        if not isinstance(batch, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,96}', batch):
            raise Halt('invalid')
        targets = tuple(targets)
        validate(station, targets)
        with db.exclusive(station):
            if not targets:
                return report('skipped')
            if preflight:
                return report('preflight-only')
            batch_id = digest(batch)
            db.register(batch_id, digest([station, [t.key for t in targets]]))
            groups = defaultdict(list)
            unresolved = {'excluded','stale','held','inconclusive','inactive','unconfirmed'}
            partial = False
            for t in targets:
                prior = db.completed(batch_id, t)
                if prior:
                    partial |= prior[0] in unresolved
                else:
                    groups[t.institution].append(t)
            if not groups:
                return report('replayed')
            for group in groups.values():
                samples = []
                for t in group:
                    snapshot = db.select(t)
                    if snapshot is None:
                        counts['excluded'] += 1
                        continue
                    reply, at, alarm = probe(db, batch_id, t, transport, sleep)
                    sample = (t, reply, at, snapshot, alarm)
                    if station == 'FG3':
                        samples.append(sample)
                    else:
                        if reply.status != 200:
                            raise Halt('source-stopped')
                        counts.update(db.apply(batch_id, [sample], False))
                if samples:
                    counts.update(db.apply(batch_id, samples, concentrated(samples)))
            if set(counts) == {'excluded'}:
                return report('skipped')
            if partial or counts.keys() & unresolved:
                return report('incomplete')
            return report('completed')
    except Halt as error:
        return report(error.args[0])
    except (TypeError, ValueError):
        return report('invalid')
    except Exception:
        # A lost database acknowledgement is never an instruction to retry.
        return report('uncertain')
