import {integrations,compatible,modelName} from './harvester-models.mjs';
// Formularios de gestión. Las únicas referencias expuestas son posiciones en
// la vista privada, de un solo uso. No aceptar roles del actor ni UUID del cliente.
const stations={
  FG1:['Descubrimiento','Busca la ficha del curso en la fuente autorizada.'],
  FG2:['Extracción','Lee la ficha, organiza los datos del curso y comprueba su calidad.'],
  FG3:['Seguimiento','Verifica si la ficha publicada sigue disponible y registra los cambios.'],
};
const week=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
const dayFields=week.map((_,i)=>'day'+(i+1));
function clock(minute){
  return [Math.floor(minute/60),minute%60].map(n=>String(n).padStart(2,'0')).join(':');
}
function editable(row){
  return row && Object.hasOwn(stations,row.station) && typeof row.paused==='boolean' &&
    typeof row.scheduleRevision==='string' && row.scheduleRevision.startsWith(row.station+':') &&
    Array.isArray(row.days) && row.days.every((n,i)=>Number.isInteger(n) && n>=1 && n<=7 && (!i || row.days[i-1]<n)) &&
    (row.days.length===0)===(row.minute===null) &&
    (row.minute===null || (Number.isInteger(row.minute) && row.minute>=0 && row.minute<1440));
}

export function controlFields(move,form) {
  if(!move?.startsWith('control:'))return;
  const fields=['view','move'];
  if(/^control:edit:FG[123]$/.test(move) || move==='control:back')return fields;
  if(move==='control:directory')return [...fields,'slot'];
  if(move==='control:search')return [...fields,'query'];
  if(/^control:select:[012]$/.test(move))return [...fields,'provider'];
  const provider=move.split(':')[2];
  if(Object.hasOwn(integrations,provider)){
    if(move==='control:catalog:'+provider)return provider==='cloudflare'?fields:[...fields,'key'];
    if(move==='control:put:'+provider)return [...fields,'model','reason'];
  }
  switch(move){
    case 'control:open':return fields;
    case 'control:invite':return [...fields,'workName','address','role','reason'];
    case 'control:schedule':return [...fields,'station','status','frequency','time','reason',
      ...dayFields.filter(key=>form?.has(key))];
    case 'control:quality':return [...fields,'value','reason'];
    default:return [...fields,'reason'];
  }
}

