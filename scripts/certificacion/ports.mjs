// Las conexiones se configuran por separado. Cada llamada es una consulta parametrizada
// con COMMIT confirmado. Nunca se devuelve el cliente, SQL ni un error de PostgreSQL al llamador.
const version='20261229032727';
const project='qulwlgpjoqkkwzinqsjh';
function adapter(connection) {
  if(connection?.project!==project || connection.version!==version || typeof connection.query!=='function') {
    throw Error('Falta conexión de certificación acreditada');
  }
  return async (statement,values,context)=>{
    try{
      const result=await connection.query(statement,values,context);
      if(result.rows.length===1 && Object.hasOwn(result.rows[0],'value')) return result.rows[0].value;
    }catch{}
    throw Error('Operación privada sin confirmar');
  };
}
export function panelPort(connection) {
  const call=adapter(connection);
  return {command:(body,signature,context)=>call('SELECT catalogo_privado.panel_command($1,$2) AS value',[body,signature],context)};
}
export function flowPort(connection) {
  const call=adapter(connection);
  return {
    engine:job=>call('SELECT catalogo_privado.engine_for($1) AS value',[job]),
    ready:data=>call('SELECT catalogo_privado.authorized_job($1::jsonb) AS value',[JSON.stringify(data)]),
    context:id=>call('SELECT catalogo_privado.pair_context($1) AS value',[id]),
    record:data=>call('SELECT catalogo_privado.run_station($1::jsonb) AS value',[JSON.stringify(data)]),
  };
}
export function approvalPort(connection) {
  const call=adapter(connection);
  return {
    admit:data=>call('SELECT catalogo_privado.admit_station($1::jsonb) AS value',[JSON.stringify(data)]),
    approve:({institution,proposal,approval,actor,origin,pair,until},command=origin)=>call(
    "SELECT catalogo_privado.approve_origin($1,$2,$3,decode($4,'hex'),$5,decode($6,'hex'),$7) AS value",
    [institution,proposal,approval,actor,command,pair,until])};
}
export function sitePort(connection,limit) {
  const call=adapter(connection);
  const current=id=>call('SELECT catalogo_privado.live_edition($1) AS value',[id]);
  const contact=(op,data)=>call('SELECT catalogo_privado.contact($1,$2::jsonb) AS value',[op,JSON.stringify(data)]);
  return {
    current,
    cut:(id,pair)=>call("SELECT catalogo_privado.edition_cut($1,decode($2,'hex')) AS value",[id,pair]),
    quota:(ip,email)=>limit(ip,email),
    record:({offer,id,email,consent})=>contact('record',{...offer.binding,deadline:offer.deadline,id,email,consent}),
    claim:({id,audience,attempt})=>contact('claim',{id,audience,attempt}),
    async finish({id,audience,attempt,delivery,ack}){
      if(await contact('finish',{id,audience,attempt,delivery,ack})!==delivery) throw Error('Sin acuse');
    },
  };
}

export function editorialPort(connection,render) {
  if(typeof render!=='function') throw Error('Falta render privado');
  return {...panelPort(connection),render};
}

// Separado del panel y de la aplicación pública. Solo para el servicio de Auth.
export function enrolPort(connection){
  const call=adapter(connection);
  return (action,data,context)=>call('SELECT catalogo_privado.enrol($1,$2::jsonb) AS value',[action,JSON.stringify(data)],context);
}
