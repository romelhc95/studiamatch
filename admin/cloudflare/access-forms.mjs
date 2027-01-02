import { settingsPage } from './management.mjs';
import { draftFields } from './draft-fields.mjs';
export const style = `
  :root {
    color-scheme: light;
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    color: #16213b;
    background: #f5f7fc;
    line-height: 1.5;
    -webkit-text-size-adjust: 100%;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    min-height: 100dvh;
    display: grid;
    place-items: center;
    padding: clamp(1rem, 4vw, 2rem);
    background: radial-gradient(ellipse at 12% 0%, #e5e9ff, transparent 62%),
                radial-gradient(ellipse at 95% 95%, #e1efff, transparent 55%);
  }
  main {
    width: min(100%, 26rem);
    min-width: 0;
    padding: clamp(1.25rem, 6vw, 2.25rem);
    background: white;
    border: 1px solid #dbe2f0;
    border-radius: 1.25rem;
    box-shadow: 0 1rem 3rem #2b3c7312, 0 .25rem .75rem #2b3c7308;
    overflow-wrap: anywhere;
  }
  header, .brand, .steps { display: flex; align-items: center; }
  header { justify-content: space-between; flex-wrap: wrap; gap: .75rem; }
  .brand { gap: .6rem; font-size: 1.15rem; font-weight: 780; letter-spacing: -.04em; }
  .mark {
    display: grid; place-items: center;
    width: 2.25rem; height: 2.25rem;
    background: #353bc0; color: white;
    border-radius: .7rem; letter-spacing: -.035em; font-size: .94rem;
  }
  .environment { font-size: .8rem; color: #535f77; font-weight: 500; }
  .steps { margin-top: 2rem; gap: .75rem; color: #3640ab; font-size: .875rem; font-weight: 650; }
  .progress { display: flex; flex: 1; gap: .35rem; }
  .progress span { height: .28rem; flex: 1; border-radius: 1rem; background: #e4e8f5; }
  .progress span:first-child, .progress.complete span { background: #4048c4; }
  h1 { margin: 1rem 0 .5rem; font-size: clamp(1.55rem, 5.3vw, 1.9rem); line-height: 1.22; letter-spacing: -.04em; }
  header + h1 { margin-top: 2rem; }
  p { margin: 0 0 1.5rem; color: #505c74; font-size: .98rem; }
  label { display: block; color: #222c43; font-weight: 600; font-size: .93rem; margin-top: 1rem; }
  input, button {
    display: block; width: 100%; min-width: 0; min-height: 3rem; padding: .7rem .85rem;
    font: inherit; font-size: 1rem; border-radius: .65rem;
  }
  input { margin-top: .4rem; color: #16213b; background: #fff; border: 1px solid #8793ac; font-weight: 400; }
  input[inputmode="numeric"] {
    text-align: center; font-size: 1.45rem; font-weight: 650;
    font-variant-numeric: tabular-nums; letter-spacing: .24em;
  }
  button {
    margin-top: 1.5rem; border: none; background: #343cbb; color: #fff;
    font-weight: 650; cursor: pointer;
  }
  button:hover { background: #282f99; }
  a { display: block; margin-top: 1rem; padding: .55rem; text-align: center; font-weight: 600;
    color: #333aa2; text-underline-offset: .2em; }
  :focus-visible { outline: 3px solid #215ccb; outline-offset: 3px; }
  section p { margin: .6rem 0; }
  h2 { margin: 1.75rem 0 .6rem; font-size: 1.1rem; }
  ol { margin: 0; padding-left: 1.4rem; }
  li { padding: .75rem .25rem; border-top: 1px solid #e4e8f5; overflow-wrap: anywhere; }
  li::marker { color: #454fb5; font-weight: 700; }
  .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 19rem),1fr)); gap: 0 1rem; }
  .draft label { min-width: 0; }
  textarea { font: inherit; font-weight: 400; font-size: 1rem; display: block; width: 100%; padding: .65rem;
    border: 1px solid #8793ac; background: white; color: inherit; border-radius: .55rem; margin-top: .35rem; resize: vertical; }
  dt { color: #353ba0; font-weight: 650; margin-top: .85rem; }
  dd { margin: .15rem 0; white-space: pre-wrap; }
  main:has(.draft), main:has(.filters), main:has(nav) { width: min(100%, 54rem); }
  .filters { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%, 10rem),1fr)); gap: .75rem; align-items: end; }
  @media (min-width: 54rem) {
    .filters { grid-template-columns: 1.4fr 1fr 1.2fr 1fr; }
  }
  .filters label { min-width: 0; margin: 0; }
  fieldset { min-width: 0; }
  main:has(.harvester) { width: min(100%, 48rem); }
  .harvester { margin: 1rem 0 2rem; }
  .harvester fieldset { margin: 0; border: 1px solid #dbe2f0; border-radius: .8rem; padding: .75rem; }
  .harvester legend { padding: 0 .3rem; color: #353ba0; font-weight: 650; }
  .harvester .positions { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,12rem),1fr)); gap: .65rem; }
  .harvester .find { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: .5rem; align-items: end; }
  .harvester .find > * { margin: 0; }
  .harvester .secondary button { background: #eef0ff; color: #31379b; margin-bottom: 0; }
  .harvester .secondary button:hover { background: #e0e4ff; }
  .harvester .actions { display: flex; gap: .4rem; flex-wrap: wrap; }
  .harvester .actions button { flex: 1 1 10rem; }
  .harvester summary { color: #333aa2; font-weight: 600; cursor: pointer; padding: .75rem 0; }
  .harvester [hidden] { display: none; }
  select { width: 100%; margin-top: .35rem; border: 1px solid #8793ac; padding: .5rem; border-radius: .5rem;
    min-height: 3rem; color: inherit; background: white; font: inherit; }
  nav { display: flex; gap: .5rem; }
  section button { margin: .5rem 0; }
  .filters button { margin: 0; }
  .admin-links { display: flex; flex-wrap: wrap; justify-content: space-between; }
  .admin-links a { margin-top: .3rem; }
  .schedules { scroll-margin-top: 1rem; }
  .pilot-order { overflow-wrap: anywhere; }
  .schedules article { margin: .8rem 0; padding: 1rem; border: 1px solid #dbe2f0; border-radius: .9rem; }
  .schedules article:focus { outline: 2px solid #696fd2; }
  .flow-title { display: flex; flex-wrap: wrap; gap: .4rem .75rem; align-items: center; }
  .flow-title h4, .flow-edit h5 { margin: 0; font-size: 1.05rem; }
  .flow-title span { border-radius: 1rem; padding: .18rem .65rem; font-size: .82rem; font-weight: 650; }
  .schedules .available, .schedules [role="status"] { color: #13634d; background: #e2f7ee; }
  .schedules .paused { color: #764309; background: #fff0d5; }
  .schedules button[value^="control:edit:"], .schedules button[value="control:back"] {
    background: #eef0ff; color: #31379b; margin: 0; min-height: 2.75rem; }
  #horarios article > form:has(> button[value^="control:edit:"]) { float: right; margin: 0 0 .4rem .5rem; }
  #horarios article > form button[value^="control:edit:"]:hover, .schedules button[value="control:back"]:hover { background: #e0e4ff; }
  .schedules dl { clear: both; margin: 0; border-top: 1px solid #e4e8f5; display: grid; gap: 0 .5rem;
    grid-template-columns: 1fr .86fr 1.65fr 1.34fr; font-size: .89rem; font-variant-numeric: tabular-nums; }
  .schedules dd { white-space: normal; }
  .schedules dt { margin-top: .6rem; font-size: .83rem; }
  .flow-edit { background: #f5f7fc; border-radius: .65rem; padding: .9rem; margin-top: .85rem; }
  .flow-edit p { font-size: .87rem; }
  .flow-edit select { font-weight: 400; }
  .flow-edit .week fieldset { margin: .9rem 0 0; border: none; padding: 0; }
  .flow-edit .week legend { font-weight: 600; font-size: .93rem; }
  .flow-edit .week fieldset div { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,7.7rem),1fr)); gap: .35rem; margin-top: .4rem; }
  .flow-edit .week fieldset label { margin: 0; display: flex; align-items: center; gap: .4rem; min-height: 2.75rem;
    cursor: pointer; padding: .4rem; border: 1px solid #ced6e6; background: white; border-radius: .6rem; font-weight: 500; }
  .flow-edit .week label:has(:checked) { color: #282f99; background: #eef0ff; border-color: #787fcd; }
  .flow-edit [type="checkbox"] { margin: 0; padding: 0; width: 1.1rem; height: 1.1rem; min-height: 0; accent-color: #343cbb; }
  .flow-edit:has([value="manual"]:checked) .week, .flow-edit:has([value="weekly"]:checked) .manual { display: none; }
  .schedules [role] { padding: .65rem; border-radius: .5rem; }
  .schedules [role="alert"] { background: #fff0ee; color: #982515; }
  @media (max-width: 46rem) {
    .schedules dl { grid-template-columns: 1fr 1fr; }
    .pilot-order { overflow-wrap: anywhere; }
  .schedules article { padding: .75rem; }
  }
  li button, button[value="list"] { width: auto; padding: .4rem .75rem; min-height: 2.75rem;
    font-size: .92rem; background: #eef0ff; color: #31379b; }
  li button:hover, button[value="list"]:hover { background: #e0e4ff; }
  @media (max-width: 23rem) {
    header { gap: .5rem; }
    .steps { margin-top: 1.5rem; }
    input[inputmode="numeric"] { letter-spacing: .14em; }
  }
  @media (forced-colors: active) {
    .progress span { border: 1px solid CanvasText; }
    .progress span:first-child, .progress.complete span { background: CanvasText; }
    button { border: 1px solid ButtonText; }
  }
`;

