import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {generateKeyPairSync} from 'node:crypto';
import {handle} from '../../scripts/certificacion/acciones/routine-gateway.mjs';
import {due,perform} from '../../scripts/certificacion/acciones/routine.mjs';
import {repo,repoId,ownerId} from '../../scripts/certificacion/acciones/contrato.mjs';

test('Actions manual en ambos, sin reloj duplicado ni etiquetas',()=>{
  assert.ok(!existsSync('.github/workflows/piloto-014.yml'));
  assert.ok(!existsSync('.github/workflows/flujos.yml'));
  for(const station of ['FG1','FG2','FG3']){
    const file=station.toLowerCase();
    const wf=readFileSync('.github/workflows/'+file+'.yml','utf8');
    assert.match(wf,/develop.*workflow_dispatch/);
    assert.match(wf,/main.*workflow_dispatch/);
    assert.match(wf,/'on':\n  workflow_dispatch:\npermissions: {}/);
    assert.ok(wf.includes('group: '+file+'-${{ github.ref }}'));
    assert.doesNotMatch(wf,/schedule:|secrets\.|environment:|tags:|inputs:|self-hosted/);
    assert.deepEqual(wf.match(/trigger\.mjs FG\d/g),['trigger.mjs '+station]);
  }
});
test('Hora de Lima, domingo final, año bisiesto, cambios de mes, pausa y calendario editado',()=>{
  const slot=(t,k='FG1',row)=>due(new Date(t+'Z'),k,row);
  assert.equal(slot('2028-02-20T05:00'),null);
  assert.equal(slot('2028-02-27T04:59'),null);
  assert.equal(slot('2028-02-27T05:00'),'2028-02-27');
  assert.equal(slot('2028-02-27T06:00'),null);
  assert.equal(slot('2028-02-29T05:00','FG2'),'2028-02-29');
  assert.equal(slot('2028-03-01T11:00','FG3'),'2028-03-01');
  assert.equal(slot('2028-03-01T05:00','FG3'),null);
  const row={days:[3],minute:75,paused:false};
  assert.equal(slot('2028-03-01T06:15','FG2',row),'2028-03-01');
  for(const change of [{last:'2028-03-01'},{paused:true},{minute:null},{days:[4]}])
    assert.equal(slot('2028-03-01T06:15','FG2',{...row,...change}),null);
});
test('Un corte tras la reserva nunca repite la lectura',async()=>{
  const steps=[];let reads=0;
  const origin='https://abc.invalid';
  const db={step(op){steps.push(op);return {job:'1',url:origin+'/dir',origin,spacing:3};}};
  await assert.rejects(perform(db,'FG1','14',async()=>{reads++;throw Error();}));
  assert.equal(reads,1);assert.deepEqual(steps,['take']);
});
test('OIDC sintético de main aislado, rama y SHA exactos, sin segunda ejecución ni certificados cruzados',async()=>{
  const req=createRequire(new URL('../../scripts/certificacion/acciones/package.json',import.meta.url));
  const {SignJWT,createLocalJWKSet,exportJWK}=await import(pathToFileURL(req.resolve('jose')));
  const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
  const jwks=createLocalJWKSet({keys:[{...await exportJWK(publicKey),kid:'prueba',alg:'RS256'}]});
  const ref='refs/heads/main',sha='a'.repeat(40),now=Math.floor(Date.now()/1000);
  let calls=0;
  const env={BRANCH:'main',COMMIT:sha,PUBLIC_ORIGINS:'["https://escuela.invalid"]',PUBLIC_SOURCE:{},PRODUCTION:{
    step({project,nonce,op,args}){assert.equal(op,'take');assert.equal(args.slot,null);calls++;return {project,nonce,value:null};}
  }};
  async function send(change={},other={},headers={},body){
    const token=await new SignJWT({ref,sha,ref_type:'branch',workflow_ref:repo+'/.github/workflows/fg2.yml@'+ref,
      workflow_sha:sha,repository:repo,repository_id:repoId,repository_owner_id:ownerId,repository_owner:'romelhc95',
      event_name:'workflow_dispatch',repository_visibility:'public',runner_environment:'github-hosted',run_id:'15',run_attempt:'1',actor_id:'4',
      aud:'urn:studiamatch:flows:main:FG2:1',iss:'https://token.actions.githubusercontent.com',
      sub:'repo:romelhc95@'+ownerId+'/studiamatch@'+repoId+':ref:'+ref,iat:now,nbf:now,exp:now+100,jti:'ensayo',...change})
      .setProtectedHeader({kid:'prueba',alg:'RS256'}).sign(privateKey);
    return handle(new Request('https://flujos.studiamatch.com/FG2/1',{method:'POST',headers:{authorization:'Bearer '+token,...headers},body}),
      {...env,...other},jwks,async()=>Response.json({name:'main',protected:true,commit:{sha}}));
  }
  assert.equal((await send()).status,200);
  const zero={'content-length':'0'};
  assert.equal((await send({},{},zero,'')).status,200);
  for(const [headers,body] of [[zero,'x'],[{},'x'],[{'content-length':'1'}],
    [{...zero,'transfer-encoding':'chunked'},''],[{...zero,origin:'null'},''],[{...zero,cookie:'a=b'},'']])
    assert.equal((await send({},{},headers,body)).status,403);
  assert.equal((await send({sha:'b'.repeat(40)},{},zero,'')).status,403);
  for(const bad of [{event_name:'schedule'},{run_attempt:'2'},{ref:'refs/heads/develop'},{sha:'b'.repeat(40)},{repository_id:'9'}])
    assert.equal((await send(bad)).status,403);
  assert.equal((await send({},{CERT_SERVICE:'routine'})).status,403);
  const workflow=name=>repo+'/.github/workflows/'+name+'.yml@'+ref;
  assert.equal((await send({job_workflow_ref:workflow('fg2'),job_workflow_sha:sha})).status,200);
  for(const name of ['fg1','fg3','flujos','FG2']){
    assert.equal((await send({workflow_ref:workflow(name)})).status,403);
    assert.equal((await send({job_workflow_ref:workflow(name)})).status,403);
  }
  assert.equal((await send({job_workflow_ref:''})).status,403);
  assert.equal(calls,3);
});

