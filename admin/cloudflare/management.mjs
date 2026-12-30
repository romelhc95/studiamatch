import {integrations,compatible,modelName} from './harvester-models.mjs';
// Formularios de gestión. Las únicas referencias expuestas son posiciones en
// la vista privada, de un solo uso. No aceptar roles del actor ni UUID del cliente.
export function controlFields(move) {
  if(!move?.startsWith('control:'))return;
  const fields=['view','move'];
  if(move==='control:directory')return fields;
  if(/^control:select:[012]$/.test(move))return [...fields,'provider'];
  const provider=move.split(':')[2];
  if(Object.hasOwn(integrations,provider)){
    if(move==='control:catalog:'+provider)return provider==='cloudflare'?fields:[...fields,'key'];
    if(move==='control:put:'+provider)return [...fields,'model','reason'];
  }
  switch(move){
    case 'control:open':return fields;
    case 'control:invite':return [...fields,'workName','address','role','reason'];
    case 'control:schedule':return [...fields,'station','status','time','reason'];
    case 'control:quality':return [...fields,'value','reason'];
    default:return [...fields,'reason'];
  }
}

function check(value){if(!value)throw Error('Operación no confirmada');}
export async function controlPage(request,execute,capabilities,digest) {
  const {form,previous}=request;
  const action=form.get('move').slice(8);
  const reason=form.get('reason')?.trim();
  let status,selected,choice,entries,message;
  const fg2=controls=>controls.flows.find(f=>f.station==='FG2');
  let menu=previous?.menu;
  if(!menu || action==='directory'){
    try{
      const directory=await capabilities.directory(action==='directory');
      const {enabled,source}=directory;
      entries=directory.entries;
      const listed=source==='index'?new Set(entries.map(row=>row.id)):null;
      menu={source,enabled:Object.keys(integrations).filter(id=>enabled.includes(id) &&
        (!listed || listed.has(integrations[id].directory??id)))};
    }catch{menu={source:'offline',enabled:[]};}
  }
  if(action.startsWith('select:')){
    try{
      const provider=form.get('provider'),slot=Number(action.slice(7));
      const {generation,chain}=fg2(previous.controls);
      check(/^select:[012]$/.test(action) && form.getAll('provider').length===1 && !form.has('key') &&
        menu.enabled.includes(provider) && slot<=chain.length && !chain.some((r,i)=>i!==slot && r.provider===provider));
      selected={provider,slot,generation};
    }catch{status='unavailable';}
  }else if(action.startsWith('catalog:')){
    const provider=action.slice(8);
    try{
      check(previous?.selected?.provider===provider && menu.enabled.includes(provider) &&
        form.getAll('key').length===(provider==='cloudflare'?0:1));
      const {slot,generation}=previous.selected;
      const options=await capabilities.catalog(provider,form.get('key')??undefined);
      check(Array.isArray(options) && options.length && options.every(o=>o.provider===provider &&
        compatible(provider,o.model)) && new Set(options.map(o=>o.model)).size===options.length);
      choice={provider,slot,options,generation,until:Date.now()+300000};
    }catch{status='unavailable';}
  }else if(action!=='open' && action!=='directory'){
    try{
      check(previous && reason && Array.from(reason).length>=8 && Array.from(reason).length<=1000);
      let operation='manage', args;
      if(action==='quality'){
        const {course,version}=previous.draft;
        operation='quality';
        args={course,version,value:form.get('value'),reason};
      }else if(action==='schedule'){
        const hour=form.get('time');
        check(previous.controls && ['pause','resume'].includes(form.get('status')) &&
          (!hour || /^([01]\d|2[0-3]):[0-5]\d$/.test(hour)));
        operation='settings';
        args={action,station:form.get('station'),paused:form.get('status')==='pause',
          minute:hour?Number(hour.slice(0,2))*60+Number(hour.slice(3)):null,reason};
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
      if(action==='invite') check(await capabilities.send(receipt.event,form.get('address').trim().toLowerCase())===true);
      status='ok';
      if(operation==='settings' && args.action==='engine')
        message={put:'Proveedor guardado',remove:'Proveedor desactivado',up:'Prioridad actualizada',down:'Prioridad actualizada',rules:'Solo reglas activado'}[args.change];
    }catch{ status??='unknown'; }
  }
  const controls=await execute('manage',{action:'overview'});
  check(Array.isArray(controls?.members) && Array.isArray(controls.pending) && Array.isArray(controls.audit) && Array.isArray(controls.flows));
  if((choice||selected) && (choice??selected).generation!==fg2(controls).generation){
    choice=selected=undefined;
    status='stale';
  }
  const offer=choice && {provider:choice.provider,slot:choice.slot,aliases:choice.options.map(o=>o.model)};
  return {state:{controls,choice,selected,menu},view:{controls,status,offer,selected,menu,entries,message}};
}

export function settingsPage({controls,csrf,status,offer,selected,menu={enabled:[]},entries,message},escape,button) {
  const text=v=>escape(String(v??'—'));
  const chain=controls.flows.find(row=>row.station==='FG2')?.chain??[];
  const labels=Object.fromEntries(Object.entries(integrations).map(([id,spec])=>[id,spec.label]));
  const slots=['Principal','Suplente 1','Suplente 2'];
  const form=(body,op,label)=>`<form action="/admin/" method="post" autocomplete="off">
    <input type="hidden" name="view" value="${csrf}">${body}
    <label>Motivo<textarea required minlength="8" maxlength="1000" name="reason"></textarea></label>
    ${op?button('control:'+op,label):label}</form>`;
  return `<section aria-label="Administración"><h2>Administración</h2>
    ${status==='unavailable'?'<p role="alert">No se obtuvo un catálogo compatible. Revisa el proveedor, su acceso y la configuración privada.</p>':status==='ok'?'<p role="status">Operación confirmada.'+(message?' '+text(message)+'.':'')+'</p>':status?'<p role="alert">No se confirmó la operación. Revisa el estado antes de continuar.</p>':''}
    <a href="/admin/">Volver a la cola</a>
    <h3>Acceso por invitación</h3>
    ${form('<label>Nombre de trabajo<input type="text" required minlength="3" maxlength="48" name="workName"></label><label>Correo<input type="email" required maxlength="254" name="address"></label><label>Rol<select name="role"><option value="user">Editor</option><option value="admin">Administrador</option></select></label>','invite','Enviar invitación')}
    <h3>Pendientes</h3>${controls.pending.map((r,i)=>form(`<p>${text(r.alias)} · ${text(r.role)} · ${text(r.state)} · ${text(r.expires)}</p>`,'cancel:'+i,'Cancelar invitación')).join('')}
    <h3>Cuentas</h3>${controls.members.map((r,i)=>`<h4>${text(r.alias)} · ${text(r.role)} · ${r.active?'Activa':'Suspendida'}</h4>`+
      (r.own?'Tu cuenta':form('',(r.active?'suspend:':'resume:')+i,r.active?'Suspender':'Reactivar')+
      (r.active?form('',(r.role==='admin'?'demote:':'promote:')+i,r.role==='admin'?'Cambiar a editor':'Cambiar a administrador'):''))).join('')}
    <h3>Horarios · America/Lima</h3>
    ${controls.flows.map(r=>`<p>${text(r.station)} · ${r.paused?'En pausa':'Disponible con orden'} · Última ventana ${text(r.last)} · Próxima ${text(r.next)}
      ${r.station==='FG2'?(r.configured?' · Motores activos en el orden indicado abajo':' · Solo reglas'):''}</p>`).join('')}
    ${form('<label>Flujo<select name="station"><option>FG1</option><option>FG2</option><option>FG3</option></select></label><label>Hora diaria, vacío para operación manual<input type="time" name="time"></label><label>Estado<select name="status"><option value="pause">Pausar</option><option value="resume">Reanudar</option></select></label>','schedule','Guardar horario')}
    <h3>Harvester</h3>
    <p>Solo hace falta un proveedor principal para usar IA. Los dos suplentes son opcionales. FG2 usa primero las reglas y solo consulta si hay evidencia literal. Si el proveedor no confirma la solicitud, FG2 se detiene para evitar un posible cobro duplicado.</p>
    ${chain.length?'<ol>'+chain.map(({provider,model},i)=>'<li><strong>'+slots[i]+' · '+text(labels[provider])+' · '+text(modelName(provider,model))+'</strong>'+
      form('',null,[(i>0?button('control:up:'+provider,'Subir '+labels[provider]):''),
        (i<chain.length-1?button('control:down:'+provider,'Bajar '+labels[provider]):''),
        button('control:remove:'+provider,'Desactivar '+labels[provider])].join(''))+'</li>').join('')+'</ol>':'<p>Solo reglas · sin proveedores activos.</p>'}
    ${chain.length?form('<h4>Desactivar todos los proveedores</h4>','rules','Usar solo reglas'):''}
    <h4>Directorio de proveedores</h4>
    <form method="post" action="/admin/"><input type="hidden" name="view" value="${csrf}">${button('control:directory','Actualizar directorio')}</form>
    ${menu.source==='offline'?'<p role="alert">No se pudo actualizar el directorio de proveedores. Se muestran las integraciones disponibles y se conserva el orden guardado.</p>':
      entries?'<p role="status">Directorio actualizado · '+entries.length+' proveedores.</p>':
      menu.source==='index'?'<p>Selección filtrada por el último directorio consultado.</p>':'<p>Integraciones locales configuradas.</p>'}
    ${entries?'<details><summary>Directorio completo y compatibilidad</summary><ul>'+entries.map(({id,name})=>{
      const code=Object.keys(integrations).find(k=>(integrations[k].directory??k)===id);
      return '<li>'+text(name)+' ('+text(id)+') · '+(!code?'Sin integración revisada':
        menu.enabled.includes(code)?'Compatible · '+labels[code]:'Integración no habilitada')+'</li>';
    }).join('')+'</ul></details>':''}
    ${!menu.enabled.length?'<p>No hay integraciones habilitadas para consultar. Puedes gestionar el orden guardado.</p>':''}
    ${slots.map((title,slot)=>{
      const current=chain[slot]?.provider;
      const options=menu.enabled.filter(id=>!chain.some((p,i)=>p.provider===id && slot!==i));
      const disabled=slot>chain.length||!options.length;
      const provider=selected?.slot===slot?selected.provider:offer?.slot===slot?offer.provider:null;
      const label=labels[provider];
      return '<fieldset><legend>'+title+(slot?' · opcional':'')+'</legend>'+
        '<form method="post" action="/admin/"><input type="hidden" name="view" value="'+csrf+'">'+
        '<fieldset'+(disabled?' disabled':'')+'><label>Proveedor · '+title+'<select required name="provider"><option value="">Selecciona un proveedor</option>'+
        options.map(id=>'<option value="'+id+'"'+((provider??current)===id?' selected':'')+'>'+labels[id]+'</option>').join('')+
        '</select></label>'+button('control:select:'+slot,'Elegir proveedor')+'</fieldset></form>'+
        (slot>chain.length?'<p>Configura primero el puesto anterior.</p>':'')+
        (selected?.slot===slot?'<form method="post" action="/admin/" autocomplete="off"><input type="hidden" name="view" value="'+csrf+'">'+
          (provider==='cloudflare'?'<p>Usa el enlace privado de Workers AI.</p>':'<label>Clave privada de '+label+'<input type="password" name="key" required autocomplete="new-password" minlength="8" maxlength="2048"></label>')+
          button('control:catalog:'+provider,'Consultar modelos de '+label)+'</form>':'')+
        (offer?.slot===slot?form('<p role="status">Modelos compatibles encontrados. Confirma en cinco minutos.</p><label>Modelo de '+label+
          '<select required name="model"><option value="">Selecciona un modelo</option>'+offer.aliases.map(alias=>
            '<option value="'+text(alias)+'"'+(chain.some(x=>x.provider===provider && x.model===alias)?' selected':'')+'>'+text(modelName(provider,alias))+'</option>').join('')+
          '</select></label>','put:'+provider,(current?'Sustituir por ':'Añadir ')+label):'')+'</fieldset>';
    }).join('')}
    <h3>Auditoría reciente</h3><ol>${controls.audit.map(r=>`<li>${text(r.recorded_at)} · ${text(r.principal)} · ${text(r.action)} · ${text(r.subject)}</li>`).join('')}</ol>
  </section>`;
}