const forms = {
  login: {
    step: 1,
    title: 'Inicia sesión',
    description: 'Usa tu correo y contraseña de StudiaMatch. El formulario vence en 5 minutos. Si vence, vuelve al inicio.',
    fields: `<label>Correo electrónico
      <input name="email" type="email" autocomplete="username" maxlength="254" required>
    </label>
    <label>Contraseña
      <input name="password" type="password" autocomplete="current-password" required>
    </label>`,
    button: 'Continuar',
  },
  totp: {
    step: 2,
    title: 'Verifica tu acceso',
    description: 'Introduce el código de 6 dígitos de tu aplicación Authenticator.',
    fields: `<label>Código de verificación
      <input name="code" type="text" inputmode="numeric" autocomplete="one-time-code"
        pattern="[0-9]{6}" maxlength="6" required>
    </label>`,
    button: 'Verificar código',
  },
  logout: { title: 'Panel de administración', button: 'Cerrar sesión' },
};

const back = '<a href="/admin/login">Volver al inicio</a>';

// Static bytes only. The CSP digest is checked against the served HTML in free.test.mjs.
const checkLogin = `(() => {
  const form = document.querySelector('form');
  const csrf = form.querySelector('input[name="csrf"]');
  const button = form.querySelector('button');
  const notice = document.getElementById('login-notice');
  let busy = false;
  let check;
  const cancel = () => check?.abort();
  const warn = message => {
    notice.textContent = message;
    notice.hidden = false;
  };
  const interrupted = () => {
    busy = button.disabled = false;
    warn('La comprobación se interrumpió. Tus datos siguen en el formulario. Pulsa Continuar para volver a intentarlo.');
  };
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancel(); });
  window.addEventListener('pagehide', cancel);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!event.isTrusted || busy || document.hidden) return;
    notice.hidden = true;
    busy = button.disabled = true;
    check = new AbortController();
    const { signal } = check;
    const start = performance.now();
    const wall = Date.now();
    const timer = setTimeout(cancel, 10000);
    const invalid = 'No pudimos comprobar el formulario. Si ya iniciaste el acceso en otra pestaña, continúa allí. Para empezar de nuevo, vuelve al inicio.';
    let proof;
    try {
      const result = await fetch('/admin/login', {
        mode: 'same-origin', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
        headers: { 'X-SM-Login-Form': csrf.value }, signal,
      });
      if (result.status !== 200 || result.redirected || result.url !== location.origin + '/admin/login'
          || result.headers.get('Content-Type') !== 'text/plain;charset=UTF-8') return warn(invalid);
      proof = await result.text();
    } catch {
      return interrupted();
    } finally {
      clearTimeout(timer);
      check = null;
    }
    const elapsed = Date.now() - wall;
    if (!/^[0-9a-f]{64}$/.test(proof) || proof.length !== 64 || elapsed < 0
        || form.action !== location.origin + '/access/login' || form.method !== 'post') return warn(invalid);
    if (signal.aborted || document.hidden || elapsed >= 10000 || performance.now() - start >= 10000) {
      return interrupted();
    }
    if (!form.reportValidity()) {
      busy = button.disabled = false;
      return;
    }
    csrf.value = proof;
    try {
      HTMLFormElement.prototype.submit.call(form);
    } catch {
      warn('No pudimos confirmar el envío. Comprueba el estado de tu acceso antes de volver al inicio.');
    }
  });
})();`;