test('Promoción por cambio tras merge revisado. Sin efectos cruzados ni repetición ante corte',async()=>{
  const {components,promote}=await import('../../scripts/certificacion/acciones/promotion.mjs');
  assert.deepEqual(components('main',['db/certificacion/supabase/a.sql','docs/b.md']),['flows']);
  assert.deepEqual(components('develop',['scripts/certificacion/acciones/trigger.mjs']),['flows']);
  const sha='a'.repeat(40),review={id:'1',repository:repo,repositoryId:repoId,event:'push',workflow:'.github/workflows/catalogo.yml',
    result:'success',protected:true,sha,before:'b'.repeat(40),tree:'c'.repeat(40),mergeSha:sha,base:'develop',branch:'develop',review:'APPROVED',merged:true};
  const seen=new Set(),calls=[];
  const ports={target:'certification',completed:()=>review,changed:()=>['web/src/a.ts','db/certificacion/new.sql'],head:()=>sha,
    reserve({component}){if(seen.has(component))return false;seen.add(component);return true;},
    publish(x){calls.push(x);},effective:()=>({...calls.at(-1),gatewaySha:calls.at(-1).sha})};
  for(const patch of [{review:null},{merged:false},{result:'failure'},{protected:false}])
    await assert.rejects(promote('1',{...ports,completed:()=>({...review,...patch})}));
  await assert.rejects(promote('1',{...ports,target:'production'}));
  assert.equal(calls.length,0);
  assert.deepEqual(await promote('1',ports),['database','services','flows']);
  seen.clear();
  await assert.rejects(promote('1',{...ports,effective:()=>null}));
  await assert.rejects(promote('1',ports));
  assert.equal(calls.length,4);
});

test('Emisor por minuto y manual usan el mismo motor. Orden, fallo y destino aislados',async()=>{
  const {tick,store,source}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  const claims=[],starts=[];
  const db={async step(op,args){
    if(op==='poll'){
      claims.push(args.station);
      return args.station==='FG3'?null:{run:'10',slot:args.station==='FG1'?'calendar':'admin'};
    }
    if(op==='watch'){assert.equal(args.station,'FG2');return 'closed';}
    assert.equal(op,'take');
    starts.push([args.station,args.slot]);
    return null;
  }};
  await tick(db,assert.fail);
  assert.deepEqual(claims,['FG1','FG2','FG3']);
  assert.deepEqual(starts,[['FG1','calendar'],['FG2','admin']]);
  let calls=0;
  await assert.rejects(tick({step(){calls++;throw Error();}},assert.fail));
  assert.equal(calls,1);
  assert.throws(()=>store({BRANCH:'develop',PRODUCTION:{}}));
  await assert.rejects(store({BRANCH:'main',PRODUCTION:{step:()=>({project:'cross'})}}).step('take',{station:'FG1'}));
  await assert.rejects(source({PUBLIC_ORIGINS:'["https://uno.invalid"]',PUBLIC_SOURCE:{fetch:assert.fail}})('https://dos.invalid/'));
});

test('Receptor de merge obtiene revisión y archivos del origen fijado, comprueba versión efectiva',async()=>{
  const {receive}=await import('../../scripts/certificacion/acciones/receiver.mjs');
  const sha='a'.repeat(40),base='b'.repeat(40),tree='c'.repeat(40);
  const branch='develop',target='certification',repository={id:Number(repoId),full_name:repo};
  const docs={
    'actions/runs/27':{id:27,repository,head_repository:repository,path:'.github/workflows/catalogo.yml',
      head_branch:branch,status:'completed',conclusion:'success',event:'push',head_sha:sha},
    'branches/develop':{protected:true,name:branch,commit:{sha}},
    ['commits/'+sha+'/pulls?per_page=100']:[{number:2,merge_commit_sha:sha,merged_at:'2026-01-02',
      base:{repo:repository,ref:branch},head:{sha},user:{id:1},changed_files:1}],
    'pulls/2/reviews?per_page=100':[{state:'APPROVED',user:{id:2},author_association:'COLLABORATOR',commit_id:sha,submitted_at:'2026-01-01'}],
    ['git/commits/'+sha]:{sha,tree:{sha:tree},parents:[{sha:base}]},
    'pulls/2/files?per_page=100':[{filename:'web/src/b.ts'}]
  };
  docs['pulls/2']={...docs['commits/'+sha+'/pulls?per_page=100'][0],merged:true};
  const read=url=>Response.json(docs[url.split(repo+'/')[1]]);
  const sent=[],env={BRANCH:branch,PUBLISHER:{target:()=>target,previous:()=>base,preflight(){},complete:(before,after)=>{assert.equal(before,base);assert.equal(after,sha);},
    reserve:()=>true,publish:r=>sent.push(r),effective:()=>({...sent.at(-1),gatewaySha:sent.at(-1).sha})}};
  assert.deepEqual(await receive('27',env,read),['services','flows']);
  docs['pulls/2/reviews?per_page=100'][0].state='DISMISSED';
  await assert.rejects(receive('27',env,read));
  assert.equal(sent.length,2);
});

