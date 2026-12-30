import {readQueue} from '../compiled/queue.js';
import {panelResult} from '../../admin/cloudflare/panel.mjs';
import assert from 'node:assert/strict';
import {review015SQL,release015SQL} from '../../db/free-nueva/contrato.mjs';
import {editions} from '../../scripts/certificacion/editions.mjs';
import {project,version} from '../../scripts/certificacion/services/https.mjs';

const quote=s=>"'"+s.replaceAll("'","''")+"'";

export async function pendingOnly({fixture,signed}){
  const read=async (op,args)=>{
    const [body,sig]=signed(op,args);
    const raw=fixture('BEGIN;SET LOCAL ROLE sm_cert_panel; SELECT catalogo_privado.panel_command('+
      quote(body)+','+quote(sig)+'); COMMIT;');
    return panelResult(op,args,JSON.parse(raw));
  };
  const {view}=await readQueue(read,{});
  assert.equal(view.items.length,0);
  assert.equal(view.issues.length,1);
  assert.match(view.issues[0].label,/Revisa modalidad$/);
  assert.equal(view.issues[0].source,'https://dmc.pe/producto/curso-mlops-llmops');
  console.log('015 Admin AAL2, incidencia de modalidad con fuente exacta, cero fichas editables');
}

export async function testVisibility({pin,cases,fixture,query,sha,signed}){
  await pendingOnly({fixture,signed});
  const review=()=>JSON.parse(query("BEGIN READ ONLY; SELECT coalesce(json_agg(r),'[]') FROM ("+
    review015SQL.replace('$1',quote(pin))+") r; ROLLBACK;"));
  // Doble del archivo autenticado del custodio. Se conserva la constancia
  // original para contrastar solicitudes distintas sin consumir su recibo.
  const attest=({target,authority,approval,plan,evidence},action,publication=null,changes={})=>{
    const fields={authority,approval,plan,evidence,action,reason:'Resolución privada de ensayo',
      ...action==='publish'&&{until:Date.now()+150000},...changes};
    const raw=JSON.stringify({scope:'certificacion-015',target,issuedAt:Date.now(),publication,...fields});
    return {raw,order:{...fields,receipt:sha(raw)}};
  };
  const issue=({raw,order})=>query("BEGIN; SET LOCAL sm.release="+quote(JSON.stringify(order))+";"+
    (raw?"SET LOCAL sm.editorial="+quote(raw)+";":"")+release015SQL+" COMMIT;");
  const denied=(seal,changes={})=>assert.throws(()=>issue({...seal,order:{...seal.order,...changes}}));
  const now=Date.now();
  const origins=cases.map(({institution,pair,recipe})=>{
    const {reader,url}=JSON.parse(recipe)[1];
    return {institution,pair,origin:new URL(url).origin,type:reader.type,since:now-1000,until:now+300000};
  });
  const policy={mode:'closed-015',project,plan:pin,origins};
  const db={project,version,query(statement,[inst,key]){
    assert.equal(statement,"SELECT catalogo_privado.edition_cut($1,decode($2,'hex')) AS value");
    const value=JSON.parse(fixture("BEGIN;SET LOCAL ROLE sm_cert_site;"+
      statement.replace('$1',quote(inst)).replace('$2',quote(key))+";ROLLBACK;"));
    return {rows:[{value}]};
  }};
  const page=(scope=policy,client=db)=>{
    const raw=JSON.stringify(scope);
    return editions(client,null,raw,sha(raw)).page(0,sha(raw));
  };
  const grants=review();
  assert.equal(grants.length,2);
  const [a,b]=grants.map(g=>attest(g,'publish'));
  assert.equal((await page()).total,0);
  denied({order:a.order});
  denied({...a,raw:a.raw+' '});
  denied(a,{...b.order,receipt:a.order.receipt});
  denied(a,{until:a.order.until-1});
  denied(a,{plan:sha('otro plan')});
  denied(a,{reason:'Otra resolución privada'});
  denied(a,{authority:sha('ajeno')});
  denied(a,{evidence:b.order.evidence});
  denied(attest({...grants[0],authority:sha('ajeno')},'publish'));
  denied(attest({...grants[0],target:sha('otro destino')},'publish'));
  denied(attest(grants[0],'publish',null,{until:Date.now()-1}));
  denied(attest(grants[0],'publish',null,{until:Math.ceil(grants[0].cut.binding.decision.until/1000)+1}));
  assert.equal(query('SELECT count(*) FROM catalogo_privado.pilot_release'),'0');
  issue(a);
  issue(b);
  const live=await page();
  const rows=live.rows.map(x=>JSON.parse(x));
  assert.equal(live.total,2);
  assert.ok(rows.every(r=>r.proof===null && !r.course.url.includes('dmc.pe') && r.course.mode && r.course.duration));
  assert.deepEqual(rows.map(r=>r.course.id).sort(),grants.map(g=>g.cut.binding.id).sort());
  for(const value of [{mode:null},{mode:'Sin confirmar'},{mode:' '},{mode:'Desconocida'},
    {duration:null},{duration:'Consultar'}]){
    const invalid=structuredClone(grants[0].cut.projection);
    Object.assign(invalid[0],value);
    await assert.rejects(page(policy,{...db,query(...args){
      const result=db.query(...args);
      for(const row of result.rows[0].value.rows)if(row.binding.decision.approval===a.order.approval)row.projection=invalid;
      return result;
    }}));
  }
  for(const patch of [{monitor:null},{monitor:{...grants[0].cut.monitor,http:404}},
    {monitor:{...grants[0].cut.monitor,until:now*1000}},{releaseUntil:now},
    {binding:{...grants[0].cut.binding,decision:{...grants[0].cut.binding.decision,publication:'draft'}}}]){
    const broken={project,version,query(...args){
      const result=db.query(...args);
      for(const row of result.rows[0].value.rows)if(row.binding.decision.approval===a.order.approval)Object.assign(row,patch);
      return result;
    }};
    await assert.rejects(page(policy,broken));
  }
  assert.throws(()=>page({...policy,origins:origins.slice(1)}));
  await assert.rejects(page({...policy,plan:sha('otro plan')}));
  // Fallos sintéticos temporales en el PG de ensayo. No se anulan disparadores.
  for(const update of [
    "UPDATE pilot_night SET revoked=clock_timestamp(),revoke_reason='Ensayo de revocación',revoke_request=gen_random_uuid(),revoked_by=human",
    "UPDATE pilot_night SET mode='night'",
    "UPDATE pilot_release SET recorded_at=now()-interval '2 hours', valid_until=now()-interval '1 hour'",
    "UPDATE pilot_release SET evidence=sha256(uuid_send(gen_random_uuid()))",
  ])assert.equal(fixture("BEGIN;SET LOCAL search_path=pg_catalog,catalogo_privado;"+update+";"+
    "SELECT count(*) FROM pilot_release WHERE action='publish' AND valid_until>now() AND "+
    "evidence=sha256(convert_to(pilot_candidate(approval,plan)::text,'UTF8'));ROLLBACK;"),'0');
  assert.throws(()=>issue(a));
  const remove=attest(grants[0],'withdraw',a.order.receipt);
  const unused=attest(grants[0],'publish');
  denied(unused,{...remove.order,receipt:unused.order.receipt});
  denied(attest(grants[0],'withdraw',b.order.receipt));
  assert.equal((await page()).total,2);
  issue(remove);
  denied(remove);
  const remaining=await page();
  assert.equal(remaining.total,1);
  assert.equal(JSON.parse(remaining.rows[0]).course.id,grants[1].cut.binding.id);
  denied(attest(grants[0],'publish'));
  // Revocación sintética privada en el clúster desechable: sin candidato
  // se puede retirar expresamente la resolución ya registrada.
  fixture("UPDATE catalogo_privado.pilot_night SET revoked=clock_timestamp(),revoke_reason='Ensayo de revocación',revoke_request=gen_random_uuid(),revoked_by=human");
  assert.equal(review().length,0);
  const stop=attest(grants[1],'withdraw',b.order.receipt);
  denied(stop,{reason:'Retiro discordante'});
  issue(stop);
  assert.equal(query("SELECT count(*) FROM catalogo_privado.pilot_release WHERE action='withdraw'"),'2');
  console.log('015 constancias independientes, sin cruces de edición, acción o plazo. Retiro sin candidato acreditado');
  assert.equal((await page()).total,0);
  assert.equal(query('SELECT count(*) FROM admin_privado.information_requests'),'0');
  console.log('015 piloto cerrado, permiso independiente, dos ediciones, una pendiente y retiro terminal');
}