const checkTotp = `(() => {
  const form = document.querySelector('form');
  const button = form.querySelector('button');
  const notice = document.getElementById('totp-status');
  let busy = false;
  form.addEventListener('submit', event => {
    if (busy || !event.isTrusted) {
      event.preventDefault();
      return;
    }
    busy = true;
    button.disabled = true;
    notice.textContent = 'Verificando tu acceso…';
  });
})();`;

function render(title, label, content, status = 200, script = '') {
  const page = `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>${title} · StudiaMatch</title>
  <style>${style}</style>
</head>
<body>
  <main>
    <header>
      <strong class="brand"><span class="mark" aria-hidden="true">SM</span>StudiaMatch</strong>
      <span class="environment">${label}</span>
    </header>
    ${content}
  </main>${script ? `<script>${script}</script>` : ''}
</body>
</html>`;
  return new Response(page, { status, headers: {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'no-store, private',
    'Content-Security-Policy': "default-src 'none'; style-src 'sha256-f/Lk1K6YSQAcQk7xMfdeKZ71ELSQbYvFH/jbssyxtY8='; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
      + (script === checkLogin ? "; script-src 'sha256-+DzncbvuKPqfnLiobCjzS1sxvRUqQxhyvJe6Mq+Om/o='; connect-src 'self'"
        : script === checkTotp ? "; script-src 'sha256-n4FZkqq2KH2W3Lspgn5hODrse1BnKpoerxC/15hAKMQ='" : ""),
    'X-Robots-Tag': 'noindex, nofollow',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'same-origin',
  } });
}

