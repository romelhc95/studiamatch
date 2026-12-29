import { draftKeys } from './draft-fields.mjs';

type Read = (op: 'admin_get_course_editorial' | 'admin_get_course_audit', args: object) => Promise<unknown>;
export type SaveDraft = (args: {
  p_course_id: string; p_version: number; p_manual_overrides: Record<string,string>; p_reason: string;
}) => Promise<unknown>;
type Values = Record<string, string | number | null>;
export type Draft = {
  missing?: string[]; source?: string; edition?: string; revision?: number; proof?: string;
  changes?: unknown[]; lastDecision?: unknown; pending?: boolean;
  course: string; version: number; institution: string; status: string;
  values: Values; start: string | null; saved?: string; mode: 'edit' | 'saved' | 'preview';
};

function requireValid(ok: unknown): asserts ok {
  if (!ok) throw new Error('No se pudo verificar la revisión');
}

function single(data: unknown) {
  requireValid(Array.isArray(data) && data.length === 1 && data[0]);
  return data[0];
}

async function detail(read: Read, course: string): Promise<Draft> {
  const result = single(await read('admin_get_course_editorial', { p_course_id: course }));
  const row = result.course;
  const defs = result.field_definitions;
  requireValid(result.error === null && row?.course_id === course
    && ['draft','pending_review','published'].includes(row.editorial_status)
    && Number.isSafeInteger(row.version) && row.version > 0
    && typeof row.institution_name === 'string' && row.institution_name.trim()
    && typeof row.has_unpublished_changes === 'boolean'
    && Array.isArray(defs) && defs.length === draftKeys.length);
  const values: Values = {};
  for (const key of draftKeys) {
    const column = defs.find(field => field.field_key === key);
    const value = row.current_values[key];
    requireValid(column?.is_editable === true && column.current_value === value
      && (value === null || typeof value === 'string' ||
        (key === 'price_pen' && typeof value === 'number' && Number.isFinite(value))));
    values[key] = value;
  }
  const start = row.current_values.start_date;
  requireValid(start === null || typeof start === 'string');
  return { course, version: row.version, status: row.editorial_status, institution: row.institution_name,
    missing: row.missing, source: row.source, edition:row.edition, revision:row.revision, proof:row.proof,
    changes:row.changes,lastDecision:row.last_decision,pending:row.has_unpublished_changes && row.revision>1,
    values, start, mode: 'edit' };
}

function screen(state: Draft, attempt?: URLSearchParams) {
  const { mode, values, institution, version, saved } = state;
  // Only redisplay the submitting editor's input on validation failure.
  // Keep the persisted baseline for the next comparison and never return internal audit IDs.
  const retry = attempt && {
    values: Object.fromEntries(draftKeys.map(key => [key, normalize(attempt.get(key)!)])),
    inputReason: normalize(attempt.get('reason')!),
  };
  return { state, view: { revision:state.revision, mode, values, institution, version, saved, missing:state.missing, source:state.source, pending:state.pending,
    changes:state.changes,lastDecision:state.lastDecision, invalid: !!attempt, ...retry } };
}

export async function openDraft(read: Read, course: string) {
  return screen(await detail(read, course));
}

const normalize = (value: string) => value.replace(/\r\n?/g, '\n');
const conflict = { state: undefined, view: { mode: 'conflict' } } as const;

export async function revise(read: Read, save: SaveDraft, prior: Draft, form: URLSearchParams) {
  const action = form.get('move');
  requireValid(action === 'save' ? prior.mode === 'edit'
    : action === 'preview' ? (prior.mode === 'saved' || (prior.mode==='edit' && prior.pending)) : action === 'edit' && prior.mode !== 'edit');
  const fresh = await detail(read, prior.course);
  const sameContext = (d: Draft) => d.institution === prior.institution && d.status === prior.status
    && d.start === prior.start && d.edition===prior.edition && d.source===prior.source;
  if (fresh.proof!==prior.proof || fresh.revision!==prior.revision || fresh.version !== prior.version || !sameContext(fresh)
      || draftKeys.some(key => fresh.values[key] !== prior.values[key])) return conflict;
  if (action !== 'save') return screen({ ...prior, mode: action === 'preview' ? 'preview' : 'edit' });

  const reason = normalize(form.get('reason')!).trim();
  const patch: Record<string,string> = {};
  for (const key of draftKeys) {
    const value = normalize(form.get(key)!);
    if (value === normalize(String(prior.values[key] ?? ''))) continue;
    if (!value.trim() || value.includes('\0') || (key === 'price_pen' && !/^[0-9]+(?:\.[0-9]+)?$/.test(value))) {
      return screen(prior, form);
    }
    if (key === 'price_pen') {
      if (!/^[0-9]{1,10}(?:\.[0-9]{1,2})?$/.test(value)) return screen(prior, form);
      if (String(Number(value)) === String(prior.values[key])) continue;
      patch[key] = String(Number(value));
    } else patch[key] = value;
  }
  if (!Object.keys(patch).length || Array.from(reason).length < 8 || reason.length > 1000
      || reason.includes('\0')) return screen(prior, form);

  const course = prior.course;
  const receipt = single(await save({ p_course_id: course, p_version: prior.version,
    p_manual_overrides: patch, p_reason: reason }));
  requireValid(receipt.course_id === course);
  if (receipt.success === false && (receipt.error === 'Version conflict: record was modified'
      || receipt.error === 'Optimistic lock failed: version mismatch')) return conflict;
  requireValid(receipt.success === true && receipt.new_version === prior.version + 1 && receipt.error === null);

  // An acknowledgement alone cannot authorize a preview. Match the audit of the
  // submitted patch and re-read the persisted revision, including unchanged fields.
  const audit = single(await read('admin_get_course_audit', { p_course_id: course, p_first: 1,
    p_after_created_at: null, p_after_id: null }));
  const event = audit.events?.[0];
  requireValid(audit.error === null && Array.isArray(audit.events) && audit.events.length === 1
    && event?.action === 'update' && event.reason === reason && event.new_values?.version === receipt.new_version
    && event.id && audit.page_info?.endCursor?.id === event.id
    && audit.page_info.endCursor.created_at === event.created_at
    && typeof event.created_at === 'string' && Number.isFinite(Date.parse(event.created_at))
    && Object.keys(event.new_values.editorial_fields).length === Object.keys(patch).length
    && Object.keys(patch).every(key => event.new_values.editorial_fields[key] === patch[key]
      && event.old_values?.editorial_fields?.[key] === prior.values[key]));
  const updated = await detail(read, course);
  requireValid(updated.version === receipt.new_version && sameContext(updated.status === 'draft' && prior.status === 'pending_review'
    ? { ...updated, status:prior.status } : updated)
    && draftKeys.every(key => (key === 'price_pen' && patch[key] !== undefined
      ? String(updated.values[key]) === patch[key] : updated.values[key] === (patch[key] ?? prior.values[key]))));
  return screen({ ...updated, mode: 'saved', saved: new Date(event.created_at).toISOString() });
}