test('Salida privada limitada a la URL autorizada. Sin cabeceras heredadas ni redirecciones',async()=>{
  const {capture}=await import('../../scripts/certificacion/acciones/public-source.mjs');
  const url='https://fuente.invalid/lista', env={PERMITTED_URLS:JSON.stringify([url])};
  const req=new Request(url,{headers:{'x-test':'omitir'}});
  let reads=0;
  const read=async(address,options)=>{
    reads++;assert.equal(address,url);
    assert.equal(options.headers,undefined);assert.equal(options.redirect,'error');assert.equal(options.credentials,'omit');
    return Object.defineProperty(new Response('ok'),'url',{value:url});
  };
  assert.equal(await (await capture(req,env,read)).text(),'ok');
  await assert.rejects(capture(new Request(url+'/otra'),env,read));
  await assert.rejects(capture(req,env,()=>Response.redirect(url+'2')));
  assert.equal(reads,1);
});

test('Políticas de producción para la primera configuración y comprobación por respuesta',async()=>{
  const {store}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  const {defaults,production}=await import('../../scripts/certificacion/acciones/production-port.mjs');
  const recorded=[];
  const db=store({BRANCH:'main',PRODUCTION:{step:async({op,project,nonce,args})=>{
    assert.equal(op,'poll');recorded.push(args.defaults);
    return {project,nonce,value:null};
  }}});
  for(const station of ['FG1','FG2','FG3'])await db.step('poll',{station});
  assert.deepEqual(recorded.map(r=>[r.minute,r.paused,r.lastSunday,r.days.length]),[
    [0,false,true,1],[0,false,false,7],[360,false,false,7]]);
  assert.equal(due(Date.parse('2028-02-27T05:00:00Z'),'FG1',defaults('FG1')),'2028-02-27');
  await assert.rejects(production({},'routine','poll',[{station:'FG1'}]));
});

test('La reserva de entrega sobrevive al reinicio y no repite un envío incierto',async()=>{
  const {publisher}=await import('../../scripts/certificacion/acciones/journal.mjs');
  const base='a'.repeat(40),sha='b'.repeat(40),tree='c'.repeat(40),target='production';
  const r={component:'services',target,sha,tree,before:base};
  for(const success of [false,true]){
    let calls=0;
    const storage=new Map();
    storage.put=storage.set;storage.transaction=fn=>fn(storage);
    const open=()=>publisher(storage,{TARGET:target,INITIAL_HEAD:base,SERVICES:{
      publish(){calls++;if(!success)throw Error('Corte');},effective:()=>r
    }});
    assert.equal(await open().reserve(r),true);
    if(success){
      await open().publish(r);
      await open().effective(target,'services');
      await open().complete(base,sha,tree,['services']);
    }else await assert.rejects(open().publish(r));
    assert.equal(await open().reserve(r),false);
    await assert.rejects(open().publish(r));
    assert.equal(calls,1);
    assert.equal(await open().previous(target),success?sha:base);
  }
});

test('Incorporación a FG1 solo consulta cierre y un cierre incierto detiene FG2',async()=>{
  const {waitClosed}=await import('../../scripts/certificacion/acciones/wait-close.mjs');
  const {tick}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  const ops=[];
  assert.deepEqual(await perform({step(op){ops.push(op);return {joined:true};}},'FG1','14',assert.fail),{state:'joined',wait:0});
  assert.deepEqual(ops,['take']);
  for(const end of ['closed','blocked','idle','joined','lost']){
    let reads=0, sleeps=0, takes=0;
    const db={step(op,a){
      if(op==='poll')return a.station==='FG2'?{slot:'calendar',run:'15'}:null;
      assert.equal(a.station,'FG2');
      if(op==='watch'){
        if(++reads===1)return 'joined';
        if(end==='lost')throw Error();
        return end;
      }
      if(op==='park'){
        assert.equal(end,'joined');assert.equal(reads,30);
        return {run:a.run,seq:a.seq,parked:true};
      }
      assert.equal(op,'take');assert.equal(reads,2);takes++;return null;
    }};
    const call=tick(db,assert.fail,async ms=>{assert.equal(ms,5000);sleeps++;});
    if(end==='joined')assert.equal((await call)[0].state,'parked');
    else if(end==='closed')await call;
    else await assert.rejects(call);
    assert.equal(takes,end==='closed'?1:0);
    assert.equal(reads,end==='joined'?30:2);
    assert.equal(sleeps,reads-1);
  }
  await assert.rejects(waitClosed(async()=>null,assert.fail));
});