export function stalePage(label) {
  return render('Vista anterior', label, '<h1>Esta vista ya no está vigente</h1><a href="/admin/">Actualizar panel</a>', 409);
}

const states = { pending_review: 'Pendiente de revisión', draft: 'Borrador', published: 'Publicado' };
const grades = { pending: 'Pendiente', complete: 'Completa', blocked: 'Bloqueada' };

function reviewFields(missing) {
  const names={name:'Nombre',institution_name:'Institución',url:'Fuente',slug:'Identificador',
    category_name:'Categoría',mode:'Modalidad',duration:'Duración'};
  if(!Array.isArray(missing) || !missing.length)return '';
  const list=Object.keys(names).filter(k=>missing.includes(k)).map(k=>names[k]).join(', ');
  return list ? '<p role="status"><strong>Revisión necesaria · '+list+'</strong><br>Falta un valor único y válido. Contrasta la fuente y justifica la corrección antes de publicar.</p>' : '';
}

function original(source) {
  try {
    if(typeof source!=="string")throw Error();
    const url=new URL(source);
    if (url.protocol==='https:' && !url.username && !url.password && !url.hash && !url.search
        && url.href===source && url.pathname!=='/' && !/["'<>\s]/.test(source)) {
      return '<a target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="'+source.replaceAll('&','&amp;')+'">Fuente original · '+source.replaceAll('&','&amp;')+'</a>';
    }
  } catch {}
  return '<p>Fuente original sin verificar</p>';
}

function timeline(draft,escape) {
  const changes=draft?.changes;
  if(!Array.isArray(changes))return '';
  const show=v=>v==null?'Sin dato':escape(String(v));
  const rows=list=>list.length?'<ol>'+list.map(c=>`<li><strong>${show(draftFields[c.field])}</strong>
    · ${show(c.before)} → ${show(c.after)}<br><small>${show(c.author)} · ${show(c.role)} ·
    ${show(c.at)} · revisión ${show(c.revision)}</small></li>`).join('')+'</ol>':'<p>Sin cambios.</p>';
  const last=draft.lastDecision;
  return `<section aria-label="Trazabilidad de la edición"><h3>Cambios desde la última publicación</h3>
    ${rows(changes.filter(c=>c.recent))}<details><summary>Historial completo de campos</summary>${rows(changes)}</details>
    ${last?`<p>Última decisión · ${last.action==='approve'?'Publicación':'Retiro'} · revisión ${show(last.revision)}
      · ${show(last.author)} · ${show(last.role)} · ${show(last.at)} · ${show(last.reason)}</p>`:''}</section>`;
}

function draftPanel(queue, escape, button) {
  const { mode, version, values, institution, saved, invalid } = queue.draft;
  if (mode === 'conflict') return `<h2>La revisión cambió</h2>
    <p role="alert">Vuelve a la cola y abre la versión actual. No se sobrescribió el cambio.</p>
    <a href="/admin/">Actualizar la cola</a>`;
  const hidden = `<input type="hidden" name="view" value="${queue.csrf}">`;
  const fields = Object.entries(draftFields).map(([key, label]) => {
    const value = escape(String(values[key] ?? ''));
    return mode !== 'preview'
      ? `<label>${label}<textarea ${mode === 'saved' ? 'readonly' : ''} name="${key}" rows="${['description_long','syllabus'].includes(key) ? 4 : 2}"
          ${key === 'price_pen' ? 'inputmode="decimal"' : ''}>\n${value}</textarea></label>`
      : `<dt>${label}</dt><dd>${value || 'Sin confirmar'}</dd>`;
  }).join('');
  const title = mode === 'preview' ? 'Vista previa del borrador' : 'Editar borrador';
  return `<section class="draft" aria-label="Borrador editorial">
    ${mode==='edit'?original(queue.draft.source)+reviewFields(queue.draft.missing):''}
    <h2>${title}</h2>
    <p>${escape(institution)} · Revisión ${escape(String(queue.draft.revision??version))}</p>
    ${saved && mode === 'saved' ? `<p role="status" tabindex="-1" autofocus><strong>Borrador guardado</strong> · Guardado por ti · ${escape(saved.replace('T',' ').replace('Z',' UTC'))}</p>` : ''}
    <p>Guardar no publica. El inicio en texto no cambia la fecha verificada.</p>
    ${invalid ? '<p role="alert" tabindex="-1" autofocus>No se guardaron los cambios. Revisa el motivo y modifica al menos un campo sin vaciarlo. Usa un precio no negativo con punto decimal.</p>' : ''}
    ${mode === 'edit' ? `<form method="post" action="/admin/" autocomplete="off">
      ${hidden}<div class="fields">${fields}</div>
      <label>Motivo del cambio (8 a 1000 caracteres)<textarea name="reason" required minlength="8" maxlength="1000">\n${invalid ? escape(queue.draft.inputReason) : ''}</textarea></label>
      ${button('save','Guardar borrador')}
    </form>` : mode === 'preview' ? (queue.decision?.display ? '' : `<dl>${fields}</dl>`) : ''}
    <form method="post" action="/admin/">
      ${hidden}<input type="hidden" name="editorial"><input type="hidden" name="quality"><input type="hidden" name="institution">
      ${mode === 'saved' || (mode==='edit' && queue.draft.pending) ? button('preview','Vista previa') : ''}
      ${mode==='edit' && queue.draft.pending?'<small>Se verá la última revisión guardada. Guarda antes de salir del editor.</small>':''}
      ${mode !== 'edit' ? button('edit','Volver a editar') : ''}
      ${button('list',mode === 'edit' ? 'Volver a la cola sin guardar' : 'Volver a la cola')}
    </form>
    ${queue.memberRole==='admin' && mode==='edit'?`<details><summary>Calidad y archivo</summary>
      <form action="/admin/" method="post">${hidden}
      <label>Estado<select name="value"><option value="pending">Pendiente</option><option value="blocked">Bloqueada</option>
      <option value="complete">Completa</option><option value="archive">Archivar después de retirar</option></select></label>
      <label>Motivo<textarea name="reason" minlength="8" maxlength="1000" required></textarea></label>
      ${button('control:quality','Confirmar estado')}</form></details>`:''}
    ${timeline(queue.draft,escape)}
    ${mode === 'saved' ? `<div class="fields">${fields}</div>` : ''}
  </section>`;
}

function decisionPanel(queue, escape, button) {
  const item = queue.decision;
  const back = queue.draft ? '' : `<form method="post" action="/admin/">
    <input type="hidden" name="view" value="${queue.csrf}">
    <input type="hidden" name="editorial"><input type="hidden" name="quality"><input type="hidden" name="institution">
    ${button('list','Volver a la cola')}</form>`;
  if (item.blocked) return `<p role="alert">No hay una edición verificada para esta decisión.</p>${back}`;
  if (item.choices) return `<section aria-label="Ediciones publicadas">
    <h2>¿Qué edición quieres retirar?</h2>
    <form method="post" action="/admin/" autocomplete="off">
      <input type="hidden" name="view" value="${queue.csrf}">
      <input type="hidden" name="editorial" value=""><input type="hidden" name="quality" value="">
      <input type="hidden" name="institution" value="">
      <ol>${item.choices.map((ref, i) => `<li>${escape(ref.name)} · ${escape(ref.institution)}
        ${button('edition:' + i, 'Revisar inicio ' + escape(ref.date) + ' · Revisión ' + ref.revision)}</li>`).join('')}</ol>
    </form>${back}
  </section>`;
  const publish = item.action === 'publish';
  return `<section aria-label="Decisión editorial">
    <h2>${publish ? 'Publicar esta revisión' : 'Retirar la edición publicada'}</h2>
    <p>${escape(item.name)} · ${escape(item.institution)}<br>
      Inicio ${escape(item.date)} · Revisión ${item.revision}</p>
    <form method="post" action="/admin/" autocomplete="off">
      <input type="hidden" name="view" value="${queue.csrf}">
      ${item.invalid ? '<p role="alert" tabindex="-1" autofocus>Revisa el motivo. Escribe de 8 a 1000 caracteres sin contar los espacios de los extremos.</p>' : ''}
      <label>${publish?'Justificación de publicación':'Motivo del retiro'} (8 a 1000 caracteres)<textarea name="reason" required minlength="8" maxlength="1000">\n${item.invalid ? escape(item.inputReason) : ''}</textarea></label>
      ${button(item.action, publish ? 'Aprobar y publicar esta edición' : 'Confirmar retiro de esta edición')}
    </form>${back}
  </section>`;
}

function captureInfo(x, i, button) {
  const labels={mode:'modalidad',duration:'duración',name:'nombre',url:'URL',institution_name:'institución',category_name:'categoría',slug:'identificador'};
  const follow={current:'Coincidencia registrada',date_changed:'Fecha modificada',retired:'Retirado',hold:'Verificación pendiente',uncertain:'Sin confirmar'};
  return '<p>'+original(x.source)+' · '+x.readings+(x.readings===1?' lectura FG2 · ':' lecturas FG2 · ')+(x.private?'Privado':'Apta para Site')+
    '<br>FG3 · '+(Object.hasOwn(follow,x.monitor)?follow[x.monitor]:'Sin seguimiento')+
    (x.changed?'<br>Revisar cambios de origen. El borrador anterior no se aplica.':'')+
    (x.gaps.length?'<br>Revisar · '+x.gaps.map(k=>Object.hasOwn(labels,k)?labels[k]:'evidencia').join(', '):'')+
    '</p>'+(x.editable?button('capture:'+i,'Editar borrador privado'):button('capture:'+i,'Ver ficha privada'));
}

function pendingReview(queue) {
  if (queue === undefined) return '';
  if (!queue) return '<p role="alert">No se pudo verificar la cola.</p><a href="/admin/">Volver al principio</a>';
  const escape = value => value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  const button = (action, label) => `<button type="submit" name="move" value="${action}">${label}</button>`;
  if(queue.capturePublished&&queue.memberRole==='user')return '<p role="status">Ficha publicada.</p><a href="/admin/">Volver al catálogo</a>';
  if(queue.capture&&(queue.memberRole==='admin'||(queue.memberRole==='user'&&queue.capture.reviewer===true))){
    const x=queue.capture;
    const fields={name:'Nombre',mode:'Modalidad',duration:'Duración',description_long:'Descripción'};
    return `<section><h2>${x.preview?'Vista previa privada':'Editar borrador privado'}</h2>
      ${x.service?'<p>Estado público · '+(x.visible?'Publicado':'Privado')+'</p>':''}
      ${original(x.source)}<p>${escape(x.institution)} · ${escape(x.category||'Categoría pendiente')} · Inicio ${escape(x.start||'Por revisar')}</p>
      ${x.changed?'<p role="status">Revisa la nueva evidencia. Las correcciones anteriores quedan en el historial.</p>':''}
      ${x.history?.length?`<details><summary>Historial de correcciones</summary>
        ${x.history.map(h=>`<article><h3>Versión ${h.version} · Edición ${escape(h.edition)} · Inicio ${escape(h.start)}</h3>
          ${original(h.source)}<p>${escape(h.author)} · ${escape(h.role)} · ${escape(h.date)}</p>
          <p>Motivo · ${escape(h.reason)}</p>
          ${Object.entries(h.changes).map(([k,c])=>`<p><strong>${k==='publication'?'Decisión editorial':fields[k]}</strong><br>Antes · ${escape(c.before??'Sin dato')}<br>Después · ${escape(c.after)}</p>`).join('')}</article>`).join('')}
        <form method="post" action="/admin/"><input type="hidden" name="view" value="${queue.csrf}">
        ${x.newer?button('capture-newer','Más recientes'):''}${x.older?button('capture-older','Más antiguas'):''}</form></details>`:''}
      ${x.message?'<p role="status">'+escape(x.message)+'</p>':''}
      ${x.author?'<p>Última edición · '+escape(x.author)+' · '+escape(x.reason)+'</p>':''}
      <form method="post" action="/admin/"><input type="hidden" name="view" value="${queue.csrf}">
      ${Object.entries(fields).map(([k,label])=>x.preview?
        '<p><strong>'+label+'</strong> · '+escape(x.fields[k]||'Por revisar')+'</p>':
        '<label>'+label+'<textarea name="'+k+'" maxlength="'+(k==='description_long'?10000:500)+'">'+escape(x.fields[k]??'')+'</textarea></label>').join('')}
      ${x.preview?'':'<label>Motivo (8 a 500 caracteres)<textarea name="reason" maxlength="500"></textarea></label>'+
        button('capture-save','Guardar sin publicar')+
        (x.service?(x.visible?(queue.memberRole==='admin'?button('capture-withdraw','Retirar'):''):button('capture-publish','Validar y publicar')):'')+button('capture-preview','Vista previa de lo guardado')}
      ${button('capture-back','Volver al catálogo')}</form></section>`;
  }
  if (queue.controls && queue.memberRole==='admin') return settingsPage(queue,escape,button);
  if (queue.decision) return (queue.draft ? draftPanel(queue, escape, button) : '') + decisionPanel(queue, escape, button);
  if (queue.draft) return draftPanel(queue, escape, button);
  const navigation = `<nav aria-label="Páginas">
    ${queue.number > 1 ? button('previous', 'Anterior') : ''}
    ${queue.more ? button('next', 'Siguiente') : ''}
  </nav>`;
  const start = (queue.number - 1) * 20 + 1;
  const select = (name, title, choices) => `<label>${title}
    <select name="${name}">${Object.entries(choices).map(([value, label]) =>
      `<option value="${value}"${queue.filters[name] === value ? ' selected' : ''}>${escape(label)}</option>`).join('')}
    </select></label>`;
  const content = queue.events ? `
    <input type="hidden" name="editorial"><input type="hidden" name="quality"><input type="hidden" name="institution">
    <h2>Historial · Página ${queue.number}</h2>
    ${button('list', 'Volver a la cola')}
    ${queue.events.length ? `<ol start="${start}">${queue.events.map(event =>
      `<li><strong>${escape(event.action)}</strong><br>${escape(event.date)}</li>`).join('')}</ol>`
      : '<p>Sin eventos registrados.</p>'}` : `
    <h2>${queue.catalog?'Catálogo de cursos':'Cola editorial'}</h2>
    ${queue.notice === 'conflict'
      ? '<p role="alert" tabindex="-1" autofocus>La revisión o la vigencia cambió. No se aplicó la decisión.</p>'
      : queue.notice ? `<p role="status" tabindex="-1" autofocus><strong>${queue.notice === 'publish' ? 'Publicación confirmada' : 'Retiro confirmado'}</strong></p>` : ''}
    <div class="filters">
      ${select('editorial', 'Estado editorial', { '': 'Todos', ...states })}
      ${select('quality', 'Calidad', { '': 'Todas', ...grades })}
      ${select('institution', 'Institución', { '': 'Todas', ...queue.institutions })}
      ${button('filter', 'Aplicar filtros')}
    </div>
    ${queue.restarted ? '<p role="status">La cola cambió. Volvimos a la primera página.</p>' : ''}
    ${queue.issues?.length?'<h3>Sin edición acreditada</h3><ul>'+queue.issues.map(item=>'<li>'+escape(item.label)+' · '+original(item.source)+'</li>').join('')+'</ul>':''}
    <p><strong>Total · ${queue.total}${queue.catalog?' · Lecturas FG2 · '+queue.readings:''}</strong>${queue.total ? ` · Página ${queue.number} de ${Math.ceil(queue.total / 20)}` : ''}</p>
    ${queue.items.length ? `<ol start="${start}">${queue.items.map((item,i) =>
      `<li><strong>${escape(item.name)}</strong><br>${escape(item.institution)}<br>
      <small>${states[item.editorial]} · Calidad ${grades[item.quality].toLowerCase()}</small>
      ${item.capture ? captureInfo(item.capture,i,button) : `${queue.canDraft ? button('open:' + i, 'Abrir curso') : ''}${button('history:' + i, 'Ver historial')}
      ${queue.memberRole!=='user' && queue.canDecide && item.editorial === 'published' ? button('retire:' + i, 'Revisar retiro') : ''}`}</li>`).join('')}</ol>`
      : `<p>${queue.filters.editorial === 'pending_review' ? 'No hay cursos pendientes de revisión' : 'No hay cursos'} con estos filtros.</p>`}`;
  return `<section aria-label="Cola editorial">
    <form method="post" action="/admin/">
      <input type="hidden" name="view" value="${queue.csrf}">
      ${content}${navigation}
    </form>
  </section>${queue.memberRole==='admin'?`<form method="post" action="/admin/"><input type="hidden" name="view" value="${queue.csrf}">${button('control:open','Administrar portal')}</form>`:''}${queue.inbox ?? ''}`;
}

function identityBlock(role,queue){
  const line=value=>typeof value==='string'
    ? '<p>'+value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')+'</p>' : '';
  return `<section aria-label="Identidad activa">
        <p>Sesión verificada en el servidor</p>
        ${line(queue?.workName)}${line(queue?.email)}
        <p>Rol activo · ${role === 'admin' ? 'Administrador' : 'Usuario'}</p>
      </section>`;
}

export function formPage(action, csrf, role, label, deadline, renew = false, queue, uncertain = false, privateDetail) {
  if (action==='logout' && queue?.memberRole===role && (role==='admin'||(role==='user'&&queue?.capture?.reviewer===true)) && queue?.capture?.preview && privateDetail && !uncertain) {
    const controls=identityBlock(role,queue)+pendingReview(queue)+`<form method="post" action="/access/logout">
      <input type="hidden" name="csrf" value="${csrf}"><button type="submit">Cerrar sesión</button></form>`;
    return privateDetail(queue.capture.display,controls);
  }
  if (action === 'logout' && (role === 'admin' || (role==='user' && queue?.memberRole==='user')) && queue?.draft?.mode === 'preview'
      && queue.decision?.action === 'publish' && queue.decision.display && !uncertain) {
    const controls = identityBlock(role,queue) + pendingReview(queue) + `<form method="post" action="/access/logout">
      <input type="hidden" name="csrf" value="${csrf}"><button type="submit">Cerrar sesión</button></form>`;
    return privateDetail(queue.decision.display, controls);
  }
  const form = forms[action];
  const steps = form.step ? `<div class="steps">
      <span>Paso ${form.step} de 2</span>
      <div class="progress${form.step === 2 ? ' complete' : ''}" aria-hidden="true"><span></span><span></span></div>
    </div>` : '';
  const content = action === 'logout'
    ? identityBlock(role,queue)
    : `<p>${renew ? 'Usa tu correo y contraseña de StudiaMatch. Después, confirma tu acceso con Authenticator.' : form.description}</p>${form.fields}`;
  return render(form.title, label, `${steps}
    <h1>${form.title}</h1>
    <form method="post" action="/access/${action}">
      <input type="hidden" name="csrf" value="${csrf}">
      ${deadline ? `<input type="hidden" name="deadline" value="${deadline}">` : ''}
      ${content}
      <button type="submit">${form.button}</button>
    </form>
    ${action === 'totp' ? '<div id="totp-status" role="status" aria-live="polite" aria-atomic="true"></div>' : ''}
    ${renew ? `<noscript>El formulario vence en 5 minutos. Si vence, vuelve al inicio.</noscript>
    <p id="login-notice" role="alert" hidden></p>` : ''}
    ${uncertain === 'decision' ? '<p role="alert">No se pudo confirmar la decisión. Consulta el historial antes de continuar.</p>' : uncertain ? '<p role="alert">No se pudo confirmar el guardado. Comprueba la versión y el historial antes de editar de nuevo.</p>' : ''}
    ${action === 'logout' && (role === 'admin' || (role==='user' && queue?.memberRole==='user')) ? pendingReview(queue) : ''}
    ${action === 'logout' ? '' : back}`, queue === null ? 503 : queue?.draft?.mode === 'conflict' || queue?.notice === 'conflict' ? 409 : queue?.draft?.invalid ? 422 : 200,
    action === 'totp' ? checkTotp : renew ? checkLogin : '');
}

export function verifyingAccess(label) {
  const title = 'Verificación en curso';
  return render(title, label, `<h1>${title}</h1>
    <p role="alert">Ya recibimos el primer envío. Espera a que termine sin volver a enviar el código.</p>
    <a href="/admin/">Comprobar acceso al panel</a>`, 403);
}

export function expiredFlow(label) {
  const title = 'Reinicia el acceso';
  return render(title, label, `<h1>${title}</h1>
    <p role="alert">Este formulario ya no está disponible. Vuelve al inicio para abrir uno nuevo.</p>
    ${back}`, 403);
}

export function accessError(response, label) {
  const title = 'No pudimos verificar tu acceso';
  const page = render(title, label, `<h1>${title}</h1>
    <p role="alert">Vuelve al inicio para intentarlo de nuevo.</p>
    ${back}`, response.status);
  const retry = response.headers.get('Retry-After');
  if (retry !== null) page.headers.set('Retry-After', retry);
  return page;
}
