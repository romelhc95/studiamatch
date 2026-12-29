import {models,modelName} from './harvester-models.mjs';
// Formularios de gestión. Las únicas referencias expuestas son posiciones en
// la vista privada, de un solo uso. No aceptar roles del actor ni UUID del cliente.
export function controlFields(move) {
  if(!move?.startsWith('control:'))return;
  const fields=['view','move'];
  switch(move){
    case 'control:open':return fields;
    case 'control:invite':return [...fields,'workName','address','role','reason'];
    case 'control:schedule':return [...fields,'station','status','time','reason'];
    case 'control:openai':return [...fields,'model','key','reason'];
    case 'control:cloudflare':return [...fields,'model','reason'];
    case 'control:quality':return [...fields,'value','reason'];
    default:return [...fields,'reason'];
  }
}

function check(value){if(!value)throw Error('Operación no confirmada');}
export async function controlPage(request,execute,capabilities,digest) {
  const {form,previous}=request;
  const action=form.get('move').slice(8);
  const reason=form.get('reason')?.trim();
  let status;
  if(action!=='open'){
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
      }else if(['openai','cloudflare','rules'].includes(action)){
        check(previous.controls && (action==='openai'||!form.has('key'))
          && form.getAll('model').length===(action==='rules'?0:1));
        operation='settings';
        let sealed=null;
        if(action!=='rules'){
          const key=form.get('key'),model=form.get('model');
          check(models[action].includes(model));
          if(action==='openai')check(key && !reason.includes(key));
          try{
            sealed=action==='openai' ? await capabilities.seal(action,model,key)
              : await capabilities.seal(action,model);
            check(sealed?.provider===action && sealed.model===model);
          }catch{status='unavailable';throw Error();}
        }
        args={action:'engine',station:'FG2',sealed,reason};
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
    }catch{ status??='unknown'; }
  }
  const controls=await execute('manage',{action:'overview'});
  check(Array.isArray(controls?.members) && Array.isArray(controls.pending) && Array.isArray(controls.audit) && Array.isArray(controls.flows));
  return {state:{controls},view:{controls,status}};
}

export function settingsPage({controls,csrf,status},escape,button) {
  const text=v=>escape(String(v??'—'));
  const current=controls.flows.find(row=>row.station==='FG2' && row.configured);
  const select=(provider,label)=>`<label>Modelo de ${label}<select name="model" required>
    <option value="">Selecciona un modelo</option>
    ${models[provider].map(alias=>`<option value="${alias}"${current?.provider===provider && current.model===alias?' selected':''}>${modelName(provider,alias)}</option>`).join('')}
    </select></label>`;
  const form=(body,op,label)=>`<form action="/admin/" method="post" autocomplete="off">
    <input type="hidden" name="view" value="${csrf}">${body}
    <label>Motivo<textarea required minlength="8" maxlength="1000" name="reason"></textarea></label>
    ${button('control:'+op,label)}</form>`;
  return `<section aria-label="Administración"><h2>Administración</h2>
    ${status==='unavailable'?'<p role="alert">No se pudo preparar el motor. Revisa la configuración privada.</p>':status==='ok'?'<p role="status">Operación confirmada.</p>':status?'<p role="alert">No se confirmó la operación. Revisa el estado antes de continuar.</p>':''}
    <a href="/admin/">Volver a la cola</a>
    <h3>Acceso por invitación</h3>
    ${form('<label>Nombre de trabajo<input type="text" required minlength="3" maxlength="48" name="workName"></label><label>Correo<input type="email" required maxlength="254" name="address"></label><label>Rol<select name="role"><option value="user">Editor</option><option value="admin">Administrador</option></select></label>','invite','Enviar invitación')}
    <h3>Pendientes</h3>${controls.pending.map((r,i)=>form(`<p>${text(r.alias)} · ${text(r.role)} · ${text(r.state)} · ${text(r.expires)}</p>`,'cancel:'+i,'Cancelar invitación')).join('')}
    <h3>Cuentas</h3>${controls.members.map((r,i)=>`<h4>${text(r.alias)} · ${text(r.role)} · ${r.active?'Activa':'Suspendida'}</h4>`+
      (r.own?'Tu cuenta':form('',(r.active?'suspend:':'resume:')+i,r.active?'Suspender':'Reactivar')+
      (r.active?form('',(r.role==='admin'?'demote:':'promote:')+i,r.role==='admin'?'Cambiar a editor':'Cambiar a administrador'):''))).join('')}
    <h3>Horarios · America/Lima</h3>
    ${controls.flows.map(r=>`<p>${text(r.station)} · ${r.paused?'En pausa':'Disponible con orden'} · Última ventana ${text(r.last)} · Próxima ${text(r.next)}
      ${r.station==='FG2'?(r.configured?' · '+text(r.provider)+' / '+(r.provider==='cloudflare'?'@cf/meta/':'')+text(r.model):' · Solo reglas'):''}</p>`).join('')}
    ${form('<label>Flujo<select name="station"><option>FG1</option><option>FG2</option><option>FG3</option></select></label><label>Hora diaria, vacío para operación manual<input type="time" name="time"></label><label>Estado<select name="status"><option value="pause">Pausar</option><option value="resume">Reanudar</option></select></label>','schedule','Guardar horario')}
    <h3>Harvester</h3>
    <p>Elige un solo motor para completar duración o modalidad. Guardar sustituye la selección anterior. No se prueba la conexión al guardar.</p>
    ${form(select('openai','OpenAI')+'<label>Clave nueva de OpenAI<input type="password" name="key" required autocomplete="new-password" minlength="8" maxlength="2048"></label>','openai','Guardar OpenAI')}
    ${form(select('cloudflare','Cloudflare Workers AI')+'<p>Usa el enlace privado del servicio.</p>','cloudflare','Guardar Cloudflare')}
    ${form('<h4>Sin IA</h4>','rules','Usar solo reglas')}
    <h3>Auditoría reciente</h3><ol>${controls.audit.map(r=>`<li>${text(r.recorded_at)} · ${text(r.principal)} · ${text(r.action)} · ${text(r.subject)}</li>`).join('')}</ol>
  </section>`;
}
