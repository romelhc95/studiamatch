import { readRows, readH2 } from './catalog-h2.cjs';
import {
  SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, COURSE_PUBLIC_FIELDS, COURSE_DISPLAY_FIELDS, catalogoEstatico,
  cleanSlug, normalizeCourseNumbers, type Course,
} from './supabase';

type InstitutionRow = { id: string; slug: string; name: string };
type CategoryRow = { id: string; name: string };
type CourseRow = Course & { institution_id: string };

export async function loadCatalog(transport?: typeof fetch) {
  if (process.env.SM_CATALOG_EDITIONS === '1') throw new Error('Edición sin lectura versionada');
  const [courses, institutions, categories]: [CourseRow[], InstitutionRow[], CategoryRow[]] = catalogoEstatico
    ? [catalogoEstatico.courses, catalogoEstatico.institutions, catalogoEstatico.categories]
    : await readH2(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, typeof window === 'undefined' ? COURSE_PUBLIC_FIELDS : COURSE_DISPLAY_FIELDS, transport);
  const byInstitution = new Map(institutions.map(row => [row.id, row]));
  const byCategory = new Map(categories.map(row => [row.id, row.name]));
  const routes = new Set<string>();
  return courses.map(course => {
    const institution = byInstitution.get(course.institution_id);
    const category = course.category_id ? byCategory.get(course.category_id) : undefined;
    if (!institution?.name?.trim() || !institution.slug || !course.name?.trim()
        || !course.slug || cleanSlug(course.slug) !== course.slug
        || (course.category_id && !category?.trim())) {
      throw new Error('Curso sin datos de catálogo o ruta válida');
    }
    const institutionSlug = cleanSlug(institution.slug);
    const route = `${institutionSlug}/${course.slug}`;
    if (!institutionSlug || routes.has(route)) throw new Error('Ruta de catálogo inválida o duplicada');
    routes.add(route);
    return {
      course,
      institution,
      route: { institution: institutionSlug, slug: course.slug },
      display: normalizeCourseNumbers({
        ...course, institution_name: institution.name, institution_slug: institutionSlug, category,
      }),
    };
  });
}

export async function loadCourseDetail(institution: string, slug: string) {
  const entry = (await loadCatalog()).find(item =>
    item.route.institution === institution && item.route.slug === slug);
  if (!entry) throw new Error('Ficha ausente del catálogo');
  if (catalogoEstatico) {
    const name = entry.institution.name;
    return { ...entry.course, institution_name: name, institutions: { name } };
  }
  const filter = `&institution_id=eq.${encodeURIComponent(entry.institution.id)}&slug=eq.${encodeURIComponent(slug)}&limit=1`;
  const rows: CourseRow[] = await readRows(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, 'courses_public_effective', COURSE_PUBLIC_FIELDS, filter);
  if (rows.length !== 1 || COURSE_PUBLIC_FIELDS.split(',').some(key =>
    !Object.is(Reflect.get(rows[0], key), Reflect.get(entry.course, key)))) {
    throw new Error('Ficha distinta del catálogo');
  }
  const name = entry.institution.name;
  return { ...rows[0], institution_name: name, institutions: { name } };
}
