// Prueba transaccional en el clúster local. El HTTP es un doble, el permiso y el recibo son de PG17.
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {instruction} from '../../scripts/certificacion/services/order.mjs';
import {runStation} from '../../scripts/certificacion/station.mjs';
import {dmc} from '../../scripts/certificacion/dmc.mjs';

export async function seedTrial({sql,sha,denied,pair,order,command,stable}) {
  const before=stable();
  const institution=sql("SELECT id FROM catalogo_privado.institutions WHERE slug='dmc'");
  const digest=pair(institution);
  const original=JSON.parse(sql(`SELECT to_jsonb(p)-'is_active' FROM catalogo_privado.institution_profiles p WHERE institution_id='${institution}'`));
  const action={...order,id:randomUUID(),institution,pair:digest,origin:dmc.origin};
  const task={institution,pair:digest,actor:order.operator,station:'FG1',job:randomUUID(),url:dmc.index};
  const obsolete={...task,url:dmc.index+'/'};
  const authorize=order=>{
    const since=Date.now(), raw=JSON.stringify({kind:'run',order,since,until:since+60000});
    return instruction({CERT_PAIR:digest,CERT_ORIGIN:dmc.origin,CERT_INSTITUTION:institution,
      CERT_ORDER_SHA256:sha(raw)},raw,'run').order;
  };
  assert.throws(()=>authorize(obsolete),/Orden fuera de alcance/);
  const begin=command(action).replace(/ COMMIT;$/,'');
  assert.ok(begin.endsWith('$pair$;'));
  const arg=value=>"'"+JSON.stringify(value).replaceAll("'","''")+"'::jsonb";
  const admit=q=>'SELECT catalogo_privado.admit_station('+arg(q)+');';
  const current=q=>'SELECT catalogo_privado.authorized_job('+arg(q)+');';
  const context=`SELECT catalogo_privado.pair_context('${institution}');`;
  const record=q=>'SELECT catalogo_privado.run_station('+arg(q)+');';
  // Solo en la transacción de prueba. Los permisos temporales revierten con el par y su recibo.
  const approve='GRANT sm_cert_approve,sm_cert_flow TO postgres WITH INHERIT FALSE, SET TRUE GRANTED BY postgres; SET LOCAL ROLE sm_cert_approve;';
  const flow='SET LOCAL ROLE sm_cert_flow;';
  denied(begin+approve+admit(obsolete),'Sin permiso para la ficha');
  denied(begin+approve+admit(task)+flow+current(obsolete),'P0002');
  denied(begin+approve+admit(task)+flow+record({...obsolete,status:200,raw:sha('ensayo')}),'Entrada FG no acreditada');
  denied(command({...action,pair:sha('otro par')}),'Par, origen o estado incompatible');
  const p=spawn('/usr/lib/postgresql/17/bin/psql',
    ['-X','-w','-qAt','-d','replay_lab','-U','postgres','-v','ON_ERROR_STOP=1'],{timeout:15000,stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:p.stdout})[Symbol.asyncIterator]();
  const closed=once(p,'close');
  const query=async statement=>{
    p.stdin.write(statement+'\n');
    const row=await lines.next();
    assert.equal(row.done,false);
    return row.value;
  };
  try {
    const ctx=JSON.parse(await query(begin+approve+flow+context));
    assert.equal(ctx.pair,digest);
    const seeds=original.seed_urls.map(x=>x===obsolete.url?task.url:x);
    assert.equal(seeds.filter(x=>x===task.url).length,1);
    assert.deepEqual(ctx.seeds,seeds);
    assert.deepEqual(ctx.profile,{...original,seed_urls:seeds});
    const port={context:async id=>{assert.equal(id,institution);return ctx;},
      ready:async q=>await query(flow+current(q))==='t',record:async q=>JSON.parse(await query(record(q)))};
    let gets=0;
    const deps={approveRun:async q=>await query('SET LOCAL ROLE sm_cert_approve;'+admit(q))==='t',
      read:async (url,init)=>{
        gets++;
        assert.equal(url,task.url);
        assert.equal(init.method,'GET');
        assert.equal(init.redirect,'error');
        return Object.defineProperty(new Response('ensayo'), 'url', {value:url});
      },discover:async()=>[dmc.url]};
    await assert.rejects(runStation(port,obsolete,deps));
    assert.equal(gets,0);
    const receipt=await runStation(port,authorize(task),deps);
    assert.equal(gets,1);
    assert.equal(receipt.job,task.job);
    assert.equal(await query(`SET LOCAL ROLE NONE;
      SELECT count(*) FROM catalogo_privado.flow_receipt r
      JOIN catalogo_privado.flow_batch b USING(batch,station,institution_id)
      JOIN catalogo_privado.flow_attempt a USING(batch,item,attempt)
      JOIN catalogo_privado.source_proposal x ON x.batch=r.batch AND x.item=r.item
      WHERE r.batch='${task.job}' AND r.institution_id='${institution}' AND r.station='FG1'
        AND x.source_id='${receipt.proposal}' AND b.phase='done' AND a.status=200 AND r.outcome='recorded'
        AND b.manifest=sha256(convert_to(jsonb_build_array('${task.job}','FG1','${institution}',
           '${task.actor}',null,'${task.url}',null,'${task.pair}',null)::text,'UTF8'));`),'1');
    p.stdin.end('ROLLBACK;\n');
    assert.equal((await closed)[0],0);
  } finally {
    if(p.exitCode===null)p.kill();
  }
  assert.equal(stable(),before);
  console.log('009 DMC orden, contexto, admisión, GET simulado y recibo enlazado por manifiesto. Barra rechazada, 28 pares sin cambios.');
}