test('Release automático tras CI, Free y Pages nativas, barrera por árbol y fallo sin repetir',async()=>{
  const {descriptor}=await import('../../scripts/certificacion/acciones/release-config.mjs');
  const {scheduledRelease,runRelease,ready,readGate,resume}=await import('../../scripts/certificacion/acciones/release-control.mjs');
  const {waitRelease}=await import('../../web/scripts/certificacion.mjs');
  const sha='a'.repeat(40),base='b'.repeat(40),tree='c'.repeat(40),repository={id:Number(repoId),full_name:repo};
  for(const branch of ['develop','main'])for(const fault of ['','ci','database','lost','drift']){
    const config=descriptor(branch,base,'lab'),env=config.vars,cert=branch==='develop';
    assert.ok(config.compatibility_flags.includes('fetch_redirect_error'));
    let alarm=false,cut;
    const {groups,digest}=await import('../../scripts/certificacion/acciones/delivery.mjs');
    const {deposit}=await import('../../scripts/certificacion/acciones/packet.mjs');
    assert.deepEqual(config.triggers.crons,[cert?'*/3 * * * *':'*/5 * * * *']);
    assert.equal(config.routes.length,cert?1:0);
    const storage=new Map(),sent=[],seen=[];
    storage.put=storage.set;storage.transaction=fn=>fn(storage);
    const run={id:27,repository,head_repository:repository,path:'.github/workflows/catalogo.yml',
      head_branch:branch,status:'completed',conclusion:fault==='ci'?'failure':'success',event:'push',head_sha:sha};
    const pr={number:2,merged:true,merge_commit_sha:sha,merged_at:'2026-01-02',
      base:{repo:repository,ref:branch},head:{sha},user:{id:1},changed_files:3};
    const docs={
      ['actions/workflows/catalogo.yml/runs?event=push&status=success&per_page=1&branch='+branch]:{workflow_runs:[run]},
      'actions/runs/27':run,['branches/'+branch]:{protected:true,name:branch,commit:{sha}},
      ['commits/'+sha+'/pulls?per_page=100']:[pr],'pulls/2':pr,
      'pulls/2/reviews?per_page=100':[{state:'APPROVED',user:{id:2},author_association:'MEMBER',commit_id:sha,submitted_at:'2026-01-01'}],
      ['git/commits/'+sha]:{sha,tree:{sha:tree},parents:[{sha:base}]},
      'pulls/2/files?per_page=100':['db/free-nueva.mjs','web/src/b.ts','admin/a.ts'].map(filename=>({filename}))
    };
    const read=url=>Response.json(docs[url.split(repo+'/')[1]]);
    storage.setAlarm=()=>{alarm=true;};
    if(cert){
      await runRelease(storage,env,assert.fail);
      assert.equal(storage.size,0);
      const bytes=Buffer.alloc(512),modules=Object.fromEntries(Object.values(groups).flat().map(k=>[k,{data:bytes.toString('base64')}]));
      for(const m of Object.values(modules))m.sha256=await digest(bytes);
      const raw=JSON.stringify({run:'28',sha,tree,before:base,modules}),hash=await digest(raw);
      await deposit(storage,env,{run:'28',sha,tree,before:base,hash,event:'push'},raw);
      const path='.github/workflows/entrega-cert.yml',pipeline=readFileSync(path);
      env.PIPELINE_SHA256=await digest(pipeline);
      docs['contents/'+path+'?ref='+sha]={path,encoding:'base64',content:pipeline.toString('base64')};
      docs['actions/runs/28']={...run,id:28,run_attempt:1,path:'.github/workflows/entrega-cert.yml',conclusion:'success'};
      docs['actions/runs/28/attempts/1/jobs?per_page=100']={total_count:2,jobs:['build','deposit-'+hash].map(
        (name,i)=>({name,id:i+1,run_id:28,head_sha:sha,status:'completed',conclusion:'success'}))};
    }
    let stale=false;
    for(const {binding,service} of config.services){
      assert.ok(service.startsWith(cert?'sm-cert-':'sm-pro-'));
      const component=binding.toLowerCase().replace(/^(stage|activate)_/,'');
      env[binding]={
        observe:()=>({account:'test',schema:{}}),
        inspect:(r,m)=>Object.fromEntries(Object.keys(m).map(n=>[n,{changed:true}])),
        stage:g=>Object.fromEntries(Object.entries(g.modules).map(([n,m])=>[n,{version:'new',sha256:m.sha256}])),
        activate(g){return this.publish(g.request);},
        preflight:(r,p)=>({...r,cut:cut=p.CUT_SHA256}),
        publish(r){
          assert.equal(r.target,env.TARGET);
          sent.push(r.component);
          if(fault==='lost'&&component==='services')throw Error('acuse perdido');
        },
        effective(p){
          seen.push(component);
          const bad=(fault==='database'&&component==='database')||((stale||fault==='drift')&&component==='services');
          return {component,sha,gatewaySha:sha,tree:bad?base:tree,target:env.TARGET,cut:p?.CUT_SHA256??cut};
        }
      };
    }
    let stopped=0;
    env.LEDGER={getByName(name){
      assert.equal(name,'delivery');
      return {process:()=>runRelease(storage,env,read),ready:(s,t)=>ready(storage,env,s,t)};
    }};
    const fire=async()=>{
      await scheduledRelease({cron:config.triggers.crons[0],noRetry(){stopped++;}},env);
      while(alarm){alarm=false;await resume(storage,env,read,(_,value)=>value);}
    };
    const send=async(url,options)=>Object.defineProperty(await readGate(new Request(url,options),env),'url',{value:url});
    if(fault){
      await assert.rejects(fire());
      const initial=sent.slice();
      if(fault==='ci')assert.deepEqual(initial,[]);
      await assert.rejects(waitRelease(sha,tree,send,assert.fail,true));
      if(fault!=='ci')await fire();
      assert.deepEqual(sent,initial);
      assert.equal(storage.has('ready'),false);
      continue;
    }
    if(cert){
      let waits=0;
      await waitRelease(sha,tree,send,async()=>{waits++;await fire();});
      assert.equal(waits,1);
      await waitRelease(sha,tree,send,assert.fail,true);
      await assert.rejects(waitRelease(sha,base,send,assert.fail,true));
      stale=true;
      await assert.rejects(waitRelease(sha,tree,send,assert.fail,true));
    }else{
      await fire();
      await assert.rejects(waitRelease(sha,tree,send,assert.fail,true));
    }
    await fire();
    assert.equal(stopped,2);
    assert.equal(storage.get('head'),sha);
    assert.deepEqual(sent,cert?['services','flows','admin']:['database','services','flows','admin','pages']);
    assert.deepEqual(seen.slice(0,4),['database','services','flows','admin']);
    await assert.rejects(scheduledRelease({cron:'* * * * *',noRetry(){}},env));
    await assert.rejects(scheduledRelease({cron:'*/5 * * * *',noRetry(){}},{...env,BRANCH:cert?'main':'develop'}));
  }
});

