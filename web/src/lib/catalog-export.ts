import {
  SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, COURSE_PUBLIC_FIELDS, catalogoEnsayo,
  cleanSlug, normalizeCourseNumbers, type Course,
} from './supabase';

type InstitutionRow = { id: string; slug: string; name: string };
type CategoryRow = { id: string; name: string };
type CourseRow = Course & { institution_id: string };

async function readRows<T extends { id: string }>(table: string, fields: string, filter = ''): Promise<T[]> {
  let response: Response;
  let rows: unknown;
  try {
    response = await fetch(`${SUPABASE_URL}/rest/v1/${table}?select=${fields}${filter}`, {
      headers: { apikey: SUPABASE_PUBLISHABLE_KEY, Prefer: 'count=exact' },
      next: { revalidate: 3600 },
    });
    if (response.status !== 200) throw new Error();
    rows = await response.json();
  } catch {
    throw new Error(`Error de lectura de ${table}`);
  }

  const range = response.headers.get('content-range');
  if (!Array.isArray(rows) || range !== (rows.length ? `0-${rows.length - 1}/${rows.length}` : '*/0')) {
    throw new Error(`Respuesta incompleta de ${table}`);
  }
  const keys = fields.split(',');
  const ids = new Set<string>();
  for (const row of rows) {
    if (!row || typeof row.id !== 'string' || !row.id.trim() || ids.has(row.id)
        || Object.keys(row).length !== keys.length || keys.some(key => !Object.hasOwn(row, key))) {
      throw new Error(`Registro inválido de ${table}`);
    }
    ids.add(row.id);
  }
  return rows;
}

export async function loadCatalog() {
  const [courses, institutions, categories] = catalogoEnsayo
    ? [catalogoEnsayo.courses, [catalogoEnsayo.institution], [catalogoEnsayo.category]]
    : await Promise.all([
      readRows<CourseRow>('courses_public_effective', COURSE_PUBLIC_FIELDS, '&order=created_at.desc'),
      readRows<InstitutionRow>('institutions', 'id,name,slug'),
      readRows<CategoryRow>('categories', 'id,name'),
    ]);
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
  if (catalogoEnsayo) {
    const name = entry.institution.name;
    return { ...entry.course, institution_name: name, institutions: { name } };
  }
  const filter = `&institution_id=eq.${encodeURIComponent(entry.institution.id)}&slug=eq.${encodeURIComponent(slug)}&limit=1`;
  const rows = await readRows<CourseRow>('courses_public_effective', COURSE_PUBLIC_FIELDS, filter);
  if (rows.length !== 1 || COURSE_PUBLIC_FIELDS.split(',').some(key =>
    !Object.is(Reflect.get(rows[0], key), Reflect.get(entry.course, key)))) {
    throw new Error('Ficha distinta del catálogo');
  }
  const name = entry.institution.name;
  return { ...rows[0], institution_name: name, institutions: { name } };
}
