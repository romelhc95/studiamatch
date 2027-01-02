import { inspect, confirm, summary, type Decisions, type Reference } from './decision.js';
import { openDraft, revise, type Draft, type SaveDraft } from './draft.js';

// Private per-session navigation. Only the view (labels, ordinal positions and counts)
// is rendered. Never construct a cursor, institution slug or UUID from form text.
export type QueueOperation = 'admin_get_course_queue_filtered' | 'admin_count_course_queue_filtered'
  | 'admin_get_course_editorial' | 'admin_get_course_queue_facets' | 'admin_get_course_audit';
type Read = (operation: QueueOperation, args: object) => Promise<unknown>;
type Institution = { name: string; slug: string };
type Cursor = { id: string; time: string };
type Page = { ids: string[]; end: Cursor; more: boolean };
type Filters = { editorial: string; quality: string; institution: string };
type Navigation = {
  institutions: Institution[];
  catalog?: boolean;
  captures?: string[];
  editingCapture?: { job:string; version:number; before?:number };
  issues?: {label:string;source:string}[];
  filters: Filters;
  pages: Page[];
  total: number;
  recovered: boolean;
  draft?: Draft;
  decision?: Reference;
  choices?: Reference[];
  history?: { course: string; pages: Page[] };
};
export type QueueRequest = { previous?: Navigation; form?: URLSearchParams };

const size = 20;
const editorial = ['pending_review', 'draft', 'published'];
const quality = ['pending', 'complete', 'blocked'];
const actions = new Map([
  ['update', 'Edición'], ['publish', 'Publicación'], ['unpublish', 'Retiro'],
  ['archive', 'Archivo'], ['availability_override', 'Cambio de disponibilidad'],
]);
function check(ok: unknown): asserts ok {
  if (!ok) throw new Error('Lectura editorial inválida');
}
function row(value: unknown) {
  check(Array.isArray(value) && value.length === 1 && value[0]?.error === null);
  return value[0];
}
function count(n: unknown): n is number {
  return typeof n === 'number' && Number.isSafeInteger(n) && n >= 0 && n <= 2147483647;
}
function text(value: unknown): value is string {
  return typeof value === 'string' && !!value.trim() && value.length <= 512;
}

function facets(result: unknown): Institution[] {
  const { editorial_counts: states, quality_counts: grades, institutions } = row(result);
  check(Array.isArray(institutions) && states?.archived === 0
    && editorial.every(key => count(states[key])) && quality.every(key => count(grades?.[key]))
    && editorial.reduce((n,k) => n + states[k], 0) === quality.reduce((n,k) => n + grades[k], 0));
  const seen = new Set();
  return institutions.map(item => {
    check(text(item?.name) && text(item.slug) && !seen.has(item.slug));
    seen.add(item.slug);
    return { name: item.name, slug: item.slug };
  });
}

// Keep the original PG timestamp for the next RPC. Compare all six fractional digits.
function instant(time: string) {
  const parts = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,6}))?(Z|[+-]\d\d:\d\d)$/.exec(time);
  check(parts && Number.isFinite(Date.parse(time))
    && new Date(parts[1] + 'Z').toISOString().slice(0,19) === parts[1]);
  return BigInt(Date.parse(parts[1] + parts[3])) * 1000n + BigInt((parts[2] ?? '').padEnd(6,'0'));
}

function validatePage(result: unknown, pages: Page[], audit: boolean) {
  const data = row(result);
  const items = audit ? data.events : data.courses;
  const key = audit ? 'created_at' : 'updated_at';
  const info = data.page_info;
  check(Array.isArray(items) && items.length <= size && typeof info?.hasNextPage === 'boolean'
    && (!info.hasNextPage || items.length === size));
  const seen = new Set(pages.flatMap(page => page.ids));
  let end = pages.at(-1)?.end;
  const ids: string[] = [];
  for (const item of items) {
    const id = audit ? item?.id : item?.course_id;
    check(text(id) && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(id)
      && !seen.has(id) && text(item[key]));
    const time = item[key];
    const stamp = instant(time);
    if (end) {
      const prior = instant(end.time);
      check(stamp < prior || (stamp === prior && id < end.id));
    }
    ids.push(id);
    seen.add(id);
    end = { id, time };
  }
  check(items.length ? info.endCursor?.id === end?.id && info.endCursor?.[key] === end?.time
    : info.endCursor === null);
  return { items, pages: end && items.length ? [...pages, { ids, end, more: info.hasNextPage }] : pages };
}

