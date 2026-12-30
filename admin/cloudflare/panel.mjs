import { draftKeys } from './draft-fields.mjs';

// Adaptación de la respuesta privada 007 al contrato de navegación de la sesión.
// Nunca convertir una respuesta incompleta en éxito.
export function panelResult(op, args, row) {
  if (!row) throw Error('Sin acuse');
  if (op === 'admin_update_course') return [row];
  if (op === 'admin_get_course_editorial') {
    const v = row.current_values;
    return [{error:null, course:row, field_definitions:draftKeys.map(field_key=>({
      field_key, current_value:v[field_key], is_editable:true,
    }))}];
  }
  const audit = op === 'admin_get_course_audit';
  if (audit || op === 'admin_get_course_queue_filtered') {
    const n = args.p_first;
    if (![1,20].includes(n) || !Array.isArray(row) || row.length>21) throw Error('Página no acreditada');
    const items = row.slice(0,n).map(item=>{
      if (!audit) return item;
      const {id,created_at,action,reason,values,previous,version}=item;
      const event={id,created_at,action:({approve:'publish',withdraw:'unpublish',draft:'update'})[action]??action};
      if (n===1 && action==='draft' && values && previous) {
        const changed=draftKeys.filter(key=>values[key]!==previous[key]);
        event.reason=reason;
        event.old_values={editorial_fields:Object.fromEntries(changed.map(key=>[key,previous[key]]))};
        event.new_values={version,editorial_fields:Object.fromEntries(changed.map(key=>[key,String(values[key])]))};
      }
      return event;
    });
    const last=items.at(-1);
    const endCursor=!last?null:audit?{id:last.id,created_at:last.created_at}:{id:last.course_id,updated_at:last.updated_at};
    return [{error:null,[audit?'events':'courses']:items,page_info:{endCursor,hasNextPage:row.length>n}}];
  }
  return [{...row,error:null}];
}

// El render privado recibe únicamente los campos visibles. El formulario, CSRF y
// controles de decisión se incorporan en el dueño de la sesión después del SSR.
export function boundPanel(env) {
  if(env.CERT_PANEL_VERSION!=='20261229032727') return;
  const service=env.CERT_PANEL;
  if(typeof service?.command!=='function' || typeof service.render!=='function') throw Error('Falta servicio del panel');
  return {
    ttl:Number(env.CERT_INVITE_TTL),
    deadline:env.CERT_ENROL?.deadline ? ttl=>env.CERT_ENROL.deadline(ttl) : undefined,
    send:env.CERT_ENROL?.send ? (ticket,address)=>env.CERT_ENROL.send(ticket,address) : undefined,
    directory:env.CERT_CUSTODY?.directory ? refresh=>env.CERT_CUSTODY.directory(refresh) : undefined,
    catalog:env.CERT_CUSTODY?.catalog ? (provider,key)=>env.CERT_CUSTODY.catalog(provider,key) : undefined,
    command:(body,signature,context)=>service.command(body,signature,context),
    async privateDetail(display,controls){
      const marker=crypto.randomUUID();
      const {html,style}=await service.render(display,marker);
      if(!/^[A-Za-z0-9+/]{43}=$/.test(style) || typeof html!=='string' || html.split(marker).length!==2 ||
         /<(?:form|iframe|script|link|img|base|object|embed|meta\s+http-equiv)\b|<[^>]+ (?:href|src|action|on\w+)=/i.test(html))
        throw Error('Vista no disponible');
      return new Response(html.replace(marker,()=>controls),{headers:{
        'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store, private',
        'Content-Security-Policy':"default-src 'none'; style-src 'sha256-"+style+"'; font-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
        'X-Content-Type-Options':'nosniff','X-Robots-Tag':'noindex, nofollow','Referrer-Policy':'same-origin',
      }});
    },
  };
}
