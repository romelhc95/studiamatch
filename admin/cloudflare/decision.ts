import { draftKeys } from './draft-fields.mjs';
import type { Draft } from './draft.js';

type Action = 'publish' | 'withdraw';
export type Reference = {
  action: Action; course: string; version: number; revision: number; edition: string;
  date: string; proof: string; name: string; institution: string;
};
type Command = { inspect: Action; course: string } | { confirm: Reference; reason: string };
export type Decisions = (command: Command) => Promise<unknown>;
export type DecisionPort = (project: string, actor: string, command: Command) => Promise<unknown>;

function check(ok: unknown): asserts ok {
  if (!ok) throw new Error('Decisión no verificada');
}
function record(value: unknown): asserts value is Record<string, unknown> {
  check(value && typeof value === 'object' && !Array.isArray(value));
}
function validDay(date: string) {
  return /^\d{4}-\d\d-\d\d$/.test(date) && Number.isFinite(Date.parse(date))
    && new Date(date).toISOString().slice(0,10) === date;
}

// A pending edit and the last approved snapshot can have different revisions.
// The browser never supplies an edition, revision, actor or proof.
function validate(ref: unknown, course: string, preview?: Draft): Reference {
  const action = preview ? 'publish' : 'withdraw';
  record(ref);
  const { version, revision, edition, date, proof, name, institution, values } = ref;
  check(ref.action === action && ref.course === course && typeof version === 'number'
    && Number.isSafeInteger(version) && version > 0 && typeof revision === 'number'
    && Number.isSafeInteger(revision) && revision > 0 && revision <= version
    && typeof edition === 'string' && /^[1-9]\d*$/.test(edition)
    && typeof date === 'string' && validDay(date) && typeof proof === 'string'
    && /^[0-9a-f]{64}$/.test(proof) && typeof name === 'string' && name.trim()
    && typeof institution === 'string' && institution.trim());
  if (preview) {
    record(values);
    check(preview.mode === 'preview' && preview.course === course && preview.start === date
      && version === preview.version && (preview.edition ? preview.edition===edition && preview.revision===revision && preview.proof===proof
        : revision===version) && preview.institution === institution
      && name === preview.values.name && draftKeys.every(key => values[key] === preview.values[key]));
  }
  return { action, course, version, revision, edition, date, proof, name, institution };
}

export function summary({ action, revision, date, name, institution }: Reference) {
  return { action, revision, date, name, institution };
}

export async function inspect(port: Decisions, course: string, preview?: Draft) {
  const result = await port({ inspect: preview ? 'publish' : 'withdraw', course });
  if (Array.isArray(result)) {
    check(!preview && result.length >= 2 && result.length <= 100);
    const choices = result.map(row => validate(row, course));
    check(choices.every(ref => ref.version === choices[0].version)
      && new Set(choices.map(ref => ref.edition)).size === choices.length
      && new Set(choices.map(ref => ref.proof)).size === choices.length
      && new Set(choices.map(ref => ref.date)).size === choices.length);
    return { choices, view: { choices: choices.map(summary) } };
  }
  record(result);
  if (result.available === false) return { view: { blocked: true } };
  const reference = validate(result, course, preview);
  if (preview) {
    const fields = result.display;
    record(fields);
    check(typeof fields.category === 'string' && fields.category.trim()
      && ['course_type','seniority_level','brochure_url'].every(key => fields[key] === null || typeof fields[key] === 'string'));
    // The 13 draft values have just been compared with this exact reference.
    return { reference, view: { ...summary(reference), display: {
      ...preview.values, institution_name: reference.institution, start_date: reference.date,
      category: fields.category, course_type: fields.course_type,
      seniority_level: fields.seniority_level, brochure_url: fields.brochure_url,
    } } };
  }
  return { reference, view: summary(reference) };
}

export async function confirm(port: Decisions, ref: Reference, form: URLSearchParams) {
  check(form.get('move') === ref.action);
  const reason = form.get('reason')!.replace(/\r\n?/g, '\n').trim();
  if (Array.from(reason).length < 8 || Array.from(reason).length > 1000 || reason.includes('\0')) {
    return { invalid: true, inputReason: form.get('reason')!.replace(/\r\n?/g, '\n') };
  }
  // The implementing transaction must compare the complete reference under lock,
  // apply the transition and append the audit before acknowledging it.
  const receipt = await port({ confirm: ref, reason });
  record(receipt);
  if (receipt.conflict === true && receipt.committed === false) return { conflict: true };
  const { reference, at } = receipt;
  record(reference);
  check(receipt.committed === true && (receipt.decisionId === undefined
      ? receipt.version === ref.version + 1
      : typeof receipt.decisionId === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(receipt.decisionId)
        && receipt.version === ref.version)
    && typeof at === 'string' && Number.isFinite(Date.parse(at))
    && Object.entries(ref).every(([key, value]) => reference[key] === value));
  return { done: ref.action, at: new Date(at).toISOString() };
}