test('Cada SHA actualiza la pasarela aun si solo cambia documentación, workflow o BD',async()=>{
  const {promote}=await import('../../scripts/certificacion/acciones/promotion.mjs');
  for(const branch of ['develop','main']){
    for(const path of ['docs/guia.md','.github/workflows/catalogo.yml','db/free-nueva.mjs','db/certificacion/schema.sql']){
      const sha='a'.repeat(40),before='b'.repeat(40),tree='c'.repeat(40);
      const actual=[],ports={target:branch==='develop'?'certification':'production',
        completed:()=>({id:'1',repository:repo,repositoryId:repoId,event:'push',workflow:'.github/workflows/catalogo.yml',
          result:'success',protected:true,sha,before,tree,mergeSha:sha,branch,base:branch,review:'APPROVED',merged:true}),
        changed:()=>[path],head:()=>sha,reserve:()=>true,publish:r=>actual.push(r.component),
        effective:(target,component)=>({target,component,tree,sha,gatewaySha:sha})};
      assert.ok((await promote('1',ports)).includes('flows'));
      assert.deepEqual(actual.filter(x=>x==='flows'),['flows']);
      await assert.rejects(promote('1',{...ports,effective:(...args)=>({...ports.effective(...args),gatewaySha:before})}));
    }
  }
});

test('Pages dispone de 360 s. Espera tardía, plazo agotado y fase consumida sin reenvío',async()=>{
  const {waitRelease}=await import('../../web/scripts/certificacion.mjs');
  const {resume}=await import('../../scripts/certificacion/acciones/release-control.mjs');
  let elapsed=0;
  const send=async url=>({url,status:elapsed>=330?204:425});
  await waitRelease('a'.repeat(40),'b'.repeat(40),send,()=>{elapsed+=15;});
  assert.equal(elapsed,330);
  elapsed=0;
  await assert.rejects(waitRelease('a'.repeat(40),'b'.repeat(40),async url=>({url,status:425}),()=>{elapsed+=15;}));
  assert.equal(elapsed,360);
  const db=new Map([['staging',{run:'123',until:Date.now()-1}],['phase','services']]);
  db.transaction=fn=>fn(db);db.put=db.set;
  const env={BRANCH:'develop',TARGET:'certification'};
  await assert.rejects(resume(db,env,assert.fail));
  await resume(db,env,assert.fail);
  assert.equal(db.get('loading'),'services');
  assert.equal(db.has('phase'),false);
});

test('Horarios informa déficit de FG2 y límite estricto de FG3 sin otro reloj',async()=>{
  const {settingsPage}=await import('../../admin/cloudflare/management.mjs');
  const render=shortfall=>settingsPage({flowsOnly:true,controls:{flows:['FG2','FG3'].map(station=>({
    station,shortfall,paused:false,minute:null,days:[],scheduleRevision:station+':1'
  }))}},String,(_,label)=>label);
  assert.match(render(3),/Cuota diaria insuficiente.*3 orígenes/);
  assert.doesNotMatch(render(0),/Cuota diaria insuficiente/);
  assert.match(render(0),/vence a las 24 horas/);
  assert.equal(render(3).match(/Editar horario de FG/g).length,2);
});

test('Dispatch continúa por ticket confirmado y respeta el coste incluso con enlace adicional',async()=>{
  const {tick}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  for(const cost of [1,2])for(const lost of [false,true]){
    let claim={run:'202',slot:'admin'},done=0,peak=0,spent,visits=0;
    const segments=[];
    const db={cost,async step(op,a){
      spent+=cost;
      if(op==='poll'){
        if(a.station!=='FG3')return null;
        const cursor=claim;claim=null;return cursor;
      }
      assert.equal(a.run,'202');assert.equal(a.seq,done+1);
      if(op==='park'){
        claim={run:a.run,slot:a.slot,seq:a.seq,segment:a.segment+1};
        return {parked:true,run:a.run,seq:a.seq};
      }
      if(op==='take')return done===28?null:{origin:'https://lab.invalid',url:'https://lab.invalid/'+a.seq,job:String(a.seq),spacing:2};
      assert.equal(op,'finish');
      done++;
      if(lost&&done===11)throw Error('Acuse incierto');
      return {state:'hold',job:a.job};
    }};
    const read=async url=>{
      spent+=2;visits++;
      assert.equal(url,'https://lab.invalid/'+visits);
      return Object.defineProperty(new Response(null,{status:503}),'url',{value:url});
    };
    for(let n=0;n<8;n++){
      spent=0;const before=done;
      try{await tick(db,read,async()=>{});}catch(e){assert.ok(lost);assert.equal(e.message,'Acuse incierto');}
      if(done!==before)segments.push(done-before);
      peak=Math.max(peak,spent);
    }
    assert.ok(peak<=47);assert.equal(visits,lost?11:28);
    if(!lost&&cost===1)assert.deepEqual(segments,[10,10,8]);
  }
});

