import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {audience,endpoint} from '../../scripts/certificacion/acciones/contrato.mjs';
import {lab} from './acciones-lab.mjs';

test('014 Actions · un tag protegido, sin entradas, secretos de BD ni privilegios en el banco',()=>{
  const wf=readFileSync('tests/catalogo/piloto-014.historico.yml','utf8');
  assert.match(wf,/tags: \['cert-fg-014-\*'\]/);
  assert.match(wf,/github\.ref_protected/);
  assert.match(wf,/github\.repository_owner_id == '18040405'/);
  assert.doesNotMatch(wf,/workflow_dispatch|schedule:|branches:|secrets\.|environment:|inputs:|self-hosted/);
  assert.equal(wf.match(/: write/g).length,1);
  assert.match(wf,/id-token: write/);
  assert.doesNotMatch(readFileSync('.github/workflows/catalogo.yml','utf8'),/id-token:/);
});
test('014 Actions · cadena con OIDC firmado en laboratorio y progreso cerrado por ficha',async()=>{
  const l=lab();await l.start();
  assert.equal(l.stat.calls,17);assert.equal(l.stat.posted,17);
  assert.deepEqual(l.results.filter(x=>x.operation==='FG3').map(x=>x.school),['DataPath','UTEC']);
  assert.equal(l.results.at(-1).end,'complete');
  assert.ok(l.results.every(x=>Object.keys(x).length===4));
  assert.equal((await l.call(1)).status,403);
  assert.equal(l.stat.calls,17);
});
test('014 Actions · ramas, fork, tag movido, workflow distinto y repetición sin pedir identidad',async()=>{
  for(const patch of [{GITHUB_REF_TYPE:'branch'},{GITHUB_REF_PROTECTED:'false'},{GITHUB_RUN_ATTEMPT:'2'},
    {GITHUB_REPOSITORY_ID:'1'},{GITHUB_REPOSITORY_OWNER_ID:'1'},{GITHUB_WORKFLOW_SHA:'1'.repeat(40)},{PILOT_RUNNER:'self-hosted'},
    {ACTIONS_ID_TOKEN_REQUEST_URL:'https://invalid.invalid/'}]){
    const l=lab();Object.assign(l.env,patch);
    await assert.rejects(l.start());assert.equal(l.stat.tokens,0);
  }
  for(const patch of [{branch:'2'.repeat(40)},{open:true},{type:'tag'},{fork:true},{forced:true}]){
    const l=lab();Object.assign(l.opts,patch);
    if(patch.fork)l.event.repository.fork=true;
    if(patch.forced)l.event.forced=true;
    await assert.rejects(l.start());assert.equal(l.stat.tokens,0);
  }
});
test('014 Actions · pasarela revalida la firma, desarrollo protegido y todos los ámbitos',async()=>{
  const l=lab();
  for(const claim of [{iss:'otro'},{sub:'otro'},{aud:'otra'},{aud:['otro']},{repository:'otro'},
    {repository_id:'2'},{repository_owner_id:'1'},{repository_visibility:'private'},{ref_protected:false},
    {event_name:'pull_request'},{ref_type:'branch'},{ref:'refs/heads/main'},{workflow_ref:'otro'},
    {workflow_sha:'f'.repeat(40)},{job_workflow_ref:'otro'},{sha:'otro'},{exp:1},{iat:1},{nbf:4102444800},
    {runner_environment:'self-hosted'},{run_attempt:'2'},{actor_id:'x'}]){
    assert.equal((await l.call(1,claim)).status,403);
  }
  assert.equal((await l.call(1,{},true)).status,403);
  l.opts.open=true;assert.equal((await l.call(1)).status,403);
  l.opts.open=false;l.opts.branch='f'.repeat(40);assert.equal((await l.call(1)).status,403);
  assert.equal(l.stat.calls,0);
});
test('014 Actions · solo permiso inmediato vigente y limpio antes de la primera señal',async()=>{
  for(const patch of [{mode:null},{mode:'night'},{state:'revoked'},{state:'expired'},{steps:1},{active:1},{ends:new Date().toISOString()}]){
    const l=lab();Object.assign(l.plan,patch);
    await assert.rejects(l.start());assert.equal(l.stat.calls,0);
  }
  const l=lab();l.opts.attempt=2;await assert.rejects(l.start());assert.equal(l.stat.calls,0);
});
test('014 Actions · no avanza sin acuse o relectura, ni con otra ejecución',async()=>{
  for(const flag of ['unconfirmed','cut','lost']){
    const l=lab();l.opts[flag]=true;await assert.rejects(l.start());
    assert.equal(l.stat.calls,1);assert.equal(l.stat.posted,1);
    await l.call(1,{run_id:'29'});await l.call(2,{run_id:'29'});
    assert.equal(l.stat.calls,1);
  }
  const l=lab();
  await Promise.all([l.call(1),l.call(1,{run_id:'30'})]);
  assert.equal(l.stat.calls,1);
  l.plan.history[0].digest='f'.repeat(64);
  await l.call(2);await l.call(2,{run_id:'30'});
  assert.equal(l.stat.calls,1);
});

