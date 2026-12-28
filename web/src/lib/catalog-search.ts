import type { Course } from './supabase';
import { cleanSlug, parseDurationToMonths } from './supabase';

export type Program = Course & {
  informationReference?: string;
  edition_id?: string;
  editionRevision?: string;
  localDay?: string;
  priority?: number;
  country?: string;
  sponsored?: boolean;
  enrollmentOpen?: boolean;
};

export const pageSize = 4;
export const labels = {
  goal: 'Objetivo', q: 'Búsqueda', area: 'Área', modalidad: 'Modalidad', pais: 'País',
  inst: 'Institución', tipo: 'Tipo', disponibilidad: 'Disponibilidad',
  min: 'Desde S/', max: 'Hasta S/', duration: 'Duración',
};
export const availability = { open: 'Abiertas ahora', soon: 'Próximos 3 meses', year: 'Este año' };
export const durations = { short: 'Menos de 3 meses', medium: '3 a 6 meses', long: 'Más de 6 meses' };
export const orders = { relevance: 'Más relevante', asc: 'Precio: menor a mayor', desc: 'Precio: mayor a menor', recent: 'Inicia antes' };

export function price(course: Program) {
  const amount = course.price_pen;
  return course.price_status !== 'consultar' && typeof amount === 'number' &&
    Number.isFinite(amount) && amount > 0 ? amount : null;
}

export function start(course: Program) {
  const raw = course.start_date;
  if (!raw || !/^\d{4}-\d\d-\d\d$/.test(raw)) return null;
  const date = new Date(raw + 'T00:00:00Z');
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === raw ? date : null;
}

export function choices(query: URLSearchParams, field: string) {
  const selected = query.getAll(field).flatMap(value => field === 'modalidad' ? value.split(',') : [value]);
  return [...new Set(selected.filter(Boolean))];
}

const facets = { area: 'category', modalidad: 'mode', pais: 'country', inst: 'institution_name', tipo: 'course_type' } as const;

function durationGroup(value: string) {
  const months = parseDurationToMonths(value);
  if (!(months > 0) || !Number.isFinite(months)) return null;
  return months < 3 ? 'short' : months <= 6 ? 'medium' : 'long';
}

function durationMatches(course: Program, selected: string[]) {
  const value = course.duration || '';
  // A range crossing a boundary does not establish a single duration band.
  const range = value.match(/(\d+(?:[.,]\d+)?)\s*(años?|years?|mes(?:es)?|months?|semanas?|weeks?)?\s*(?:a|hasta|[-–])\s*(\d+(?:[.,]\d+)?)\s*(años?|years?|mes(?:es)?|months?|semanas?|weeks?)\b/i);
  if (range) {
    const low = durationGroup(range[1] + ' ' + (range[2] || range[4]));
    return !!low && selected.includes(low) && low === durationGroup(range[3] + ' ' + range[4]);
  }
  const group = durationGroup(value);
  return !!group && selected.includes(group);
}

export function matches(course: Program, query: URLSearchParams, today: Date) {
  const normalize = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const term = normalize(query.get('q')?.trim() || '');
  if (term && ![course.name, course.institution_name].some(value => normalize(value || '').includes(term))) return false;
  for (const [field, property] of Object.entries(facets)) {
    const selected = choices(query, field);
    if (field === 'inst' && course.institution_slug && selected.includes('@'+course.institution_slug)) continue;
    if (selected.length && !selected.includes(course[property] || '')) return false;
  }
  const duration = choices(query, 'duration');
  if (duration.length && !durationMatches(course, duration)) return false;
  const amount = price(course);
  for (const key of ['min', 'max']) {
    const limit = query.get(key);
    if (limit && (!/^\d+(?:\.\d+)?$/.test(limit) || !Number.isFinite(Number(limit)) || amount === null || (key === 'max' ? amount > Number(limit) : amount < Number(limit)))) return false;
  }
  if (course.localDay) today = new Date(course.localDay + 'T00:00:00Z');
  const when = query.get('disponibilidad');
  if (when === 'open') return course.enrollmentOpen === true;
  if (when === 'soon' || when === 'year') {
    const date = start(course);
    if (!date || date < today) return false;
    if (when === 'year') return date.getUTCFullYear() === today.getUTCFullYear();
    const end = new Date(today);
    // Clamp month ends, e.g. January 31 through April 30.
    end.setUTCMonth(end.getUTCMonth() + 4, 0);
    end.setUTCDate(Math.min(today.getUTCDate(), end.getUTCDate()));
    return date <= end;
  }
  return !when;
}

// Count against the same catalog and all the other active filters, before pagination.
export function facetCounts(courses: Program[], query: URLSearchParams, today: Date, key: keyof typeof facets) {
  const other = new URLSearchParams(query);
  other.delete(key);
  const groups = new Map<string, Set<string>>();
  for (const course of courses) {
    const value = course[facets[key]];
    if (!value || !matches(course, other, today)) continue;
    if (!groups.has(value)) groups.set(value, new Set());
    groups.get(value)!.add(course.id);
  }
  return new Map(Array.from(groups, ([value, ids]) => [value, ids.size]));
}

