import {readFileSync} from 'node:fs';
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
  const action={...order,id:randomUUID(),institution,site_type:'ecommerce',pair:digest,origin:dmc.origin};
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
  const grace=readFileSync(new URL('./gracia007.sql',import.meta.url),'utf8')
    .replace("BEGIN;",()=>begin)
    .replace("https://ejemplo.invalid/gracia/",dmc.url).replace("https://ejemplo.invalid",dmc.origin);
  assert.equal(sql(grace).split('\n').length,2);
  assert.equal(stable(),before);
  console.log('010 DMC gracia virtual. 503, 404, 259199 y 259200 sin baja, 259201 baja con auditoría y recibo. ROLLBACK.');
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
           '${task.actor}',null,'${task.url}',null,'${task.pair}',null,null)::text,'UTF8'));`),'1');
    // Tras FG1 simulado por semilla.mjs, el par DMC, orden, aprobación y propuesta son los mismos.
    const samples=JSON.parse(readFileSync(new URL('./dmc010.json',import.meta.url),'utf8'));
    const {initial,equivalent}=samples;
    const source=receipt.proposal, url=dmc.url, approver=order.approver;
    const owner='SET LOCAL ROLE sm_catalog_owner; SET LOCAL search_path=pg_catalog,catalogo_privado;';
    const permit='SET LOCAL ROLE sm_cert_approve;';
    const approval=randomUUID(), sourceApproval=randomUUID(), round=randomUUID();
    assert.equal(await query(permit+`SELECT catalogo_privado.approve_origin('${institution}','${source}','${sourceApproval}',
      decode('${approver}','hex'),'${ctx.origin}',decode('${digest}','hex'),clock_timestamp()+interval '10 days');`),sourceApproval);
    const capture={...task,station:'FG2',job:randomUUID(),source,url};
    assert.equal(await query(permit+admit(capture)),'t');
    assert.equal(await query(flow+current(capture)),'t');
    const q2={...capture,...initial,status:200,rawRef:randomUUID(),
      stages:initial.stages.map(stage=>({...stage,ref:randomUUID()}))};
    const saved=JSON.parse(await query(record(q2)));
    assert.equal(saved.course,initial.fields.course);
    assert.equal(await query("SET LOCAL ROLE NONE; SELECT quality,missing FROM catalogo_privado.course_state;"),'pending|{mode}');
    // Aislar el monitor con una revisión corregida en el fixture revertido.
    // tipos.mjs usa el Panel firmado real para acreditar la corrección.
    const claim=JSON.parse(await query(`SET LOCAL ROLE NONE;
      GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
      ${owner}
      SET LOCAL sm.panel_role='admin';
      SET LOCAL sm.panel_actor='${approver}';
      UPDATE course_state SET version=2,manual='{"mode":"Virtual"}',actor=decode('${approver}','hex'),
        request_id=gen_random_uuid(),reason='Corrección sintética del banco';
      INSERT INTO revision(course_id,edition_id,revision_no,actor,request_id,reason)
        SELECT course_id,edition_id,2,decode('${approver}','hex'),gen_random_uuid(),'Prueba de vigilancia' FROM revision;
      INSERT INTO observation(round_id,batch,item,attempt,purpose,actor,source_id,course_id,edition_id,revision_no,
        digest,url,observed_at,valid_until,status,matched,observed_date,observed_digest)
      SELECT '${round}',f.batch,f.item,1,'initial',b.operator_hash,f.source_id,v.course_id,v.edition_id,v.revision_no,
        v.digest,f.url,f.captured_at,f.evidence_until,200,true,e.starts,f.raw_hash
      FROM revision v JOIN intake f USING(capture_id) JOIN flow_batch b USING(batch)
        JOIN edition e USING(course_id,edition_id) WHERE f.capture_id='${saved.capture}' AND v.revision_no=2;
      INSERT INTO decision SELECT '${approval}',course_id,edition_id,revision_no,digest,round_id,'approve',NULL,
        decode('${approver}','hex'),'Ensayo DMC registrado',NULL,clock_timestamp()+interval '12 hours'
        FROM observation WHERE round_id='${round}';
      SELECT live_edition('${approval}')->'binding';`));
    assert.equal(claim.initial.rawHash,initial.raw);
    assert.equal(claim.initial.capture,saved.capture);
    const ref={course:claim.id,edition:claim.edition,revision:claim.revision,round:claim.initial.round,capture:claim.initial.capture,
      raw:claim.initial.rawHash,zone:claim.zone,start:claim.start};
    console.log('FG2 DMC vectores sintéticos en PG17, 3 etapas, captura y referencia inicial concordantes, decisión sintética distinta.');
    const cases={...samples,
      zone:{...equivalent,baseline:{...ref,zone:'UTC'}},course:{...equivalent,baseline:{...ref,course:randomUUID()}},
      round:{...equivalent,baseline:{...ref,round:randomUUID()}},digest:{...equivalent,digest:sha('otra revisión')},
      modality:{...equivalent,dmc:{...equivalent.dmc,mode:'online'}},
      price:{...equivalent,dmc:{...equivalent.dmc,price_pen:0}},
      edition:{...equivalent,baseline:{...ref,edition:'2'}},
      revision:{...equivalent,baseline:{...ref,revision:1}}, mismatch:{...equivalent,baseline:{...ref,capture:randomUUID()}},
      origin:{...equivalent,dmc:{...equivalent.dmc,url:url+'/'}}, prior:{...equivalent,baseline:{...ref,raw:sha('ajeno')}},
      method:{...equivalent,dmc:{...equivalent.dmc,version:'dmc-v2'}}, mass:{...equivalent,massFailure:true},
      noFacts:{raw:initial.raw,date:claim.start}, sameRawWrongOffer:{...samples.offer,raw:initial.raw}};
    delete cases.initial;
    for (const [label,obs] of Object.entries(cases)){
      const order3={...capture,station:'FG3',job:randomUUID(),approval,massFailure:!!obs.massFailure};
      assert.equal(await query('SAVEPOINT roundtrip;'+permit+admit(order3)),'t');
      assert.equal(await query(flow+current(order3)),'t');
      const request={...order3,baseline:ref,status:200,matched:label!=='equivalent',digest:claim.decision.digest,...obs};
      const result=JSON.parse(await query(record(request)));
      const accepted=label==='equivalent';
      assert.equal(result.down,false);
      const check=await query(owner+`SELECT o.matched,live_edition('${approval}') IS NOT NULL,
         o.monitor_raw=decode('${obs.raw}','hex'),f.raw_hash=decode('${initial.raw}','hex'),
         coalesce(o.monitor_facts=sha256(convert_to((z.field_sources->'dmc')::text,'UTF8')),false),
         o.monitor_raw<>f.raw_hash,o.incident_at IS NULL
        FROM observation o JOIN revision v USING(course_id,edition_id,revision_no,digest)
        JOIN intake f USING(capture_id) JOIN stage_result z USING(capture_id)
        JOIN flow_receipt r ON r.round_id=o.round_id AND r.batch=o.batch
        WHERE o.round_id='${result.round}' AND z.stage='classified';`);
      const bits=check.split('|');
      assert.deepEqual(bits.slice(0,4),[accepted?'t':'f',accepted?'t':'f','t','t'],label);
      assert.equal(bits[6],'t');
      if(accepted)assert.deepEqual(bits.slice(4,6),['t','t']);
      console.log('DMC PG17',label,accepted?'visible, dos huellas brutas distintas, evidencia funcional idéntica':'oculta, recibo sin baja');
      if(label==='offer'){
        const next={...order3,job:randomUUID()};
        assert.equal(await query(permit+admit(next)),'t');
        const later=JSON.parse(await query(flow+record({...next,...equivalent,status:200,matched:false,baseline:ref,digest:claim.decision.digest})));
        assert.equal(await query(owner+`SELECT matched,live_edition('${approval}') IS NULL FROM observation WHERE round_id='${later.round}';`),'t|t');
        console.log('DMC divergencia de oferta seguida por respuesta conforme. No reaparece la decisión anterior.');
      }
      assert.equal(await query('ROLLBACK TO roundtrip; RELEASE roundtrip; SELECT 1;'),'1');
    }
    p.stdin.end('ROLLBACK;\n');
    assert.equal((await closed)[0],0);
  } finally {
    if(p.exitCode===null)p.kill();
  }
  assert.equal(stable(),before);
  console.log('009 DMC orden, contexto, admisión, GET simulado y recibo enlazado por manifiesto. Barra rechazada, 28 pares sin cambios.');
}