test('014 Actions · regla protegida comprobada incluso sin claim opcional',async()=>{
  for(const patch of [{id:1},{source:'otro'},{source_type:'Organization'},{target:'branch'},
    {enforcement:'evaluate'},{conditions:{ref_name:{include:['refs/tags/*'],exclude:[]}}},
    {conditions:{ref_name:{include:['refs/tags/cert-fg-014-*'],exclude:['otro']}}},
    {rules:[{type:'creation'}]}]){
    const l=lab();l.opts.rules=patch;
    assert.equal((await l.call(1,{ref_protected:undefined})).status,403);
    assert.equal(l.stat.calls,0);
  }
  const l=lab();
  assert.equal((await l.call(1,{ref_protected:undefined})).status,200);
  assert.equal(l.stat.calls,1);
});

test('014 Actions · método y ordinal vinculados, sin entradas ni salida a otro origen',async()=>{
  const l=lab(),url=endpoint(l.tag),jwt=await l.token(audience(l.tag,1,'GET'));
  const write=await l.token(audience(l.tag,1,'POST'));
  for(const [address,step,body,key] of [[url,1,null,jwt],[url,2,null,write],[url,1,'{}',write],[url+'?foo=1',1,null,write]]){
    const req=new Request(address,{method:'POST',headers:{authorization:'Bearer '+key,'X-Pilot-Step':String(step)},body});
    assert.equal((await l.route(req)).status,403);
  }
  const read=await l.route(new Request(url,{headers:{authorization:'Bearer '+jwt,'X-Pilot-Step':'1'}}));
  assert.equal(read.status,403);
  assert.equal(l.stat.calls,0);
});
test('014 Actions · espera limitada, cambio de HEAD y revocación durante el recorrido',async()=>{
  const waiting=lab();waiting.opts.delay=true;
  await assert.rejects(waiting.start());
  assert.deepEqual([waiting.stat.posted,waiting.stat.gets,waiting.stat.calls],[1,48,1]);
  const drift=lab();drift.opts.moved=true;
  await assert.rejects(drift.start());assert.equal(drift.stat.calls,1);
  const revoked=lab();await revoked.call(1);
  revoked.plan.state='revoked';
  await revoked.call(2);await revoked.call(3);
  assert.deepEqual(revoked.plan.history.map(r=>r.action),['enable','disable']);
  const changed=lab();await changed.call(1);
  changed.plan.human='f'.repeat(64);
  await changed.call(2);assert.equal(changed.stat.calls,1);
});

test('014 Actions · sujeto inmutable exacto, IDs independientes y referencia del workflow sin IDs',async()=>{
  const l=lab(), ref='refs/tags/'+l.tag;
  const workflow='romelhc95/studiamatch/.github/workflows/piloto-014.yml@'+ref;
  const sub='repo:romelhc95@18040405/studiamatch@1510608913:ref:'+ref;
  for(const change of [
    {sub:'repo:romelhc95/studiamatch:ref:'+ref},
    {sub:sub.replace('18040405','18040406')},
    {sub:sub.replace('1510608913','1510608914')},
    {repository_owner_id:'18040406'},{repository_id:'1510608914'},
    {workflow_ref:workflow.replace('romelhc95/studiamatch','romelhc95@18040405/studiamatch@1510608913')},
    {workflow_sha:'b'.repeat(40)},{job_workflow_sha:'b'.repeat(40)}
  ])assert.equal((await l.call(1,change)).status,403);
  assert.equal(l.stat.calls,0);
  assert.equal((await l.call(1,{sub,workflow_ref:workflow,workflow_sha:l.env.GITHUB_SHA})).status,200);
  assert.equal(l.stat.calls,1);
  const wrong=lab();wrong.config.OWNER_ID='18040406';
  assert.equal((await wrong.call(1)).status,403);
  assert.equal((await wrong.call(1,{repository_owner_id:'18040406'})).status,403);
  assert.equal(wrong.stat.calls,0);
  const moved=lab();moved.event.repository.owner.id=18040406;
  await assert.rejects(moved.start());assert.equal(moved.stat.tokens,0);
});