export function pair(c: Program) {
  return c.edition_id ? [c.id,c.edition_id,c.start_date,c.editionRevision].join('~') : c.id;
}

export function detailPath(c: Program) {
  const path = '/courses/' + cleanSlug(c.institution_slug || 'general') + '/' + c.slug;
  return c.edition_id ? path + '/?edition=' + pair(c) : path;
}

export function badge(c: Program, today: Date) {
  if (c.enrollmentOpen === true) return 'Inscripciones abiertas';
  const begins = start(c);
  if (!begins) return 'Fechas sin confirmar';
  const now = c.localDay ? new Date(c.localDay + 'T00:00:00Z') : today;
  const days = (begins.getTime() - now.getTime()) / 86400000;
  if (days === 0) return 'Inicia hoy';
  if (days === 1) return 'Inicia mañana';
  if (days > 0 && days % 7 === 0) return days === 7 ? 'Inicia en 1 semana' : 'Inicia en ' + days / 7 + ' semanas';
  return days > 0 ? 'Inicia en ' + days + ' días' : 'Fecha de inicio pasada';
}

export function programs(rows: Program[]) {
  const byCourse = new Map<string,Program>();
  for (const row of rows) {
    const saved = byCourse.get(row.id);
    if (!saved || (row.start_date || '~') < (saved.start_date || '~') ||
        (row.start_date === saved.start_date && pair(row) < pair(saved))) byCourse.set(row.id,row);
  }
  return Array.from(byCourse.values());
}

export function results(courses: Program[], query: URLSearchParams, today: Date) {
  const items = programs(courses.filter(c => matches(c, query, today)));
  const sort = query.get('sort');
  const rank = (course: Program) => {
    if (sort === 'recent') return start(course)?.getTime() ?? Infinity;
    if (sort === 'asc' || sort === 'desc') {
      const value = price(course);
      return value === null ? Infinity : sort === 'asc' ? value : -value;
    }
    return 0;
  };
  const relevance = (c: Program) => c.sponsored === true ? 1 + (c.priority || 0) : 0;
  const explicit = sort === 'asc' || sort === 'desc' || sort === 'recent';
  items.sort((a, b) => Number(b.sponsored === true) - Number(a.sponsored === true)
    || (explicit ? rank(a) - rank(b) : relevance(b) - relevance(a))
    || a.id.localeCompare(b.id));
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const requested = Number(query.get('page'));
  const page = Number.isInteger(requested) ? Math.max(1, Math.min(requested, pages)) : 1;
  return { total: items.length, pages, page, items: items.slice((page - 1) * pageSize, page * pageSize) };
}

// Input is the complete, confirmed publication. Rank eligible editions before
// deduplicating programs so a different date cannot supply a missing attribute.
export function homeGroups(rows: Program[]) {
  const unique = programs(rows);
  const centers = new Map<string, {label:string; name:string; slug:string; count:number}>();
  const countries = new Map<string, number>();
  for (const c of unique) {
    const slug = c.institution_slug || c.institution_name;
    const center = centers.get(slug) || {name:c.institution_name, label:c.institution_name, slug, count:0};
    center.count++;
    centers.set(slug,center);
    if (c.country) countries.set(c.country,(countries.get(c.country) || 0)+1);
  }
  const rank = (a:Program,b:Program) => (b.priority || 0) - (a.priority || 0) ||
    (a.start_date || '~').localeCompare(b.start_date || '~') || pair(a).localeCompare(pair(b));
  function pick(pool:Program[],limit:number,skip:Program[] = []) {
    const seen = new Set(skip.map(c => c.id));
    const items:Program[] = [];
    for (const c of pool.sort(rank)) {
      if (seen.has(c.id)) continue;
      seen.add(c.id);
      items.push(c);
      if (items.length === limit) break;
    }
    return items;
  }
  const featured = pick(rows.filter(c => c.sponsored === true),6);
  const enrolled = rows.filter(c => c.enrollmentOpen === true);
  const organic = pick(enrolled.filter(c => c.sponsored === false),3,featured);
  const institutions = Array.from(centers.values()).sort((a,b) => b.count-a.count || a.slug.localeCompare(b.slug));
  const byName = new Map<string,number>();
  for (const i of institutions) byName.set(i.name,(byName.get(i.name) || 0)+1);
  for (const i of institutions) if (byName.get(i.name)! > 1) i.label = i.name + ' · ' + i.slug;
  return {
    count: unique.length, institutions, featured, organic,
    countries: Array.from(countries).sort(([a,n],[b,m]) => m-n || a.localeCompare(b)),
    openCount: rows.length && !rows.some(c => typeof c.enrollmentOpen === 'boolean')
      ? null : programs(enrolled).length,
  };
}
