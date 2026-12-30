import { COURSE_DISPLAY_FIELDS, cleanSlug, normalizeCourseNumbers } from './supabase';
import { start, type Program } from './catalog-search';

const columns = COURSE_DISPLAY_FIELDS.split(',');
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const hex = /^[0-9a-f]{64}$/;

function check(valid: unknown): asserts valid {
  if (!valid) throw new Error('Catálogo de ediciones no confirmado');
}
function exact(value: object, fields: string[]) {
  check(value && Object.keys(value).length === fields.length && fields.every(k => Object.hasOwn(value, k)));
}
function identifier(value: string) {
  return typeof value === 'string' && /^[1-9]\d*$/.test(value);
}
function known(value: unknown) {
  return typeof value === 'string' && !!value.trim();
}

export type EditionPage = {
  generation: string; time: number; until: number; digest: string;
  total: number; offset: number; rows: string[];
};

export type Snapshot = {
  rows: Program[]; generation: string; digest: string; deadline: number;
  time: number; until: number; firstRow?: string;
};

// Tab-local watermark only. No rows, selections or raw page are persisted here.
export type EditionMark = Pick<Snapshot,'generation'|'time'|'digest'|'until'|'deadline'>;

export function parseMark(raw: string | null): EditionMark | undefined {
  if (raw === null) return undefined;
  const mark = JSON.parse(raw);
  exact(mark, ['generation','time','digest','until','deadline']);
  check(typeof mark.generation === 'string' && identifier(mark.generation) &&
    typeof mark.digest === 'string' && hex.test(mark.digest) &&
    Number.isSafeInteger(mark.time) && mark.time > 0 &&
    Number.isSafeInteger(mark.until) && mark.until > mark.time &&
    Number.isFinite(mark.deadline) && mark.deadline > 0);
  // The monotonic origin changes on navigation within the tab.
  return { ...mark, deadline:mark.deadline - performance.timeOrigin };
}