function move(pages: Page[], action: string) {
  if (action === 'next' && pages.at(-1)?.more) return pages;
  if (action === 'previous' && pages.length > 1) return pages.slice(0, -2);
  throw new Error('Página no disponible');
}

async function auditPage(read: Read, previous: Navigation, course: string, pages: Page[]) {
  const last = pages.at(-1)?.end;
  const data = await read('admin_get_course_audit', {
    p_course_id: course, p_first: size, p_after_created_at: last?.time ?? null, p_after_id: last?.id ?? null,
  });
  const page = validatePage(data, pages, true);
  check(!last || page.items.length);
  const events = page.items.map(item => {
    check(text(item.action));
    return { action: actions.get(item.action) ?? 'Cambio editorial',
      date: new Date(item.created_at).toISOString().slice(0,19).replace('T',' ') + ' UTC' };
  });
  return {
    state: { ...previous, history: { course, pages: page.pages } },
    view: { events, number: pages.length + 1, more: page.pages.at(-1)?.more ?? false },
  };
}

export async function readQueue(read: Read, { previous, form }: QueueRequest, save?: SaveDraft, decisions?: Decisions) {
  let filters = { editorial: 'pending_review', quality: '', institution: '' };
  let notice: 'publish' | 'withdraw' | 'conflict' | undefined;
  let pages: Page[] = [];
  let recovered = false;
  let expected: number | undefined;
  let institutions = previous?.institutions;

  if (form) {
    check(previous);
    const action = form.get('move')!;
    if(action==='capture-back') {
      check(previous.editingCapture);
      filters=previous.filters;
      pages=previous.pages.slice(0,-1);
      expected=previous.total;
      recovered=previous.recovered;
    } else {
    if(/^capture:(0|[1-9][0-9]?)$/.test(action)||['capture-publish','capture-withdraw','capture-save','capture-preview','capture-older','capture-newer'].includes(action)){
      const open=action.startsWith('capture:');
      const job=open?previous.captures?.[Number(action.slice(8))]:previous.editingCapture?.job;
      check(job && save);
      const prior=previous.editingCapture;
      const older=action==='capture-older',newer=action==='capture-newer';
      const before=older ? (prior?.before??((prior?.version??0)+1))-5 :
        newer ? (prior?.before??0)+5 : undefined;
      if(before!==undefined)check(prior && before>1 && before<=prior.version+1 && (!newer||prior.before));
      const load=async()=>{
        const rows=row(await read('admin_get_course_queue_facets',{capture:job,before})).analysis;
        check(Array.isArray(rows));
        const item=rows.find(x=>x.job===job);
        check(typeof item?.editable==='boolean'&&text(item.course)&&count(item.version));
        return item;
      };
      let item=await load();
      check(open||item.version===previous.editingCapture?.version);
      let message='';
      if(['capture-publish','capture-withdraw','capture-save'].includes(action)){
        check(item.editable);
        const changes:Record<string,string>={capture:job};
        if(action!=='capture-save'){
          check(item.service===true&&!(item.reviewer&&action==='capture-withdraw'));
          changes.publication=action==='capture-publish'?'publish':'withdraw';
        }
        for(const key of ['name','mode','duration','description_long']){
          const value=form.get(key)?.trim()??'';
          if(value!==(item.fields[key]??'').trim())changes[key]=value;
        }
        const reason=form.get('reason')?.trim()??'';
        if(reason.length<8||reason.length>500||Object.keys(changes).length===1||
          Object.entries(changes).some(([k,v])=>!v.trim()||v.length>(k==='description_long'?10000:500)||/[<>@\x00-\x1f]/.test(v))){
          message='Cambia un campo sin dejarlo vacío e indica un motivo de 8 a 500 caracteres.';
        }else{
          const reply=await save({p_course_id:item.course,p_version:item.version,p_manual_overrides:changes,p_reason:reason});
          check(Array.isArray(reply)&&reply[0]?.committed===true&&reply[0].version===item.version+1);
          // Una publicación confirmada sale del alcance de revisión del usuario.
          if(item.reviewer===true&&changes.publication==='publish'){
            return {state:{...previous,editingCapture:undefined},view:{capturePublished:true}};
          }
          item=await load();check(item.version===reply[0].version);
          message=changes.publication?(item.visible?'Ficha publicada.':'Ficha privada. Consulta el estado del curso.'):'Borrador privado guardado.';
        }
      }
      const {fields,institution,source,category,start,author,reason,editable}=item;
      const display={...fields,institution_name:institution,category,start_date:start,
        price_pen:item.price_pen,price_status:item.price_status,course_type:Object.hasOwn(fields,'course_type')?fields.course_type:'course',
        seniority_level:null,brochure_url:null};
      return {state:{...previous,editingCapture:{job,version:item.version,before}},
        view:{capture:{reviewer:item.reviewer,service:item.service,visible:item.visible,fields,institution,source,category,start,author,reason,message,display,
        history:item.history,changed:item.changed,older:item.history.at(-1)?.version>1,
        newer:before!==undefined && before<=item.version,preview:older||newer||!editable||action==='capture-preview'}}};
    }
    if (previous.choices && action !== 'list') {
      check(save && decisions && /^edition:(0|[1-9][0-9]?)$/.test(action));
      const decision = previous.choices[Number(action.slice(8))];
      check(decision && decision.action === 'withdraw');
      return { state: { ...previous, choices: undefined, decision }, view: { decision: summary(decision) } };
    }
    if (action === 'publish' || action === 'withdraw') {
      check(save && decisions && previous.decision);
      const decision = await confirm(decisions, previous.decision, form);
      if (decision.invalid) {
        // A new confirmation is only valid for the same server-side reference.
        const ref = previous.decision;
        const current = await inspect(decisions, ref.course, previous.draft);
        const fresh = current.reference ?? current.choices?.find(entry => entry.edition === ref.edition);
        if (fresh && (Object.keys(ref) as (keyof Reference)[]).every(key => ref[key] === fresh[key])) {
          const display = current.reference ? current.view : summary(fresh);
          const draft = previous.draft && {
            mode: previous.draft.mode, values: previous.draft.values, changes:previous.draft.changes,
            lastDecision:previous.draft.lastDecision,
            version: previous.draft.version, revision:previous.draft.revision, institution: previous.draft.institution,
          };
          return { state: { ...previous, decision: fresh },
            view: { draft, decision: { ...display, ...decision } } };
        }
      }
      // Discard the consumed decision and re-read the filtered list. It may
      // have changed membership or order, so its previous cursor is stale.
      notice = decision.done ?? 'conflict';
      filters = previous.filters;
    } else if (previous.draft && action !== 'list') {
      check(save);
      const result = await revise(read, save, previous.draft, form);
      const eligibility = decisions && result.state?.mode === 'preview'
        ? await inspect(decisions, result.state.course, result.state) : undefined;
      return { state: { ...previous, draft: result.state, decision: eligibility?.reference },
        view: { draft: result.view, decision: eligibility?.view } };
    } else if (previous.history || previous.draft || previous.decision || previous.choices) {
      if (action !== 'list') {
        check(previous.history);
        return auditPage(read, previous, previous.history.course, move(previous.history.pages, action));
      }
      filters = previous.filters;
      pages = previous.pages.slice(0,-1);
      expected = previous.total;
      recovered = previous.recovered;
    } else {
      filters = { editorial: form.get('editorial')!, quality: form.get('quality')!, institution: form.get('institution')! };
      check((!filters.editorial || editorial.includes(filters.editorial))
        && (!filters.quality || quality.includes(filters.quality))
        && (!filters.institution || previous.institutions.some((_,i) => String(i) === filters.institution)));
      const changed = filters.editorial !== previous.filters.editorial || filters.quality !== previous.filters.quality
        || filters.institution !== previous.filters.institution;
      check(['filter','next','previous'].includes(action) || /^(?:history|open|retire):(?:[0-9]|1[0-9])$/.test(action));
      if (!changed && action !== 'filter') {
        if (action.includes(':')) {
          const course = previous.pages.at(-1)?.ids[Number(action.split(':')[1])];
          check(course && !previous.captures?.[Number(action.split(':')[1])]);
          if (action.startsWith('history:')) return auditPage(read, previous, course, []);
          check(save);
          if (action.startsWith('retire:')) {
            check(decisions);
            const available = await inspect(decisions, course);
            return { state: { ...previous, choices: available.choices, decision: available.reference }, view: { decision: available.view } };
          }
          const result = await openDraft(read, course);
          return { state: { ...previous, draft: result.state }, view: { draft: result.view } };
        }
        pages = move(previous.pages, action);
        expected = previous.total;
        recovered = previous.recovered;
      }
    }
  }

  }
  let issues=previous?.issues;
  let catalog=previous?.catalog;
  if (!institutions) {
    const result=await read('admin_get_course_queue_facets', {});
    institutions ??= facets(result);
    catalog=Array.isArray(row(result).analysis);
    if(catalog && !previous) filters.editorial='';
    const reasons=new Map([['identity','identidad de la ficha'],['date','fecha de inicio'],['schedule','horario'],
      ['classification','categoría'],['evidence','evidencia de origen'],['mode','modalidad']]);
    const entries=row(result).issues ?? [];
    check(Array.isArray(entries) && entries.length<=306);
    issues=entries.map(item=>{
      check(text(item?.institution) && reasons.has(item.reason) &&
        typeof item.source==='string' && item.source.length<=2048);
      if (item.reason==='mode') check(text(item.course));
      const title=item.reason==='mode' ? item.institution+' · '+item.course : item.institution;
      return {label:title+' · Revisa '+reasons.get(item.reason),source:item.source};
    });
  }
  check(institutions);
  const args = {
    p_editorial_status: filters.editorial || null, p_quality_status: filters.quality || null,
    p_institution_slug: filters.institution ? institutions[Number(filters.institution)].slug : null,
  };
  for (;;) {
    const last = pages.at(-1)?.end;
    const data = await read('admin_get_course_queue_filtered', {
      p_first: size, p_after_cursor: last ? JSON.stringify({ id: last.id, updated_at: last.time }) : null, ...args,
    });
    const page = validatePage(data, pages, false);
    const captures:string[]=[];
    const items = page.items.map(item => {
      const c=item.capture;
      if(c!=null) check(catalog && count(c.readings) && c.readings>0 && typeof c.source==='string' && c.source.length<=2048 &&
        Array.isArray(c.gaps) && c.gaps.every(text) && typeof c.editable==='boolean' && typeof c.private==='boolean');
      captures.push(c ? item.course_id : '');
      check(text(item.course_name) && text(item.institution_name) && editorial.includes(item.editorial_status)
        && quality.includes(item.quality_status) && (!args.p_editorial_status || item.editorial_status === args.p_editorial_status)
        && (!args.p_quality_status || item.quality_status === args.p_quality_status)
        && (!args.p_institution_slug || item.institution_slug === args.p_institution_slug)
        && institutions.some(i => i.slug === item.institution_slug && i.name === item.institution_name));
      return { ...(c ? {capture:c} : {}), name: item.course_name, institution: item.institution_name,
        editorial: item.editorial_status, quality: item.quality_status };
    });
    const { total,readings } = row(await read('admin_count_course_queue_filtered', args));
    check(count(total) && (!catalog || count(readings)));
    const offset = pages.length * size;
    const more = page.pages.at(-1)?.more ?? false;
    if ((expected !== undefined && expected !== total) || (last && !items.length)
        || items.length !== Math.min(size, total - offset) || more !== (total > offset + size)) {
      // A moving row can leave the last page empty despite an unchanged count.
      // Never retry a failed RPC. Allow one restart per filter selection.
      check(expected !== undefined && !recovered);
      recovered = true;
      pages = [];
      expected = undefined;
      continue;
    }
    return {
      state: { institutions, issues, ...(catalog ? {catalog,captures} : {}), filters, pages: page.pages, total, recovered },
      view: { items, issues, ...(catalog ? {catalog,readings} : {}), filters, notice, canDraft: !!save, canDecide: !!save && !!decisions, institutions: institutions.map(i => i.name), total, more,
        number: pages.length + 1, restarted: recovered && expected === undefined },
    };
  }
}