test('Límite compartido de reloj y Actions, cierre confirmado sin petición 101',async()=>{
  const {tick,single}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  for(const cost of [1,2])for(const n of [99,100,101])for(const slot of [null,'admin','calendar']){
    let cursor={run:'201',slot},finished=0,closed=false,spent=0;
    const seen=new Set();
    const db={cost,async step(op,a){
      spent+=cost;
      if(op==='poll'){
        if(a.station!=='FG3')return null;
        const claim=cursor;cursor=null;return claim;
      }
      assert.ok(!closed&&a.seq<=100&&a.seq===finished+1&&a.slot===slot);
      if(op==='park'){
        cursor={...a,segment:a.segment+1};
        return {...a,parked:true};
      }
      if(op==='take'){
        if(finished===n){closed=true;return null;}
        return {origin:'https://lab.invalid',url:'https://lab.invalid/'+a.seq,job:String(a.seq),spacing:2};
      }
      assert.equal(op,'finish');
      closed=++finished===100;
      return {job:a.job,state:'hold',...closed?{closed:true}:{}};
    }};
    const read=async url=>{
      spent+=2;assert.ok(!seen.has(url));seen.add(url);
      return Object.defineProperty(new Response(null,{status:503}),'url',{value:url});
    };
    for(let i=1;i<=100&&!closed;i++){
      spent=0;
      if(slot)await tick(db,read,async()=>{});
      else{
        const row=await single(db,read,'FG3','201',i);
        assert.equal(row.closed===true,i===100&&n>=100);
      }
      assert.ok(spent<=47);
    }
    assert.ok(closed);assert.equal(seen.size,Math.min(n,100));assert.equal(finished,seen.size);
    if(slot)assert.equal(cursor,null);
  }
  const missing={step:async op=>op==='take'?{origin:'https://lab.invalid',url:'https://lab.invalid/x',job:'1',spacing:2}:{state:'hold',job:'1'}};
  await assert.rejects(single(missing,async url=>Object.defineProperty(new Response(null,{status:503}),'url',{value:url}),'FG3','201',100));
});

test('FG1–3 y watch consultan develop antes de OIDC, sin repetir ni compartir el token',async()=>{
  const {spawnSync}=await import('node:child_process');
  const script='scripts/certificacion/acciones/trigger.mjs',sha='a'.repeat(40);
  const env={GITHUB_ACTIONS:'true',GITHUB_REPOSITORY:repo,GITHUB_REPOSITORY_ID:repoId,
    GITHUB_REPOSITORY_OWNER_ID:ownerId,GITHUB_RUN_ATTEMPT:'1',GITHUB_REF:'refs/heads/develop',
    GITHUB_REF_PROTECTED:'true',GITHUB_EVENT_NAME:'workflow_dispatch',GITHUB_RUN_ID:'17',
    GITHUB_SHA:sha,GITHUB_WORKFLOW_SHA:sha,FG_CHECKOUT:sha,FG_BRANCH_TOKEN:'synthetic-branch',
    ACTIONS_ID_TOKEN_REQUEST_URL:'https://lab.actions.githubusercontent.com/id',
    ACTIONS_ID_TOKEN_REQUEST_TOKEN:'synthetic-identity',GITHUB_STEP_SUMMARY:'/dev/null'};
  async function fixture(){
    const e=process.env,station=process.argv[2],fault=e.FAULT,main=fault==='main';
    let heads=0,posts=0;
    const expect=v=>{if(!v)process.exit(9);};
    globalThis.fetch=async(url,o)=>{
      const u=new URL(url);
      expect(o.redirect==='error'&&o.signal&&o.credentials==='omit');
      if(u.hostname==='api.github.com'){
        console.log('BRANCH');
        expect(url==='https://api.github.com/repos/romelhc95/studiamatch/branches/develop'&&
          o.headers.Authorization==='Bearer synthetic-branch'&&!o.body&&!o.method);
        heads++;
        if(fault==='timeout')throw new DOMException(e.FG_BRANCH_TOKEN,'TimeoutError');
        if(fault==='403')return new Response(e.FG_BRANCH_TOKEN,{status:403});
        if(fault==='invalid')return new Response('{');
        return Response.json({name:fault==='name'?'main':'develop',protected:fault!=='open',
          commit:{sha:heads===2&&fault.startsWith('drift')?'b'.repeat(40):e.GITHUB_SHA},
          extra:fault==='size'?'x'.repeat(131072):''});
      }
      expect(!JSON.stringify([url,o]).includes('synthetic-branch'));
      const n=posts===0?'1':fault==='drift-step'?'2':'watch';
      if(u.hostname==='lab.actions.githubusercontent.com'){
        console.log('OIDC');
        expect(o.headers.Authorization==='Bearer synthetic-identity'&&
          u.searchParams.get('audience')==='urn:studiamatch:flows:'+(main?'main':'develop:v2')+':'+station+':'+n);
        return Response.json({value:'synthetic.jwt.test'});
      }
      console.log('POST');
      expect(url==='https://flujos'+(main?'':'-cert')+'.studiamatch.com/'+station+'/'+n&&
        o.method==='POST'&&!o.body&&o.headers.Authorization==='Bearer synthetic.jwt.test');
      posts++;
      if(fault==='lost')throw Error(e.FG_BRANCH_TOKEN);
      return Response.json({state:posts>1?'closed':fault==='drift-step'?'recorded':'joined',wait:0});
    };
    await import('./scripts/certificacion/acciones/trigger.mjs');
  }
  for(const station of ['FG1','FG2','FG3']){
    const yaml=readFileSync('.github/workflows/'+station.toLowerCase()+'.yml','utf8');
    assert.equal(yaml.match(/github\.token/g)?.length,1);
    assert.ok(yaml.includes("github.ref == 'refs/heads/develop' && github.token || ''"));
    assert.match(yaml,/persist-credentials: false[\s\S]+FG_CHECKOUT: \$\{\{ steps.source.outputs.commit \}\}/);
    for(const fault of station==='FG1'?['','403','invalid','timeout','size','name','open','checkout','workflow','drift','drift-step','lost','main']:['']){
      const result=spawnSync(process.execPath,['--input-type=module','-e','('+fixture.toString()+')()',script,station],
        {encoding:'utf8',timeout:8000,env:{...env,FAULT:fault,...fault==='checkout'&&{FG_CHECKOUT:''},
          ...fault==='workflow'&&{GITHUB_WORKFLOW_SHA:''},...fault==='main'&&{GITHUB_REF:'refs/heads/main',FG_BRANCH_TOKEN:''}}});
      assert.equal(result.status,fault&&fault!=='main'?1:0,fault);
      assert.doesNotMatch(result.stdout+result.stderr,/synthetic/);
      const sequence=result.stdout.match(/BRANCH|OIDC|POST/g)??[],step=['BRANCH','OIDC','POST'];
      assert.deepEqual(sequence,!fault?[...step,...step]:fault==='main'?['OIDC','POST','OIDC','POST']:
        fault.startsWith('drift')?[...step,'BRANCH']:fault==='lost'?step:['checkout','workflow'].includes(fault)?[]:['BRANCH'],fault);
    }
  }
});