function check(value){if(!value)throw Error('Operación no confirmada');}
export async function controlPage(request,execute,capabilities,digest) {
  const {form,previous}=request;
  const action=form.get('move').slice(8);
  const reason=form.get('reason')?.trim();
  let status,selected,choice,entries,message,editing,focus,notice,draftSchedule;
  const fg2=controls=>controls.flows.find(f=>f.station==='FG2');
  let menu;
  if(action.startsWith('edit:') || action==='back'){
    const station=action==='back'?previous?.editing:action.slice(5);
    if(editable(previous?.controls?.flows.find(r=>r.station===station))){
      focus=station;
      if(action!=='back')editing=station;
    }else status='unknown';
  }else if(action==='directory'||action==='search'){
    // Usar el corte privado de la vista, sin enviar la búsqueda al directorio.
    try{
      const search=action==='search',slot=search?previous.menu.slot:Number(form.get('slot'));
      const {chain,generation}=fg2(previous.controls);
      check((search || /^[012]$/.test(form.get('slot'))) && Number.isInteger(slot) && slot<=chain.length);
      const directory=search?previous.menu:await capabilities.directory(true);
      if(directory.source!=='index'){
        menu={slot,source:'offline',enabled:[],generation};
      }else{
        check(!search || directory.generation===generation);
        const all=directory.entries;
        const term=search?form.get('query').trim().toLowerCase():'';
        check(term.length<=120 && Array.isArray(all) && all.length>0 && all.length<=1000);
        entries=all.filter(row=>[row.id,row.name].some(v=>v.toLowerCase().includes(term)));
        const available=Object.keys(integrations).filter(code=>directory.enabled.includes(code) &&
          all.some(row=>row.id===(integrations[code].directory??code)));
        const matches=available.filter(code=>entries.some(row=>row.id===(integrations[code].directory??code)));
        menu={slot,generation,source:'index',entries:all,enabled:available,matches,total:all.length};
      }
    }catch{
      const slot=action==='search'?previous?.menu?.slot:Number(form.get('slot'));
      if(Number.isInteger(slot) && slot>=0 && slot<3)menu={slot,source:'offline',enabled:[]};
      else status='unavailable';
    }
  }else if(action.startsWith('select:')){
    try{
      const provider=form.get('provider'),slot=Number(action.slice(7));
      const {generation,chain}=fg2(previous.controls);
      const list=previous.menu;
      check(/^select:[012]$/.test(action) && form.getAll('provider').length===1 && !form.has('key') &&
        list?.source==='index' && list.slot===slot && list.generation===generation && list.matches.includes(provider) &&
        slot<=chain.length && !chain.some((r,i)=>i!==slot && r.provider===provider));
      selected={provider,slot,generation};
      menu={slot};
    }catch{status='unavailable';}
  }else if(action.startsWith('catalog:')){
    const provider=action.slice(8);
    try{
      check(previous?.selected?.provider===provider && form.getAll('key').length===(provider==='cloudflare'?0:1));
      const {slot,generation}=previous.selected;
      menu={slot};
      selected=previous.selected;
      const options=await capabilities.catalog(provider,form.get('key')??undefined);
      check(Array.isArray(options) && options.length && options.every(o=>o.provider===provider &&
        compatible(provider,o.model)) && new Set(options.map(o=>o.model)).size===options.length);
      choice={provider,slot,options,generation,until:Date.now()+300000};
      selected=undefined;
    }catch{status='unavailable';}
  }else if(action==='schedule'){
    const station=previous?.editing, state=form.get('status');
    const prior=previous?.controls?.flows.find(r=>r.station===station);
    const manual=form.get('frequency')==='manual';
    const hour=manual?'':form.get('time');
    const days=manual?[]:dayFields.flatMap((key,i)=>form.has(key)?[i+1]:[]);
    const validTime=manual || /^([01]\d|2[0-3]):[0-5]\d$/.test(hour);
    const validState=['pause','resume'].includes(state);
    if(!editable(prior) || station!==form.get('station') || (!manual && form.get('frequency')!=='weekly')
      || !dayFields.every(k=>!form.has(k) || (form.getAll(k).length===1 && form.get(k)==='1'))){
      status='unknown';
    }else{
      focus=station;
      if(!manual && !days.length)notice='Selecciona al menos un día para el horario semanal.';
      else if(!validTime)notice='Escribe la hora de Lima entre 00:00 y 23:59.';
      else if(!validState)notice='Selecciona un estado válido.';
      else if(!reason || Array.from(reason).length<8 || Array.from(reason).length>1000 || reason.includes('@'))
        notice='Escribe un motivo de 8 a 1000 caracteres sin datos de contacto.';
      if(notice){
        editing=station;
        draftSchedule={paused:validState?state==='pause':prior.paused,hour:validTime?hour:'',days,manual};
      }else{
        try{
          const minute=hour===''?null:Number(hour.slice(0,2))*60+Number(hour.slice(3));
          const receipt=await execute('settings',{action,station,paused:state==='pause',minute,days,scheduleRevision:prior.scheduleRevision,reason},true);
          check(receipt?.committed===true && receipt.event);
          notice='ok';
        }catch{
          notice='No se confirmó el cambio. Revisa el estado guardado antes de continuar.';
        }
      }
    }
  }else if(/^night-(now|night|revoke)$/.test(action) &&
      (!reason || Array.from(reason).length<8 || Array.from(reason).length>500 || /[@\x00-\x1f\x7f]/.test(reason))){
    status='night-reason';
  }else if(action!=='open'){
    try{
      check(previous && reason && Array.from(reason).length>=8 && Array.from(reason).length<=1000);
      let operation='manage', args;
      if(/^night-(now|night|revoke)$/.test(action)){
        const plan=previous.controls.night, mode=action.slice(6);
        check(plan && /^[a-f0-9]{64}$/.test(plan.digest) && Array.from(reason).length<=500 &&
          !/[@\x00-\x1f]/.test(reason) && (mode==='revoke'?['waiting','running'].includes(plan.state):
            plan.state==='ready'||(plan.state==='immediate'&&mode==='now')));
        args={action:'night',mode,digest:plan.digest,reason};
      }else if(/^confirm-order:(0|[1-9]\d?)$/.test(action)){
        const row=previous.controls.orders[Number(action.split(':')[1])];
        check(row.state==='pending' && Date.parse(row.expires)>Date.now() &&
          Array.from(reason).length<=500 && !/[@\x00-\x1f]/.test(reason));
        args={action:'confirm_order',ref:row.ref,digest:row.digest,reason};
      }else if(action==='quality'){
        const {course,version}=previous.draft;
        operation='quality';
        args={course,version,value:form.get('value'),reason};
      }else if(action==='rules'||/^(put|up|down|remove):/.test(action)){
        const [change,provider,...extra]=action.split(':');
        const flow=previous.controls.flows.find(f=>f.station==='FG2');
        check(!extra.length && typeof flow.generation==='string' && !form.has('key')
          && !/(?:sk-|gsk_|AIza|AQ[.])[-A-Za-z0-9_.]{5,}|\b[A-Za-z0-9]{16,128}\b/.test(reason));
        operation='settings';
        args={action:'engine',change,station:'FG2',generation:flow.generation,reason};
        if(change!=='rules'){
          check(Object.hasOwn(integrations,provider));
          args.provider=provider;
        }
        if(change==='put'){
          const model=form.get('model'),choice=previous.choice;
          check(form.getAll('model').length===1 && choice?.provider===provider &&
            choice.generation===flow.generation && Date.now()<choice.until && compatible(provider,model));
          const selected=choice.options.find(item=>item.provider===provider && item.model===model);
          check(selected);
          args.slot=choice.slot;
          args.sealed=selected;
        }else check(!form.has('model'));
      }else if(action==='invite'){
        const address=form.get('address').trim().toLowerCase();
        const ttl=capabilities.ttl;
        const workName=form.get('workName').trim();
        check(previous.controls && capabilities.send && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address) && address.length<=254
          && Number.isSafeInteger(ttl) && ttl>0 && capabilities.deadline && workName.length>=3 && workName.length<=48
          && /^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+([ .-][A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$/.test(workName));
        const {expires,authority}=await capabilities.deadline(ttl);
        const now=Math.floor(Date.now()/1000);
        check(/^[a-f0-9]{64}$/.test(authority) && Number.isSafeInteger(expires) && expires>now && expires<=now+Math.min(ttl,86400));
        args={action,role:form.get('role'),recipient:await digest(address),reason,workName,authority,expires};
      }else{
        const parts=/^(suspend|resume|promote|demote|cancel):(0|[1-9]\d{0,4})$/.exec(action);
        check(parts);
        const [,op,n]=parts, controls=previous.controls;
        args=op==='cancel'?{action:op,ticket:controls.pending[n].ticket,reason}:
          {action:op,version:controls.members[n].version,reason};
      }
      const receipt=await execute(operation,args,true);
      check(receipt?.committed===true && receipt.event);
      if(args.action==='night')message=args.mode==='revoke'?'Permiso revocado. Comprueba el cierre de las fuentes':
        'Permiso registrado. Actualiza para comprobar el avance del coordinador';
      if(args.action==='confirm_order')message='Orden autorizada. La ejecución se comprueba por separado';
      if(action==='invite') check(await capabilities.send(receipt.event,form.get('address').trim().toLowerCase())===true);
      status='ok';
      if(operation==='settings' && args.action==='engine'){
        message=args.change==='put'?'Guardado para FG2 · '+integrations[args.provider].label+' · '+modelName(args.provider,args.sealed.model):
          {remove:'Proveedor desactivado',up:'Prioridad actualizada',down:'Prioridad actualizada',rules:'Solo reglas activado'}[args.change];
      }
    }catch{ status??=action.startsWith('night-')?'night-unknown':'unknown'; }
  }
  const controls=await execute('manage',{action:'overview'});
  check(Array.isArray(controls?.members) && Array.isArray(controls.pending) && Array.isArray(controls.audit) && Array.isArray(controls.flows));
  const pending=choice??selected??menu;
  if(pending?.generation!==undefined && pending.generation!==fg2(controls).generation){
    choice=selected=menu=undefined;
    status='stale';
  }
  const offer=choice && {provider:choice.provider,slot:choice.slot,aliases:choice.options.map(o=>o.model)};
  const display=menu && {slot:menu.slot,source:menu.source,total:menu.total,enabled:menu.enabled};
  const fresh=focus && controls.flows.find(r=>r.station===focus);
  if(focus && !editable(fresh)){
    focus=editing=undefined;
    status='unknown';
  }else if(draftSchedule && previous.controls.flows.find(r=>r.station===focus).scheduleRevision!==fresh.scheduleRevision){
    editing=draftSchedule=undefined;
    notice='El horario cambió. Revisa los datos actuales antes de editar de nuevo.';
  }
  return {state:{controls,choice,selected,menu,editing},view:{controls,status,offer,selected,menu:display,entries,message,
    editing,focus,notice,draftSchedule}};
}

export function settingsPage({controls,csrf,status,offer,selected,menu={enabled:[]},entries,message,editing,focus,notice,draftSchedule},escape,button) {
  const text=v=>escape(String(v??'—'));
  const chain=controls.flows.find(row=>row.station==='FG2')?.chain??[];
  const labels=Object.fromEntries(Object.entries(integrations).map(([id,spec])=>[id,spec.label]));
  const slots=['Principal','Opción 2','Opción 3'];
  const form=(body,op,label)=>`<form action="/admin/" method="post" autocomplete="off">
    <input type="hidden" name="view" value="${csrf}">${body}
    <label>Motivo<textarea required minlength="8" maxlength="1000" name="reason"></textarea></label>
    ${op?button('control:'+op,label):label}</form>`;
  const post=body=>'<form method="post" action="/admin/" autocomplete="off"><input type="hidden" name="view" value="'+csrf+'">'+body+'</form>';
  const start=(slot,label)=>post('<input type="hidden" name="slot" value="'+slot+'">'+button('control:directory',label));
  const cancel=post(button('control:open','Cancelar'));
  function setup(){
    const slot=menu.slot;
    if(!Number.isInteger(slot))return '';
    const title=slots[slot],provider=offer?.provider??selected?.provider;
    let body;
    if(menu.source==='offline'){
      body='<p role="alert">No se pudo actualizar el directorio de proveedores. Se conserva el orden guardado.</p>'+
        start(slot,'Volver a consultar el directorio');
    }else if(offer){
      body=post('<p role="status">Tienes cinco minutos para elegir un modelo de tu cuenta y guardar los cambios.</p>'+
        '<label>Selecciona modelo<select required name="model"><option value="">Selecciona modelo</option>'+
        offer.aliases.map(alias=>'<option value="'+text(alias)+'">'+text(modelName(provider,alias))+'</option>').join('')+
        '</select></label>'+reason+button('control:put:'+provider,'Guardar'));
    }else if(selected){
      const binding=provider==='cloudflare';
      body=post((binding?'<p>Se usará la conexión privada de tu cuenta de Cloudflare Workers AI.</p>':
        '<label>Clave API de '+labels[provider]+'<input type="password" name="key" required autocomplete="new-password" minlength="8" maxlength="2048"></label>')+
        button('control:catalog:'+provider,binding?'Consultar modelos de mi cuenta':'Validar clave y consultar modelos'));
    }else{
      let count=0,only;
      const options=entries.map(({id,name})=>{
        const code=Object.keys(integrations).find(k=>(integrations[k].directory??k)===id);
        const why=!code?'Sin integración revisada':!menu.enabled.includes(code)?'Integración no habilitada':
          chain.some((p,i)=>p.provider===code && slot!==i)?'En otro puesto':'';
        if(!why)count++;
        else if(entries.length===1)only=text(name)+' ('+text(id)+') · '+why;
        return '<option '+(why?'disabled value=""':'value="'+code+'"')+'>'+text(name)+' ('+text(id)+')'+(why?' · '+why:'')+'</option>';
      }).join('');
      body=post('<div class="find"><label>Buscar por nombre o ID<input type="search" name="query" maxlength="120" placeholder="Ver todos"></label>'+
        button('control:search','Buscar')+'</div>')+
        '<p role="status">'+entries.length+' de '+menu.total+' en el directorio · '+count+' para elegir</p>'+
        (only?'<p>'+only+'</p>':entries.length?post('<label>Selecciona proveedor<select required name="provider"><option value="">Selecciona proveedor</option>'+
          options+'</select></label>'+(count?button('control:select:'+slot,'Continuar'):'')):'')+
        (!count?'<p>Busca otro nombre o deja la búsqueda en blanco para ver todos los proveedores.</p>':'');
    }
    return '<fieldset><legend>'+title+(provider?' · '+labels[provider]:'')+'</legend>'+body+
      '<div class="secondary">'+cancel+'</div></fieldset>';
  }
  const reason='<label>Motivo del cambio<input required minlength="8" maxlength="1000" name="reason" placeholder="Mínimo 8 caracteres"></label>';
  function priorities(){
    return '<div class="positions">'+slots.map((title,i)=>{
      const item=chain[i];
      return '<fieldset><legend>'+title+(item?' · '+labels[item.provider]:'')+'</legend>'+
        (item?'<p>'+text(modelName(item.provider,item.model))+'</p>':
          '<p>'+(i?'Opcional':'Para usar IA')+'</p>')+
        (i<=chain.length?start(i,item?'Cambiar':'Selecciona proveedor'):'<p>Completa el puesto anterior.</p>')+
        '</fieldset>';
    }).join('')+'</div>'+
      (chain.length?'<details class="secondary"><summary>Reordenar, desactivar o usar solo reglas</summary>'+
        post('<input type="submit" hidden disabled>'+reason+chain.map(({provider},i)=>'<div class="actions">'+
          (i>0?button('control:up:'+provider,'Subir '+labels[provider]):'')+
          (i<chain.length-1?button('control:down:'+provider,'Bajar '+labels[provider]):'')+
          button('control:remove:'+provider,'Desactivar '+labels[provider])+'</div>').join('')+
          button('control:rules','Usar solo reglas'))+'</details>':'');
  }
  function schedule(row){
    if(!editable(row))return '<p>Horario no disponible.</p>';
    const {station,minute,paused,next,last}=row;
    const [title,description]=stations[station], edit=editing===station, current=focus===station;
    const time=minute===null?'':clock(minute);
    // 012 devuelve la próxima ventana en hora de Lima, sin desplazamiento UTC.
    const slot=!paused && time && /^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2}):00$/.exec(next);
    const windowLabel=paused?'En pausa':!time?'Sin programar':slot && slot[4]===time?
      slot[3]+'/'+slot[2]+'/'+slot[1]+' · '+time:'Sin confirmar';
    const used=/^(\d{4})-(\d{2})-(\d{2})$/.exec(last);
    const pause=draftSchedule?.paused??paused;
    const manual=draftSchedule?.manual??(minute===null);
    const days=draftSchedule?.days??row.days;
    const weekdays=row.days.length===7?'Todos los días':row.days.map(n=>week[n-1].slice(0,3)).join(', ');
    const editor=edit && post(`<input type="hidden" name="station" value="${station}">
      <div class="fields"><label>Estado<select name="status">
        <option value="resume"${pause?'':' selected'}>Disponible con orden</option>
        <option value="pause"${pause?' selected':''}>En pausa</option>
      </select></label>
      <label>Frecuencia<select name="frequency">
        <option value="weekly"${manual?'':' selected'}>Semanal</option>
        <option value="manual"${manual?' selected':''}>Manual</option>
      </select></label></div>
      <div class="week">
        <fieldset><legend>Días de la semana</legend>
          <div>${week.map((day,i)=>`<label><input type="checkbox" name="${dayFields[i]}" value="1"${days.includes(i+1)?' checked':''}>${day}</label>`).join('')}</div>
        </fieldset>
        <label>Hora de Lima (24 h)<input type="text" name="time" value="${draftSchedule?.hour??time}"
          maxlength="5" placeholder="HH:MM" aria-describedby="mode"></label>
        <p id="mode">Usa el formato HH:MM. Para un horario diario, marca los siete días.</p>
      </div>
      <p class="manual">Al guardar en modo manual se quitan los días y la hora.</p>
      ${reason}${button('control:schedule','Guardar horario')}`);
    const editButton=post('<button type="submit" name="move" value="control:edit:'+station+'" aria-label="Editar horario de '+station+'">Editar</button>');
    return `<article aria-labelledby="title-${station}"${current?' tabindex="-1" autofocus':''}>
      ${edit?'':editButton}
      <div class="flow-title"><h4 id="title-${station}">${station} · ${title}</h4>
        <span class="${paused?'paused':'available'}">${paused?'En pausa':'Disponible con orden'}</span></div>
      <p>${description}</p>
      ${current && notice?(notice==='ok'?'<p role="status">Horario de '+station+' guardado.</p>':'<p role="alert">'+text(notice)+'</p>'):''}
      <dl><div><dt>Días</dt><dd>${time?weekdays:'Manual'}</dd></div>
        <div><dt>Hora de Lima</dt><dd>${time||'Sin hora'}</dd></div>
        <div><dt>Próxima ejecución prevista</dt><dd>${windowLabel}</dd></div>
        <div><dt>Última ventana usada</dt><dd>${used?used[3]+'/'+used[2]+'/'+used[1]:'Sin registro'}</dd></div></dl>
      ${edit?'<div class="flow-edit"><h5>Editar horario de '+station+'</h5>'+editor+
        post(button('control:back','Cancelar'))+'</div>':''}
    </article>`;
  }
  const orders=controls.orders??[];
  const operations={enable:'Habilitar la fuente',FG1:'FG1 · Descubrir la ficha',origin:'Aprobar el origen',
    FG2:'FG2 · Capturar y revisar calidad',FG3:'FG3 · Comprobar disponibilidad',disable:'Cerrar la fuente'};
  const progress={pending:'Por confirmar',confirmed:'Autorizada, sin consumir',expired:'Vencida',
    consumed:'Consumida, revisar recibo antes de continuar',recorded:'Efecto registrado'};
  const lima=stamp=>new Date(stamp).toLocaleString('es-PE',{timeZone:'America/Lima'});
  const pilot=n=>{
    const labels={ready:'Pendiente de autorización',immediate:'Pasó la ventana reservada',waiting:'En espera de la ventana de Lima',
      running:'Autorización vigente',expired:'Permiso vencido',closed:'Tres fuentes cerradas',revoked:'Revocado'};
    const allow=n.state==='ready'||n.state==='immediate';
    const reason='<label>Motivo · 8 a 500 caracteres en una línea, sin @<textarea required minlength="8" maxlength="500" name="reason"></textarea></label>';
    return `<article class="pilot-order"><h4>Piloto único · ${text(labels[n.state])}</h4>
      <p>Una captura por ficha. Alta, descubrimiento, aprobación del origen, extracción, vigilancia si hay decisión y cierre.
      Las fichas completas podrán aprobarse internamente hasta el fin del plazo. Sin IA ni publicación web.</p>
      ${n.urls.map(url=>'<p>'+text(url)+'</p>').join('')}
      ${allow?'<p>Elige una sola vez. Ahora dura hasta cuatro horas desde la confirmación.</p>':''}
      ${n.state==='ready'?'<p>Próxima ventana en Lima · '+text(lima(n.planned))+' a 05:00</p>':''}
      ${n.starts?'<p>Lima · '+text(lima(n.starts))+' a '+text(lima(n.ends))+'</p>':''}
      <p>Órdenes consumidas · ${text(String(n.steps))}. Fuentes activas · ${text(String(n.active))}.</p>
      ${allow?post(reason+button('control:night-now','Ejecutar ahora')+
        (n.state==='ready'?button('control:night-night','Autorizar 01:00–05:00'):'')):
        ['waiting','running'].includes(n.state)?post(reason+button('control:night-revoke','Revocar')):''}</article>`;
  };
  const card=(row,i)=>`<article class="pilot-order">
    <h4>${text(operations[row.action])} · ${text(row.name)}</h4>
    <p>${text(progress[row.state])} · Vence el ${text(lima(row.expires))} (Lima)</p>
    <p>${text(row.url)}</p>
    ${row.action==='disable'?'':`<p>Límite del permiso interno · ${text(lima(row.until))} (Lima)</p>`}
    <p>Huella de la orden <code>${text(row.digest)}</code></p>
    <details><summary>Comprobar destino y regla</summary><p>Certificación · ${text(row.target)}</p>
    <p>Regla · ${text(row.rule)}</p><p>Operador · ${text(row.operator)}</p></details>
    ${row.state==='pending'?post('<label>Motivo de autorización<textarea required minlength="8" maxlength="500" name="reason"></textarea></label>'+
      button('control:confirm-order:'+i,'Confirmar · '+text(operations[row.action]))):''}</article>`;
  return `<section aria-label="Administración"><h2>Administración</h2>
    ${status==='night-reason'?'<p role="alert">Corrige el motivo. Escribe de 8 a 500 caracteres en una línea, sin @ ni caracteres de control.</p>':
        status==='night-unknown'?'<p role="alert">El servicio no confirmó la operación. Actualiza las órdenes para comprobar el estado antes de continuar.</p>':
        status==='unavailable'?'<p role="alert">No se pudo validar el acceso o no hay modelos compatibles. Revisa la conexión y vuelve a consultar.</p>':status==='ok'?'<p role="status">Operación confirmada.'+(message?' '+text(message)+'.':'')+'</p>':status?'<p role="alert">No se confirmó la operación. Revisa el estado antes de continuar.</p>':''}
    <div class="admin-links"><a href="#ordenes">Órdenes</a><a href="#horarios">Horarios de los flujos</a><a href="/admin/">Volver a la cola</a></div>
    <section id="ordenes" class="schedules" aria-label="Órdenes de certificación">
      <h3>Órdenes de certificación</h3>
      ${controls.night?pilot(controls.night):''}
      <p>Solo revisión interna. Sin IA ni publicación web. Confirmar autoriza una ejecución manual.</p>
      ${orders.length?orders.map(card).join(''):'<p>Sin órdenes para tu cuenta.</p>'}
      ${post(button('control:open','Actualizar órdenes'))}
    </section>
    <div class="harvester">
      <h3>Harvester</h3>
      <p>FG2 usa primero las reglas. Para añadir IA, elige un proveedor principal y hasta dos suplentes.</p>
      ${Number.isInteger(menu.slot)?"":chain.length?"<p>Orden guardado para FG2</p>":"<p>Solo reglas · sin proveedores activos.</p>"}
      ${setup()||priorities()}
      <p>FG2 solo consulta si hay evidencia literal. Si el proveedor no confirma la solicitud, FG2 se detiene para evitar un posible cobro duplicado.</p>
    </div>
    <h3>Acceso por invitación</h3>
    ${form('<label>Nombre de trabajo<input type="text" required minlength="3" maxlength="48" name="workName"></label><label>Correo<input type="email" required maxlength="254" name="address"></label><label>Rol<select name="role"><option value="user">Editor</option><option value="admin">Administrador</option></select></label>','invite','Enviar invitación')}
    <h3>Pendientes</h3>${controls.pending.map((r,i)=>form(`<p>${text(r.alias)} · ${text(r.role)} · ${text(r.state)} · ${text(r.expires)}</p>`,'cancel:'+i,'Cancelar invitación')).join('')}
    <h3>Cuentas</h3>${controls.members.map((r,i)=>`<h4>${text(r.alias)} · ${text(r.role)} · ${r.active?'Activa':'Suspendida'}</h4>`+
      (r.own?'Tu cuenta':form('',(r.active?'suspend:':'resume:')+i,r.active?'Suspender':'Reactivar')+
      (r.active?form('',(r.role==='admin'?'demote:':'promote:')+i,r.role==='admin'?'Cambiar a editor':'Cambiar a administrador'):''))).join('')}
    <section id="horarios" tabindex="-1" class="schedules" aria-label="Horarios de los flujos">
      <h3>Horarios de los flujos</h3>
      <p>Las fechas indican ventanas de ejecución en hora de Lima. En certificación cada inicio requiere una orden autorizada. No hay arranque automático.</p>
      ${controls.flows.map(schedule).join('')}
    </section>
    <h3>Auditoría reciente</h3><ol>${controls.audit.map(r=>`<li>${text(r.recorded_at)} · ${text(r.principal)} · ${text(r.action)} · ${text(r.subject)}</li>`).join('')}</ol>
  </section>`;
}
