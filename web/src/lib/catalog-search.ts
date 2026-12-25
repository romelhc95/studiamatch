import type { Course } from './supabase';
import { parseDurationToMonths } from './supabase';

export type Program = Course & {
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
  return course.price_status !== 'consultar' && course.price_pen && course.price_pen > 0 ? course.price_pen : null;
}

export function start(course: Program) {
  const raw = course.start_date;
  if (!raw || !/^\d{4}-\d\d-\d\d$/.test(raw)) return null;
  const date = new Date(raw + 'T00:00:00Z');
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === raw ? date : null;
}

export function matches(course: Program, query: URLSearchParams, today: Date) {
  const normalize = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const term = normalize(query.get('q')?.trim() || '');
  if (term && ![course.name, course.institution_name].some(value => normalize(value || '').includes(term))) return false;
  for (const [field, value] of Object.entries({
    area: course.category, modalidad: course.mode, pais: course.country,
    inst: course.institution_name, tipo: course.course_type,
  })) {
    const selected = query.getAll(field).flatMap(v => field === 'modalidad' ? v.split(',') : [v]);
    if (selected.length && !selected.includes(value || '')) return false;
  }
  const duration = query.get('duration');
  if (duration) {
    const months = parseDurationToMonths(course.duration || '');
    if (!(months > 0)) return false;
    const group = months < 3 ? 'short' : months <= 6 ? 'medium' : 'long';
    if (group !== duration) return false;
  }
  const amount = price(course);
  for (const key of ['min', 'max']) {
    const limit = query.get(key);
    if (limit && (amount === null || (key === 'max' ? amount > Number(limit) : amount < Number(limit)))) return false;
  }
  const when = query.get('disponibilidad');
  if (when === 'open') return course.enrollmentOpen === true;
  if (when === 'soon' || when === 'year') {
    const date = start(course);
    if (!date || date < today) return false;
    if (when === 'year') return date.getUTCFullYear() === today.getUTCFullYear();
    const end = new Date(today);
    end.setUTCMonth(end.getUTCMonth() + 3);
    return date <= end;
  }
  return true;
}

export function results(courses: Program[], query: URLSearchParams, today: Date) {
  const items = courses.filter(c => matches(c, query, today));
  const sort = query.get('sort');
  const rank = (course: Program) => {
    if (sort === 'recent') return start(course)?.getTime() ?? Infinity;
    if (sort === 'asc' || sort === 'desc') {
      const value = price(course);
      return value === null ? Infinity : sort === 'asc' ? value : -value;
    }
    return 0;
  };
  items.sort((a, b) => Number(b.sponsored === true) - Number(a.sponsored === true)
    || rank(a) - rank(b) || a.id.localeCompare(b.id));
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const requested = Number(query.get('page'));
  const page = Number.isInteger(requested) ? Math.max(1, Math.min(requested, pages)) : 1;
  return { total: items.length, pages, page, items: items.slice((page - 1) * pageSize, page * pageSize) };
}