test('Pasarela develop v2 valida identidad y estación antes del puerto privado sin GET anónimo',async()=>{
  const req=createRequire(new URL('../../scripts/certificacion/acciones/package.json',import.meta.url));
  const {SignJWT,createLocalJWKSet,exportJWK}=await import(pathToFileURL(req.resolve('jose')));
  const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
  const keys=createLocalJWKSet({keys:[{...await exportJWK(publicKey),kid:'lab',alg:'RS256'}]});
  const ref='refs/heads/develop',sha='a'.repeat(40),iat=Math.floor(Date.now()/1000);
  for(const station of ['FG1','FG2','FG3'])for(const n of ['1','watch']){
    const path=repo+'/.github/workflows/'+station.toLowerCase()+'.yml@'+ref;
    const aud='urn:studiamatch:flows:develop:v2:'+station+':'+n;
    for(const change of [{},{aud:aud.replace(':v2','')},{aud:aud.replace('develop:v2','main')},
      {aud:aud.replace(station,station==='FG1'?'FG2':'FG1')},{aud:aud+':2'},{workflow_ref:path.replace(/fg\d/,'flujos')},
      {job_workflow_ref:'otro'},{sha:'b'.repeat(40)},{workflow_sha:'b'.repeat(40)},{run_attempt:'2'}]){
      const jwt=await new SignJWT({ref,sha,ref_type:'branch',workflow_ref:path,job_workflow_ref:path,
        workflow_sha:sha,job_workflow_sha:sha,repository:repo,repository_id:repoId,repository_owner_id:ownerId,
        repository_owner:'romelhc95',event_name:'workflow_dispatch',repository_visibility:'public',
        runner_environment:'github-hosted',run_id:'15',run_attempt:'1',actor_id:'4',aud,
        iss:'https://token.actions.githubusercontent.com',sub:'repo:romelhc95@'+ownerId+'/studiamatch@'+repoId+':ref:'+ref,
        iat,nbf:iat,exp:iat+100,jti:'ensayo',...change}).setProtectedHeader({kid:'lab',alg:'RS256'}).sign(privateKey);
      let reads=0,ports=0;
      // Detectar entrada al cliente privado y detenerse antes de cualquier llamada de BD.
      const env={BRANCH:'develop',COMMIT:sha,get CERT_HTTPS_KEY(){ports++;throw Error();}};
      await handle(new Request('https://flujos-cert.studiamatch.com/'+station+'/'+n,
        {method:'POST',headers:{authorization:'Bearer '+jwt}}),env,keys,async()=>{reads++;throw Error();});
      assert.equal(reads,0);
      assert.equal(ports,Object.keys(change).length?0:1);
    }
  }
});