export async function readEditions(read: (offset: number) => Promise<EditionPage>,
  monotonic = () => performance.now(),
  probe?: { previous: Snapshot; changed: () => void },
  mark?: EditionMark): Promise<Snapshot> {
  const began = monotonic();
  check(Number.isFinite(began));
  let previous = began;
  let deadline = Infinity;
  let lastServer = 0;
  const raw: string[] = [];
  const first = await read(0);
  check(identifier(first.generation) && typeof first.digest === 'string' && hex.test(first.digest)
    && Number.isSafeInteger(first.total) && first.total >= 0 && Number.isSafeInteger(first.until));

  function verify(page: EditionPage) {
    exact(page, ['generation','time','until','digest','total','offset','rows']);
    check(page.generation === first.generation && page.digest === first.digest &&
      page.total === first.total && page.until === first.until && page.offset === raw.length &&
      Number.isSafeInteger(page.time) && page.time > 0 && page.time >= lastServer && page.time < page.until &&
      Array.isArray(page.rows) && page.rows.length <= 1000 && page.rows.every(r => typeof r === 'string'));
    lastServer = page.time;
    const now = monotonic();
    deadline = Math.min(deadline, began + page.until - first.time, now + page.until - page.time);
    check(previous <= now && now < deadline);
    previous = now;
  }

  // Compare the first server time, not just the completion of a multi-page read.
  // Even a fully consistent old response must never undo a confirmed removal.
  for (const prior of [mark, probe?.previous]) {
    if (!prior) continue;
    check(Number.isSafeInteger(first.time) && first.time >= prior.time &&
      BigInt(first.generation) >= BigInt(prior.generation));
    if (first.generation === prior.generation && first.time === prior.time) {
      check(first.digest === prior.digest);
    }
    if (first.digest === prior.digest) {
      check(first.generation === prior.generation && first.until === prior.until);
      deadline = Math.min(deadline, prior.deadline);
    }
  }

  if (probe) {
    const prior = probe.previous;
    verify(first);
    if (first.digest === prior.digest) {
      check(first.total === prior.rows.length && first.rows[0] === prior.firstRow);
      // This check can only shorten a previously verified snapshot. It cannot
      // authorize new rows. A server ignoring the size hint gets a full read.
      if (first.rows.length <= 1) return { ...prior, deadline, time:first.time };
    } else {
      probe.changed();
    }
  }

  let page = first;
  do {
    verify(page);
    check(page.rows.length || !first.total);
    raw.push(...page.rows);
    check(raw.length <= first.total);
    if (raw.length === first.total) break;
    page = await read(raw.length);
  } while (true);

  // Exact UTF-8 records from a single publication. Retain no fragments after an error.
  const payload = [first.generation, first.until, first.total, raw.join('\n')].join('\n');
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(payload));
  check(Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, '0')).join('') === first.digest);

  let earliest = Infinity;
  const editions = new Set<string>();
  const links = new Map<string,string>();
  function bind(k: string, v: string) {
    check(!links.has(k) || links.get(k) === v);
    links.set(k, v);
  }
  const rows: Program[] = raw.map(line => {
    const row = JSON.parse(line);
    exact(row, ['course','edition','revision','proof','institution','category','open','openUntil',
      'sponsor','priority','sponsorUntil','today','until']);
    const c = row.course;
    exact(c, columns);
    check(identifier(row.edition) && !editions.has(row.edition) && identifier(row.revision)
      && ((process.env.SM_CERT_LIVE === '1' && row.proof === null) || (typeof row.proof === 'string' && hex.test(row.proof))));
    editions.add(row.edition);
    check(Array.isArray(row.institution) && row.institution.length === 6 &&
      Array.isArray(row.category) && row.category.length === 2);
    const [institution, name, slug, country, source, countryUntil] = row.institution;
    const [category, area] = row.category;
    check(['duration','mode','price_status','certification','course_type','start_date_text'].every(k =>
      c[k] === null || typeof c[k] === 'string'));
    check(c.price_pen === null || (typeof c.price_pen === 'number' && Number.isFinite(c.price_pen)));
    check(uuid.test(c.id) && uuid.test(institution) && uuid.test(category) &&
      institution === c.institution_id && category === c.category_id && known(name) && known(area)
      && known(slug) && cleanSlug(slug) === slug && known(c.slug) && cleanSlug(c.slug) === c.slug &&
      known(c.name) && known(c.url) && start(c) && start({...c, start_date:row.today}) && row.today <= c.start_date);
    check(Number.isSafeInteger(row.until) && row.until >= first.until);
    earliest = Math.min(earliest,row.until);
    const active = (end: number) => Number.isSafeInteger(end) && end >= row.until;
    check(country === null ? source === null && countryUntil === null :
      known(country) && Number.isSafeInteger(source) && source > 0 && active(countryUntil));
    for (const key of ['open', 'sponsor']) {
      const end = row[key + 'Until'];
      check(row[key] === null ? end === null : typeof row[key] === 'boolean' && active(end));
    }
    check(Number.isSafeInteger(row.priority) && row.priority >= 0 && (row.sponsor || !row.priority));
    bind('i:'+institution, JSON.stringify([row.institution,row.today]));
    bind('s:'+slug, institution);
    bind('k:'+category,area);
    bind('c:'+c.id, JSON.stringify([institution,category,c.slug,c.url]));
    bind('r:'+slug+'/'+c.slug,c.id);
    bind('d:'+c.id+'/'+c.start_date,row.edition);
    return {
      ...normalizeCourseNumbers(c), institution_name:name, institution_slug:slug, category:area,
      informationReference:row.proof ?? undefined, edition_id:row.edition, editionRevision:row.revision, localDay:row.today, country:country ?? undefined,
      enrollmentOpen:row.open ?? undefined, sponsored:row.sponsor ?? undefined, priority:row.priority,
    };
  });
  if (raw.length) check(earliest === first.until);
  const confirm = await read(first.total);
  verify(confirm);
  check(!confirm.rows.length);
  return { rows, deadline, generation:first.generation, digest:first.digest,
    time:lastServer, until:first.until, firstRow:first.rows[0] };
}
