// Synthetic gateway replies, same distribution as the 24-row PostgreSQL 17 check.
export const list = 'admin_get_course_queue_filtered';
export const count = 'admin_count_course_queue_filtered';
export const facets = 'admin_get_course_queue_facets';
export const audit = 'admin_get_course_audit';
const id = n => 'aaaaaaaa-aaaa-4aaa-8aaa-' + String(n).padStart(12,'0');
const grades = ['pending', 'complete', 'blocked'];
export function dataset() {
  const courses = Array.from({ length: 23 }, (_,i) => ({
    course_id: id(30-i), course_name: 'Curso de ensayo ' + (i+1),
    institution_name: i%2 ? 'Sur' : 'Norte', institution_slug: i%2 ? 'sur-interno' : 'norte-interno',
    editorial_status: i===21 ? 'draft' : i===22 ? 'published' : 'pending_review',
    quality_status: grades[i%3], updated_at: '2026-12-26T12:00:00.123456+00:00', manual_overrides: 'privado',
  }));
  const events = Array.from({ length: 21 }, (_,i) => ({
    id: id(100+i), created_at: '2026-12-26T12:00:00.' + (123499-i) + '+00:00',
    action: i===20 ? 'unpublish' : 'update', actor_label: 'privado', reason: 'privado', old_values: 'privado',
  }));
  return { courses, events, queries: [] };
}
export function answer(db, op, args) {
  db.queries.push([op, args]);
  if (op === detail || op === update) return draft(db, op, args);
  if (op === facets) return [{ error: null,
    editorial_counts: { pending_review: 21, draft: 1, published: 1, archived: 0 },
    quality_counts: { pending: 8, complete: 8, blocked: 7 },
    institutions: [{name:'Norte',slug:'norte-interno'},{name:'Sur',slug:'sur-interno'}] }];
  const history = op === audit;
  const courses = db.courses.filter(c => ['editorial_status','quality_status','institution_slug']
    .every(field => !args['p_'+field] || args['p_'+field] === c[field]));
  if (op === count) return [{ total: courses.length, error: null }];
  const all = history ? db.events : courses;
  const key = history ? 'id' : 'course_id';
  const time = history ? 'created_at' : 'updated_at';
  const after = history ? args.p_after_id : JSON.parse(args.p_after_cursor)?.id;
  const offset = after ? all.findIndex(item => item[key] === after)+1 : 0;
  const rows = all.slice(offset, offset+args.p_first);
  const last = rows.at(-1);
  return [{ error:null, [history?'events':'courses']: rows,
    page_info:{ hasNextPage: offset+rows.length < all.length,
      endCursor: last ? { id:last[key], [time]:last[time] } : null } }];
}

// Local doubles for the versioned snapshot contract, never imported by the worker.
export const detail = 'admin_get_course_editorial';
export const update = 'admin_update_course';
export function sample(course) {
  const current_values = { name: course.course_name, price_pen: 210, price_status: 'confirmed', mode: 'Virtual',
    duration: '40 horas', description_long: 'Descripción de ensayo.', syllabus: 'Análisis de datos',
    target_audience: null, requirements: null, certification: 'Constancia', benefits: null,
    objectives: null, start_date_text: null, start_date: null };
  return { course_id: course.course_id, institution_name: course.institution_name, version: 3,
    current_values, editorial_status: course.editorial_status, has_unpublished_changes: false,
    source_url: 'privado', roi_months: 999, field_sources: 'privado' };
}
function draft(db, op, args) {
  const item = db.courses.find(c => c.course_id === args.p_course_id);
  const course = db.course ??= sample(item);
  if (course.course_id !== args.p_course_id) throw new Error('Curso de ensayo ajeno');
  if (op === detail) return [{ error: null, course, field_definitions:
    Object.entries(course.current_values).filter(([k]) => k !== 'start_date')
      .map(([field_key,current_value]) => ({field_key,current_value,is_editable:true})) }];
  const result = { course_id: course.course_id, success: false, error: 'Version conflict: record was modified',
    new_version: course.version };
  if (args.p_version !== course.version) return [result];
  const patch = args.p_manual_overrides;
  const prior = Object.fromEntries(Object.keys(patch).map(k => [k,course.current_values[k]]));
  Object.assign(course.current_values,patch);
  course.version++;
  db.events.unshift({ id: id(300+course.version), action:'update', created_at:'2026-12-27T13:10:00Z',
    actor_label:'privado', reason:args.p_reason, old_values:{editorial_fields:prior},
    new_values:{version:course.version,editorial_fields:patch} });
  return [{...result,success:true,error:null,new_version:course.version}];
}