test('019 solo certificación añade prueba del documento y conserva cambios fuera de los campos',async()=>{
  const {single}=await import('../../scripts/certificacion/acciones/dispatch.mjs');
  const {project}=await import('../../scripts/certificacion/services/https.mjs');
  const origin='https://curso.invalid',url=origin+'/datos';
  const json=JSON.stringify({'@type':'Course',url,about:'Datos',name:'Prueba',startDate:'2099-01-01',courseMode:'Virtual',timeRequired:'4 horas'});
  const rule={url,institution:'i',slug:'datos',edition:'1',topic:'Datos',category_name:'Datos',zone:'America/Lima',authority:'Prueba'};
  const body='<!doctype html><html>\n<script type="application/ld+json">'+json+'</script></html>';
  async function read(target,html){
    let result;
    await single({project:target,step(op,args){
      if(op==='take')return {job:'uno',url,origin,spacing:2,profile:{institution_id:'i'},rule};
      result=args.data;
      return {job:'uno',state:'recorded'};
    }},async()=>Object.defineProperty(new Response(html),'url',{value:url}),'FG3','1',1);
    return result;
  }
  const first=await read(project,body);
  assert.match(first.document,/^v1:[0-9a-f]{64}$/);
  for(const content of [body+'\n',body.replace('\n','\r\n').replace('doctype','DOCTYPE')]){
    const next=await read(project,content);
    assert.notEqual(next.hash,first.hash);
    assert.equal(next.document,first.document);
  }
  const changed=await read(project,body.replace('</html>','Inscripción cerrada</html>'));
  assert.deepEqual(changed.fields,first.fields);
  assert.notEqual(changed.document,first.document);
  assert.equal(changed.terms,first.terms); // texto sin atribución comercial
  const script=async value=>read(project,body.replace('</html>','<script>'+value+'</script></html>'));
  const noise=await script('self.__next_f.push([1,"contador:2"])');
  assert.equal(noise.terms,first.terms);
  assert.notEqual(noise.document,first.document);
  const {commercialProof}=await import('../../scripts/certificacion/acciones/routine.mjs');
  // Node sin HTMLRewriter no atribuye scripts de páginas. El parser real se prueba en workerd.
  assert.equal((await script('window.course={"price":100}')).terms,undefined);
  const fragment=value=>({terms:commercialProof('<script>'+value+'</script>',url)??undefined});
  const original=await fragment('window.course={"price":100,"enrollmentOpen":true}');
  assert.match(original.terms,/^t2:/);
  assert.equal((await fragment('window.course={"enrollmentOpen":true,"price":100}')).terms,original.terms);
  const offers=async (a,b)=> (await fragment('window.course='+JSON.stringify({offers:[{sku:'A',price:a},{sku:'B',price:b}]}))).terms;
  assert.notEqual(await offers(10,20),await offers(20,10));
  assert.equal((await fragment('window.ads={"price":999}')).terms,undefined);
  assert.equal((await fragment('window.course={"price":5,"price":10}')).terms,undefined);
  assert.equal((await fragment('window.course={"url":"https://otro.invalid","price":5}')).terms,undefined);
  for(const payload of ['{"price":110,"enrollmentOpen":true}','{"price":100,"enrollmentOpen":false}']){
    const update=await fragment('window.course='+payload);
    assert.match(update.terms,/^t2:/);
    assert.notEqual(update.terms,original.terms);
  }
  const {document,terms,...legacy}=first;
  assert.deepEqual(await read('otro',body),legacy);
});

test('019 · Flight conserva referencias, orden, multiplicidad y valores',async()=>{
  const {models}=await import('../../scripts/certificacion/acciones/flight.mjs');
  const {commercialProof}=await import('../../scripts/certificacion/acciones/routine.mjs');
  const proofFor=(price,order=false)=>commercialProof('',null,JSON.stringify(['',models(
    '0:["$","main",null,'+(order?'{"more":"$2","detail":"$1"}':'{"detail":"$1","more":"$2"}')+']\n'+
    '1:{"price":"$L3","enrollmentOpen":true}\n2:"extra"\n3:"$4"\n4:'+price+'\n')]));
  assert.match(proofFor(100),/^t2:/);
  assert.equal(proofFor(100),proofFor(100,true));
  assert.notEqual(proofFor(100),proofFor(200));
  assert.equal(proofFor('{}'),null);
  const sample=id=>'0:{"course":"$L'+id+'","more":"$'+id+'"}\n'+id+':["$b","$b"]\nb:{"price":800,"status":"open"}\n';
  const s=sample('a'),proof=models(s);
  assert.ok(proof);
  assert.deepEqual(models(sample('17')),proof);
  assert.deepEqual(models(s.split('\n').slice(0,3).reverse().join('\n')+'\n'),proof);
  const alias=(a,b,x)=>models('0:{"x":"$1","y":"$'+a+'","z":"$'+b+'"}\n1:"$'+x+'"\n'+a+':{"price":10}\n'+b+':{"price":20}\n');
  assert.notDeepEqual(alias(2,3,2),alias(3,2,2));
  assert.deepEqual(alias(2,3,2),alias(3,2,3));
  assert.throws(()=>models('0:"$1"\n1:"$0"\n'));
  assert.notDeepEqual(models('0:["$1","$2"]\n1:1\n2:2\n'),models('0:["$2","$1"]\n1:1\n2:2\n'));
  for(const variant of [s.replace('800','801'),s.replace('open','closed'),s.replace('"$b",',''),
    s.replace('$La','$a'),s.replace('$a','$b')])
    assert.notDeepEqual(models(variant),proof);
  for(const variant of [s.replace('b:{','b:I{'),s+'a:1\n',s+'d:1\n',s.slice(0,-1),'x'.repeat(262145)])
    assert.equal(models(variant),null);
  for(const variant of [s.replaceAll('$b','$c'),s.replace('800','800,"price":800'),s.replace('$a','$@a')])
    assert.throws(()=>models(variant));
});
