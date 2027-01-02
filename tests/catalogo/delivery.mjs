import {gap51} from '../../scripts/certificacion/acciones/recovery.mjs';
import {publisher} from '../../scripts/certificacion/acciones/journal.mjs';
import {manual} from '../../scripts/certificacion/acciones/regenerate.mjs';
// Módulos compilados reales. Solo se sustituyen la infraestructura,
// las respuestas de proveedor y la huella de la clave de ensayo.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {certificationTarget as target} from '../../admin/cloudflare/targets.mjs';
import {digest,groups,script,settings} from '../../scripts/certificacion/acciones/delivery.mjs';
import {descriptor} from '../../scripts/certificacion/acciones/release-config.mjs';
import {repo,repoId} from '../../scripts/certificacion/acciones/contrato.mjs';
const [dist,pack]=process.argv.slice(2);
const key='publicable-de-ensayo',pin=await digest(key);
const stub='data:text/javascript,export class RpcTarget{};export class WorkerEntrypoint{constructor(ctx,env){this.ctx=ctx;this.env=env}};export class DurableObject extends WorkerEntrypoint{}';
async function load(name){
  const code=readFileSync(join(dist,name+'.mjs'),'utf8').replaceAll('cloudflare:workers',stub).replaceAll(target.keyPin,pin);
  const m=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
  assert.equal(m.default,m.Delivery??m.Release??m.Stage??m.Activate);
  return m;
}
const {Release,ReleaseLedger}=await load('release');
const implementations={stage:(await load('stage')).Stage,activate:(await load('activate')).Activate};
for(const act of ['stage','activate']){
  assert.deepEqual(Object.getOwnPropertyNames(implementations[act].prototype),['constructor',act]);
}
for(const k of Object.keys(groups)){
  const {Delivery}=await load('delivery-'+k);
  assert.equal(typeof Delivery.prototype.fetch,'undefined');
  for(const op of ['stage','activate','publish'])assert.equal(typeof Delivery.prototype[op],'undefined');
  implementations[k]=Delivery;
}
import {base45,merge45,base48,merge48,tip48,tree48} from '../../scripts/certificacion/acciones/recovery.mjs';
const sha='a'.repeat(40),tree='b'.repeat(40),before=base45,account='d'.repeat(32),id=()=>crypto.randomUUID();
const plan={sha,tree,before,account,target:'certification',modules:{},schema:{count:21,version:'20270101190021',
  inventory:'b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea',project:await digest(target.project),observation:await digest('prueba')}};
const txt=(name,text)=>({type:'plain_text',name,text}),secret=name=>({name,type:'secret_text'});
const service=(name,service)=>({name,type:'service',service,environment:'production'});
const versions={},names=Object.values(groups).flat();
for(const name of names){
  const module=name+'.mjs',flow=groups.flows.includes(name);
  const bytes=readFileSync(join(flow?dist:pack,module));
  assert.ok(bytes.length>500);
  const bindings=name==='admin'?[service('CERT_PANEL',script('panel')),service('CERT_ENROL',script('enrol')),
    service('ADMIN_QUOTA','studiamatch-admin-quota-certificacion'),txt('CERT_PANEL_VERSION','20261229032727'),
    txt('SUPABASE_FREE_URL','https://'+target.project+'.supabase.co'),txt('SUPABASE_FREE_PUBLISHABLE_KEY_SHA256',pin),
    {name:'ADMIN_SESSIONS',type:'durable_object_namespace',class_name:'AdminSession',namespace_id:id().replaceAll('-','')},
    service('CERT_CUSTODY','custody-lab'),txt('CERT_INVITE_TTL','3600'),
    txt('ADMIN_CERTIFICATION_ENABLED','true'),txt('ADMIN_CERTIFICATION_ORIGIN',target.origin),
    txt('ADMIN_MATERIAL_SHA256','f'.repeat(64)),txt('ADMIN_RPC_SIGNING_KEY_ID','lab'),
    txt('ADMIN_RPC_SIGNING_VALID_UNTIL','2030-01-01'),txt('SUPABASE_FREE_PUBLISHABLE_KEY',key),
    ...['ADMIN_RPC_SIGNING_SECRET','ADMIN_SESSION_SECRET','ADMIN_QUOTA_SECRET'].map(secret)]:
    name==='public-source'?[txt('PERMITTED_URLS','[]')]:
    [txt('CERT_SERVICE',flow?'routine':name),txt('CERT_VERSION','20261229032727'),secret('CERT_HTTPS_KEY'),
    txt('CERT_DB_WITNESS','f'.repeat(64)),txt('CERT_AUTH_PUBLICABLE',key)];
  if(flow&&name!=='public-source')bindings.push(txt('BRANCH','develop'),txt('PUBLIC_ORIGINS','[]'),service('PUBLIC_SOURCE',script('public-source')));
  if(flow&&name!=='public-source')bindings.push({...service('CERT_ENGINE',script('custody')),entrypoint:'Engine'});
  if(name==='routine-gateway')bindings.push(txt('COMMIT',sha));
  const v=versions[name]={id:id(),worker_id:id().replaceAll('-',''),main_module:module,compatibility_date:'2026-10-19',compatibility_flags:['nodejs_compat','fetch_redirect_error'],
    bindings,modules:[{name:module,content_type:'application/javascript+module',content_base64:bytes.toString('base64')}]};
  if(name==='admin'){
    assert.equal(bindings.length,18);
    v.migration_tag='admin-sessions-v1';
  }
  plan.modules[name]={worker:v.worker_id,version:v.id,previous:id(),settings:await digest(settings(v)),sha256:await digest(bytes)};
}
const repository={id:Number(repoId),full_name:repo},base='https://api.github.com/repos/'+repo+'/';
const run={id:27,repository,head_repository:repository,path:'.github/workflows/catalogo.yml',
  head_branch:'develop',status:'completed',conclusion:'success',event:'push',head_sha:sha};
const pr={number:45,merged:true,merge_commit_sha:sha,merged_at:'2026-01-02',base:{repo:repository,ref:'develop'},
  head:{sha},user:{id:1},changed_files:3};
const gh={
  'actions/workflows/catalogo.yml/runs?event=push&status=success&per_page=1&branch=develop':{workflow_runs:[run]},
  'actions/runs/27':run,'branches/develop':{protected:true,name:'develop',commit:{sha}},
  ['commits/'+sha+'/pulls?per_page=100']:[pr],'pulls/45':pr,
  'pulls/45/reviews?per_page=100':[{state:'APPROVED',user:{id:2},author_association:'MEMBER',commit_id:sha,submitted_at:'2026-01-01'}],
  ['git/commits/'+sha]:{sha,tree:{sha:tree},parents:[{sha:before}]},
  'pulls/45/files?per_page=100':['db/free-nueva.mjs','web/src/b.ts','admin/a.ts'].map(filename=>({filename}))
};
import {generateKeyPairSync,sign,createHmac} from 'node:crypto';
import {installation} from '../../scripts/certificacion/acciones/delivery-prepare.mjs';
import {policyPin} from '../../scripts/certificacion/acciones/cut-stage.mjs';
import {ownerId} from '../../scripts/certificacion/acciones/contrato.mjs';
const issuer='https://token.actions.githubusercontent.com',workflow='.github/workflows/entrega-cert.yml';
const pipeline=readFileSync(workflow),pipelinePin=await digest(pipeline);
assert.match(pipeline.toString(),/workflow_dispatch:\n  push:\n    branches: \[develop\]/);
assert.doesNotMatch(pipeline.toString(),/inputs:|schedule:|secrets\.|refs\/heads\/main/);
assert.ok(pipeline.toString().includes('  deposit:\n    name: deposit-${{ needs.build.outputs.hash }}\n    needs: build'));
const {privateKey:appKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const encode=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const credential=crypto.randomUUID().replaceAll('-','').repeat(2);
const artifacts={};
for(const n of names)artifacts[n]={data:versions[n].modules[0].content_base64,sha256:plan.modules[n].sha256};
const packet=(run,sha,tree,before)=>JSON.stringify({run,sha,tree,before,modules:artifacts});
const incidentSha='6bfc11f9fe5cf3c9854e5714272dd1986b9a63bc',incidentTree='2c9fd25a1926bf337fabf1a449b5c6473ef25a90';
const legacy=[base48,merge48,tree48,tip48];
for(const fault of ['stageRetry','stageMissing','stageLost','stageRecover','stageDrift','stageUncertain','post53','post42953','uncertain53','limit53','late53','quota53','plain53','head53','lost53','legacy53','gap51','cut50Seal','cut50SealHead','cut50SealDrift','cut50SealTwice','cut50SealTx','cut50','cut50Drift','cut50Lost','cut50Review','resumeTwice','resumeForbidden','resumePreflight','resume403','resume429','resume503','resumeDrift','resumeLost','resumeReview','DATABASE','SERVICES','FLOWS','ADMIN','sql','stale017','stale018','stale019','stale020','artifact','destination','wrongWorker','deploymentId','versionId','binding','cross','lost','upload','ci','provenance','flags','crossStage','crossActivate','otherGroup','badChannel','duplicateKey','replay','reuseMac','panelLate','dbLate','docsLate','readLate',
  'missingBase','wrongBase','candidateTag','candidateNamespace','candidateLink','preflightTag',
  'lostAdminLate','missingLate','tagLate','namespaceLate','linkLate','manual','gap48','lostDeposit','ok']){
  const staged=fault.startsWith('stage');
  let missing=0,candidate,duplicate=false,created;
  const deployment=id();
  const uncertain=fault==='uncertain53',late=uncertain||fault==='late53';
  const blocked=fault.endsWith('53');
  const modern=fault==='gap51';
  const [base48,merge48,tree48,tip48]=modern?[gap51.base,gap51.merge,gap51.tree,gap51.tip]:legacy;
  const incident=fault.startsWith('cut50'),seal=fault.startsWith('cut50Seal');
  const gap=modern||incident||fault.startsWith('resume')||['gap48','manual'].includes(fault),before=late?'22cf3f0177edb3baf8f15922968512f195ae8643':blocked?'645d08cc40be2e987e74387beb82fe95dcc64f4a':incident?'b94adbfde7cd99354dfc07f8d6d7bc0f09d23df0':gap?base48:base45;
  const active={},known={},workers={},policies={},gateway='routine-gateway';
  for(const name of names){
    const v=structuredClone(versions[name]);
    if(name===gateway)v.bindings.find(b=>b.name==='COMMIT').text=before;
    // Primer merge mixto. Solo existen las seis versiones anteriores.
    if(!staged&&(uncertain?name===gateway:blocked?[gateway,'admin'].includes(name):!gap||name===gateway))v.modules[0].content_base64=Buffer.alloc(720).toString('base64');
    if(fault==='flags'&&name==='public-source')v.compatibility_flags.pop();
    workers[name]=v.worker_id;policies[name]=await policyPin(name,v);
    active[name]=v.id;known[v.id]=v;
  }
  if(fault==='ok'){
    for(const panel of [id(),workers.site,'1'.repeat(31),'A'.repeat(32),'1'.repeat(33),[workers.panel]])
      assert.throws(()=>installation({account,workers:{...workers,panel},policies}));
  }
  const storage=new Map(),writes=[],loads=[],env=descriptor('develop',before,pipelinePin).vars;
  if(gap||blocked){
    const CUT=JSON.stringify({sha:before}),cut=await digest(CUT);
    storage.set('head',before);
    storage.set('checked',cut);
    storage.set('profile',{CUT,CUT_SHA256:cut});
    storage.set('ready',{sha:before,target:'certification',tree:modern?gap51.baseTree:incident?'43b1f70c3a738d21048964e04cbfbebc666cee64':'4075d849200cdf6c5b8979c68331ea43d454cb56',cut});
  }
  if(staged){
    const modules={};
    for(const n of names){
      const v=known[active[n]];
      modules[n]={worker:v.worker_id,previous:id(),version:v.id,sha256:artifacts[n].sha256,settings:await digest(settings(v))};
    }
    const CUT=JSON.stringify({...plan,sha:before,before:'9'.repeat(40),modules}),cut=await digest(CUT);
    storage.set('profile',{CUT,CUT_SHA256:cut});storage.set('checked',cut);
    storage.set('ready',{sha:before,tree,target:'certification',cut,parts:['flows']});
    storage.set('head',before);
  }
  storage.put=storage.set;storage.transaction=fn=>fn(storage);
  const token='ghs_'+id().replaceAll('-','');
  Object.assign(env,{READ_APP_ID:'123',READ_INSTALLATION_ID:'987',
    READ_PKCS8:appKey.export({type:'pkcs8',format:'pem'})});
  let ledger=new ReleaseLedger({storage},env);
  env.LEDGER={getByName:n=>{assert.equal(n,'delivery');return ledger;}};
  let generation=1;
  const editors=[],audit=[];
  // El proveedor concede ambos POST a cada Editor del grupo.
  // El banco comprueba aparte qué identidad hizo cada operación.
  function authorize(k,o,op){
    const token=o.headers.Authorization;
    if(o.method==='GET'&&token==='Bearer read-'+k)return;
    const role=['stage','activate'].find(act=>token==='Bearer '+act+'-'+k+'-'+generation);
    assert.ok(role);
    if(o.method==='POST')audit.push({role,op});
    else assert.equal(o.method,'GET');
  }
  for(const {name,vars,compatibility_flags} of installation({workers,account,policies})){
    assert.ok(compatibility_flags.includes('fetch_redirect_error'));
    const k=vars.COMPONENT;
    const binding=descriptor('develop',before,pipelinePin).services.find(s=>s.service===name).binding;
    if(vars.ACT){
      const CHANNEL=env['CHANNEL_'+binding]=await digest(id());
      const options={...vars,CHANNEL,EDITOR:vars.ACT+'-'+k+'-'+generation};
      const worker=new implementations[vars.ACT]({},options);
      editors.push(options);
      env[binding]=worker;
      continue;
    }
    if(fault===k.toUpperCase())continue;
    if(fault==='cross'&&k==='admin')vars.ACCOUNT='9'.repeat(32);
    env[k.toUpperCase()]=new implementations[k]({}, {...vars,...k==='database'?{CERT_AUTH_PUBLICABLE:key,RELEASE_KEY:credential,
      RELEASE_WITNESS:'3'.repeat(64)}:{CF_READ_TOKEN:'read-'+k}});
  }
  assert.equal(editors.length,6);
  if(fault==='badChannel')editors[0].CHANNEL=await digest(id());
  if(fault==='duplicateKey')env.CHANNEL_STAGE_ADMIN=env.CHANNEL_STAGE_FLOWS;
  if(fault==='ok'){
    const fake={take:async()=>({body:'{}',mac:'0'.repeat(64)})};
    await assert.rejects(env.ACTIVATE_ADMIN.activate(fake));
    await assert.rejects(env.STAGE_SERVICES.stage(fake));
  }
  if(fault==='crossStage'||fault==='otherGroup'||fault==='replay'||fault==='reuseMac'){
    const stage=env.STAGE_SERVICES;
    env.STAGE_SERVICES={async stage(ticket){
      if(fault==='crossStage')return env.ACTIVATE_SERVICES.activate(ticket);
      if(fault==='otherGroup')return env.STAGE_FLOWS.stage(ticket);
      if(fault==='reuseMac'){
        let answer;
        await stage.stage({take:async(...args)=>answer=await ticket.take(...args)});
        return stage.stage({take:async()=>answer});
      }
      await stage.stage(ticket);
      return stage.stage(ticket);
    }};
  }
  if(fault==='crossActivate')env.ACTIVATE_SERVICES={activate:ticket=>env.STAGE_SERVICES.stage(ticket)};
  const release=new Release({},env);
  let alarm=false,peak=0,rejected=0,stale;
  const clock=Date.now;
  let faultOnce=false;
  storage.getAlarm=()=>alarm?1:null;
  storage.setAlarm=()=>{alarm=true;};
  const fire=async()=>{
    let start=requests;
    await release.scheduled({cron:'*/3 * * * *',noRetry(){}});
    if(staged||fault==='ok')console.log('Fase inventario',requests-start);
    peak=Math.max(peak,requests-start);
    while(alarm){
      start=requests;alarm=false;
      const phase=storage.get('phase');
      // Reproducir fases ya consumidas en la versión anterior, sin efectos.
      if((fault.startsWith('resume')&&phase==='promote'&&!storage.has('recovery:'+sha))||
        (incident&&phase==='promote'&&!storage.has('recovery:'+incidentSha))||
        (incident&&phase==='continue'&&!env.CONTINUE_SHA)){
        storage.delete('phase');storage.set('loading',phase);continue;
      }
      if(seal&&phase==='seal'){
        // Alarma final ya consumida en v12.
        storage.delete('phase');storage.set('loading','seal');continue;
      }
      if(seal&&['confirm','close'].includes(phase)){
        const waiting=storage.get('final-wait:'+storage.get('staging').sha);
        if(waiting){
          await ledger.alarm({retryCount:0});assert.equal(storage.get('phase'),phase);
          Date.now=()=>waiting+1;
        }
        if(phase==='confirm'&&((fault==='cut50Seal'&&!waiting)||fault==='cut50SealTwice'))temporary=429;
        if(phase==='close'&&!waiting)temporary='timeout';
      }
      if(fault.startsWith('post')&&phase==='continue'&&!storage.has('round:'+first)){
        ledger=new ReleaseLedger({storage},env);denyIssue=true;
      }
      if(fault==='limit53'&&phase==='continue')temporary=403;
      if(fault==='plain53'&&generation===1&&phase==='continue'&&!storage.has('round:'+first))temporary=403;
      if(late&&generation===1&&phase==='continue'&&!storage.has('round:'+first)){
        const stamp=Date.now()+5000;Date.now=()=>stamp;temporary=403;
      }
      if(blocked&&generation===1&&phase==='promote')temporary=403;
      if(fault==='cut50'&&phase==='continue'&&!faultOnce){temporary='timeout';faultOnce=true;}
      if(fault==='cut50'&&phase==='promote'&&generation===2&&!storage.has('normal-wait:'+'4'.repeat(40)))temporary='timeout';
      if(incident&&['verify','preflight'].includes(phase)){
        const waiting=storage.get((phase==='verify'?'deferred:':'normal-wait:')+storage.get('staging').sha);
        if(waiting&&waiting>Date.now()){
          await ledger.alarm({retryCount:0});assert.equal(storage.get('phase'),phase);
          Date.now=()=>waiting+1;
        }
      }
      if(stale&&phase==='continue'){
        await assert.rejects(stale.reserve({component:'flows',target:'certification',sha,tree,before}));
        assert.equal(storage.has('pending'),false);stale=null;
      }
      if(phase==='continue'&&['resume403','resume503','resume429','resumeForbidden','resumeTwice'].includes(fault)&&
        rejected++<(fault==='resumeTwice'?2:1))temporary=fault==='resume503'?503:['resume403','resumeForbidden'].includes(fault)?403:429;
      if(phase==='verify'&&storage.has('deferred:'+sha)){
        await ledger.alarm({retryCount:0});
        assert.equal(storage.get('phase'),'verify');
        Date.now=()=>storage.get('deferred:'+sha)+1;
      }
      await ledger.alarm({retryCount:0});
      temporary=0;
      if(staged||fault==='ok')console.log('Fase',phase,requests-start);
      peak=Math.max(peak,requests-start);
    }
  };
  let denyIssue=false,issued=0;
  let github,requests=0,temporary=0,reads=0;
  globalThis.fetch=async(url,o)=>{
    requests++;
    if(url==='https://api.github.com/app/installations/987/access_tokens'){
      assert.equal(o.method,'POST');
      assert.equal(o.redirect,'error');
      const {permissions,repository_ids}=JSON.parse(o.body);
      assert.deepEqual(repository_ids,[Number(repoId)]);
      assert.deepEqual(permissions,{actions:'read',contents:'read',pull_requests:'read'});
      issued++;
      if(denyIssue)return new Response(null,{status:fault==='post42953'?429:403,headers:{'retry-after':'300','x-ratelimit-remaining':'0'}});
      return Response.json({token,permissions,repository_selection:'selected',repositories:[repository],
        expires_at:new Date(Date.now()+3600000)},{status:201});
    }
    if(String(url)===issuer+'/.well-known/jwks')return Response.json({keys:[{...publicKey.export({format:'jwk'}),kid:'local',alg:'RS256'}]});
    const reply=(data,headers)=>Object.defineProperty(Response.json(data,{headers}),'url',{value:url});
    if(url.startsWith(base)){
      assert.ok(!url.includes('/artifacts'));
      reads++;
      if(fault==='ok'&&writes.length===7&&storage.get('loading')==='close'&&!env.FINAL_ONLY)
        return new Response(null,{status:403,headers:{'x-ratelimit-remaining':'0','retry-after':'300'}});
      if(temporary==='timeout'){
        return new Promise((_,reject)=>{
          const keep=setTimeout(()=>reject(Error('Faltó el timeout')),8000);
          o.signal.addEventListener('abort',()=>{clearTimeout(keep);reject(o.signal.reason);});
        });
      }
      if(temporary&&(url.endsWith('branches/develop')||late&&storage.get('loading')==='continue'&&url.endsWith('actions/runs/53012286738')))return new Response(null,{status:temporary,headers:fault==='quota53'?{'x-ratelimit-remaining':'0','x-ratelimit-reset':String(Math.floor(Date.now()/1000)+3600)}:fault==='resume403'?{'x-ratelimit-remaining':'0'}:{}});
      if(seal&&env.SEAL_SHA&&url.endsWith('branches/develop')&&fault==='cut50SealTx'&&!faultOnce){
        faultOnce=true;
        const tx=storage.transaction;
        storage.transaction=fn=>{storage.transaction=tx;throw Error('transacción fallida');};
      }
      return reply(github[url.slice(base.length)]);
    }
    if(url==='https://'+target.project+'.supabase.co/rest/v1/rpc/sm_release'){
      const {body,signature}=JSON.parse(o.body),value=JSON.parse(body);
      assert.equal(signature,createHmac('sha256',Buffer.from(credential,'hex')).update('sm-https-008-v1\n'+body).digest('hex'));
      assert.equal(value.op,'ready');assert.equal(value.scope,'release');
      if(fault==='readLate'&&writes.length===6)throw Error('lectura incierta');
      return reply({version:fault==='stale020'?'20270101030020':fault==='stale019'?'20270101020019':fault==='stale018'?'20270101010018':fault==='stale017'?'20261231010017':plan.schema.version,nonce:value.nonce,inventory:fault==='stale018'?'45714305b60fb707441b4b52b1388ad51474e6b6066391d562f9992c13511a31':fault==='stale017'?'c57bbd548a38f4d5ed29fd103b2f198416517e0fd9fa25541763f61bd109d402':fault==='sql'||(fault==='dbLate'&&writes.length===6)?null:plan.schema.inventory});
    }
    if(url==='https://'+target.project+'.supabase.co/rest/v1/studiamatch_esquema_certificacion?select=version&limit=2'){
      assert.equal(o.method,'GET');assert.equal(o.headers.apikey,key);
      return reply([{version:plan.schema.version}],{'content-range':'0-0/1'});
    }
    const root='https://api.cloudflare.com/client/v4/accounts/'+account+'/workers/';
    assert.ok(url.startsWith(root));
    const path=url.slice(root.length),ok=result=>reply({result,errors:[],success:true});
    for(const [k,list] of Object.entries(groups))for(const name of list){
      const worker=workers[name],detail='workers/'+worker;
      if(path===detail||path.startsWith(detail+'/')||path==='scripts/'+script(name)+'/deployments')
        authorize(k,o,path===detail+'/versions?deploy=false'?'stage':'activate');
      if(fault==='resumePreflight'&&storage.get('loading')==='preflight'&&!storage.has('recovery:'+sha)&&path===detail&&name==='panel')return new Response(null,{status:503});
      if(path===detail)return ok({id:worker,name:fault==='destination'&&name==='admin'?'otro':script(name),subdomain:{previews_enabled:false}});
      if(staged&&name===gateway&&path==='scripts/'+script(name)+'/versions?page=1&per_page=100'){
        assert.equal(o.method,'GET');assert.equal(o.headers.Authorization,'Bearer read-flows');
        const items=[...Array.from({length:16},(_,i)=>({number:i+1,id:versions.panel.id.slice(0,-2)+String(i).padStart(2,'0')})),
          {number:17,id:active[name]},{number:18,id:candidate,metadata:{created_on:created}}];
        if(duplicate)items.push({number:19,id:id()});
        return reply({result:{items},errors:null,success:true,result_info:{page:1,per_page:100,count:items.length,total_count:items.length}});
      }
      if(path.startsWith(detail+'/versions/')){
        const v=known[path.split('/')[3].split('?')[0]];
        if(staged&&name===gateway&&loads.length<=1){
          if(v.id===candidate&&o.headers.Authorization==='Bearer stage-flows-1'){
            if(++missing===1||fault!=='stageRetry')return Object.defineProperty(new Response(null,{status:404}),'url',{value:url});
          }
          return ok({...v,number:v.id===candidate?18:17});
        }
        if(name==='admin'){
          if(fault==='missingBase'&&v.id===versions.admin.id){const copy={...v};delete copy.migration_tag;return ok(copy);}
          if(fault==='wrongBase'&&v.id===versions.admin.id)return ok({...v,migration_tag:'other'});
          if(v.id!==active.admin){
            if(fault==='candidateTag'||(fault==='preflightTag'&&o.headers.Authorization==='Bearer read-admin'))
              return ok({...v,migration_tag:'other'});
            if(fault==='candidateNamespace'||fault==='candidateLink'){
              const copy=structuredClone(v);
              if(fault==='candidateNamespace')copy.bindings.find(b=>b.name==='ADMIN_SESSIONS').namespace_id='b'.repeat(32);
              else copy.bindings.find(b=>b.name==='CERT_PANEL').service='otro';
              return ok(copy);
            }
          }
        }
        if(fault==='artifact'&&name==='dispatch'&&v.id!==active[name])return ok({...v,modules:[{...v.modules[0],content_base64:'YQ=='}]});
        if(fault==='binding'&&name==='admin')return ok({...v,bindings:v.bindings.slice(1)});
        return ok(fault==='wrongWorker'?{...v,worker_id:workers.admin}:v);
      }
      if(path===detail+'/versions?deploy=false'){
        const payload=JSON.parse(o.body),version=id();
        payload.bindings=payload.bindings.map(b=>{
          if(b.type==='service')return {...b,environment:'production'};
          if(b.type==='durable_object_namespace')return known[active[name]].bindings.find(x=>x.name===b.name);
          if(b.type!=='inherit')return b;
          assert.equal(b.version_id,active[name]);return known[b.version_id].bindings.find(x=>x.name===b.name);
        });
        if(name==='admin'){
          assert.equal(Object.hasOwn(payload,'migration_tag'),false);
          assert.deepEqual(payload.bindings,known[active.admin].bindings);
        }
        known[version]={...payload,id:version,worker_id:worker};loads.push(name);
        if(staged){candidate=version;created=new Date(Date.now()).toISOString();}
        if(fault==='stageLost'||fault==='upload')throw Error('sin acuse de carga');
        return ok({id:version});
      }
      if(path==='scripts/'+script(name)+'/deployments'){
        if(o.method==='GET')return ok({deployments:[{id:fault==='deploymentId'?worker:deployment,created_on:'2020-01-01T00:00:00Z',versions:[{version_id:fault==='versionId'?worker:active[name],percentage:100}]}]});
        const {versions:[{version_id,percentage}]}=JSON.parse(o.body);
        assert.equal(percentage,100);assert.equal(known[version_id].worker_id,worker);
        writes.push(name);active[name]=version_id;
        if(name==='admin'){
          const live=known[version_id];
          if(fault!=='missingLate')live.migration_tag=fault==='tagLate'?'other':'admin-sessions-v1';
          if(fault==='namespaceLate')live.bindings.find(b=>b.name==='ADMIN_SESSIONS').namespace_id='b'.repeat(32);
          if(fault==='linkLate')live.bindings.find(b=>b.name==='CERT_ENROL').service='otro';
        }
        if((fault==='panelLate'&&writes.length===6)||(fault==='docsLate'&&writes.length===7))active.panel=versions.panel.id;
        if(fault==='stageUncertain'||((uncertain||fault==='lost53')&&name===gateway)||fault==='cut50Lost'||fault==='resumeLost'||fault==='lost'||(fault==='lostAdminLate'&&name==='admin'))throw Error('sin acuse');
        return ok({id:id()});
      }
    }
    assert.fail('Solicitud inesperada');
  };
  const first=late?'d03048a5c515b2dab5832f9082e42d4c14424f3a':blocked?'22cf3f0177edb3baf8f15922968512f195ae8643':sha;
  for(const [i,[head,root,parent]] of [[blocked?first:incident?incidentSha:sha,late?'2a6d7822b92c620e1a6fa81aae8a188a03dcd04a':blocked?'50d2c831ce5ec084c373813e1b437196b7aa3bce':incident?incidentTree:tree,before],['4'.repeat(40),'5'.repeat(40),incident?incidentSha:first]].entries()){
    const regenerate=fault==='manual'&&i===1,event=regenerate?'workflow_dispatch':'push';
    const priorGateway=active[gateway];
    if(i){
      generation++;
      for(const e of editors){
        e.EDITOR=e.ACT+'-'+e.COMPONENT+'-'+generation;
        e.CHANNEL=env['CHANNEL_'+(e.ACT+'_'+e.COMPONENT).toUpperCase()]=await digest(id());
      }
    }
    const bridge=!i&&['ok','lost','panelLate'].includes(fault);
    const run=blocked&&!i?'53012286738':incident&&!i?'52914476092':String(85+i),ci=blocked&&!i?53012286749:incident&&!i?52914475926:27+i,raw=packet(run,head,root,bridge?merge45:gap&&!incident&&!i?merge48:parent),hash=await digest(raw);
    github=JSON.parse(JSON.stringify(gh).replaceAll(sha,head).replaceAll(tree,root).replaceAll(base45,parent));
    github['actions/runs/'+ci]={...github['actions/runs/27'],id:ci,conclusion:fault==='ci'?'failure':'success'};
    github[Object.keys(gh)[0]].workflow_runs[0].id=ci;
    github['actions/runs/'+run]={...github['actions/runs/27'],id:Number(run),run_attempt:1,path:workflow,event,run_number:2};
    const jobs=['build','deposit-'+(fault==='provenance'?'wrong':hash)].map((name,j)=>({
      name,id:Number(run)*10+j,run_id:Number(run),head_sha:head,status:'completed',conclusion:'success'}));
    github['actions/runs/'+run+'/attempts/1/jobs?per_page=100']={total_count:2,jobs};
    if(gap&&!incident&&!i)github['actions/runs/'+run+'/artifacts?per_page=100']={total_count:1,artifacts:[{expired:true}]};
    github['contents/'+workflow+'?ref='+head]={path:workflow,encoding:'base64',content:pipeline.toString('base64')};
    if(staged&&!i){
      const tip='6'.repeat(40);
      github['actions/runs/'+ci].run_attempt=2;
      github['actions/runs/'+ci+'/attempts/2/jobs?per_page=100']={total_count:2,jobs:['catalogo-ci','migraciones-free'].map((name,index)=>({
        id:100+index,name,run_attempt:2,run_id:ci,head_sha:head,status:'completed',conclusion:'success'}))};
      github['git/commits/'+head].parents.push({sha:tip});
      Object.assign(github['pulls/45'],{head:{sha:tip,repo:repository},base:{...pr.base,sha:parent},changed_files:1});
      github['pulls/45/reviews?per_page=100'][0].commit_id=tip;
      github['pulls/45/files?per_page=100']=[{filename:'scripts/certificacion/acciones/release-read.mjs'}];
    }
    if(incident&&!i){
      const tip='e986f1c3fb035cef85b13e58927398c0ea2792d1';
      github['git/commits/'+head].parents=[{sha:parent},{sha:tip}];
      github['commits/'+head+'/pulls?per_page=100'][0].number=50;
      github['pulls/50']={...github['pulls/45'],number:50,base:{...pr.base,sha:parent},head:{sha:tip,repo:repository},changed_files:1};
      github['pulls/50/reviews?per_page=100']=[{...github['pulls/45/reviews?per_page=100'][0],commit_id:tip}];
      github['pulls/50/files?per_page=100']=[{filename:'scripts/certificacion/acciones/reconcile.mjs'}];
      github['actions/runs/'+ci].run_attempt=1;
    }
    if(i){
      const names=fault.startsWith('resume')?['scripts/certificacion/acciones/reconcile.mjs','docs/flujos-016.md','tests/catalogo/delivery.mjs']:['docs/a.md'];
      github['pulls/45'].changed_files=names.length;github['pulls/45/files?per_page=100']=names.map(filename=>({filename}));
    }
    if(bridge){
      const tip='e921a2b6fd125d7e0277b4380a3bc561e822a77a';
      github['actions/runs/52861277938']={...github['actions/runs/27'],id:52861277938,run_attempt:1,head_sha:merge45};
      github['git/commits/'+merge45]={sha:merge45,tree:{sha:'7752c99cdb9cd2b596f19cfddf0b5fffd3790793'},parents:[{sha:before},{sha:tip}]};
      github['git/commits/'+head].parents=[{sha:merge45},{sha:root}];
      github['commits/'+head+'/pulls?per_page=100'][0].number=46;
      github['pulls/46']={...pr,number:46,base:{...pr.base,sha:merge45},head:{sha:root,repo:repository},changed_files:1};
      github['pulls/46/files?per_page=100']=[{filename:workflow}];
      github['pulls/46/reviews?per_page=100']=[{...github['pulls/45/reviews?per_page=100'][0],commit_id:root}];
      Object.assign(github['pulls/45'],{merge_commit_sha:merge45,head:{sha:tip,repo:repository},changed_files:80});
      github['pulls/45/reviews?per_page=100'][0].commit_id=tip;
      for(let j=0;j<77;j++)github['pulls/45/files?per_page=100'].push({filename:'scripts/certificacion/'+j+'.mjs'});
    }
    if(gap&&!incident&&!i){
      const review=github['pulls/45/reviews?per_page=100'][0];
      github['git/commits/'+head].parents=[{sha:merge48},{sha:root}];
      github['git/commits/'+merge48]={sha:merge48,tree:{sha:tree48},parents:[{sha:base48},{sha:tip48}]};
      github['actions/runs/27'].run_attempt=1;
      for(const [id,path,conclusion] of [[52899401500,gh['actions/runs/27'].path,'success'],[52899401465,workflow,'failure']])
        github['actions/runs/'+id]={...github['actions/runs/27'],id,path,conclusion,head_sha:merge48};
      github['commits/'+head+'/pulls?per_page=100'][0].number=49;
      for(const [number,merge,base,tip,files] of [
        [48,merge48,base48,tip48,['.github/workflows/fg1.yml','.github/workflows/fg2.yml','.github/workflows/fg3.yml',
          'docs/flujos-016.md','scripts/certificacion/acciones/routine-gateway.mjs','tests/catalogo/flows.test.mjs']],
        [49,head,merge48,root,["scripts/certificacion/acciones/packet.mjs","scripts/certificacion/acciones/receiver.mjs"]]]){
        github['pulls/'+number]={...pr,number,merge_commit_sha:merge,base:{...pr.base,sha:base},head:{sha:tip,repo:repository},changed_files:files.length};
        github['pulls/'+number+'/files?per_page=100']=files.map(filename=>({filename}));
        github['pulls/'+number+'/reviews?per_page=100']=[{...review,commit_id:tip}];
      }
    }
    if(modern&&!i){
      github['commits/'+head+'/pulls?per_page=100'][0].number=52;
      for(const n of [48,49]){
        const pr=github['pulls/'+n];
        pr.number=n+3;
        for(const suffix of ['','/reviews?per_page=100','/files?per_page=100'])github['pulls/'+(n+3)+suffix]=github['pulls/'+n+suffix];
      }
      github['pulls/51/files?per_page=100'][0].filename='scripts/certificacion/acciones/prepare.mjs';
      for(const [old,id] of [[52899401500,gap51.ci],[52899401465,gap51.failed]]){
        github['actions/runs/'+old].id=id;github['actions/runs/'+id]=github['actions/runs/'+old];
      }
      const j={head_sha:merge48,run_id:gap51.failed,status:'completed'};
      github['actions/runs/'+gap51.failed+'/attempts/1/jobs?per_page=100']={total_count:2,jobs:[
        {...j,name:'build',conclusion:'success'},{...j,name:'deposit-'+hash,id:163892511482,conclusion:'failure',steps:[
          {name:'Descargar paquete del intento',conclusion:'success'},{name:'Depositar bytes sin ejecutar código del paquete',conclusion:'failure'}]}]};
    }
    const gate=async()=> (await release.fetch(new Request('https://release-cert.studiamatch.com/ready/'+head+'/'+root))).status;
    const send=async(change={},body=raw)=>{
      const ref='refs/heads/develop',now=Math.floor(Date.now()/1000);
      const claims={ref,ref_type:'branch',workflow_ref:repo+'/'+workflow+'@'+ref,workflow_sha:head,sha:head,
        repository:repo,repository_id:repoId,repository_owner_id:ownerId,repository_owner:'romelhc95',
        event_name:event,repository_visibility:'public',runner_environment:'github-hosted',run_id:run,run_attempt:'1',
        aud:'urn:studiamatch:delivery:'+hash,iss:issuer,sub:'repo:romelhc95@'+ownerId+'/studiamatch@'+repoId+':ref:'+ref,
        iat:now,nbf:now,exp:now+100,jti:id(),...change};
      const data=encode({kid:'local',alg:'RS256'})+'.'+encode(claims);
      const token=data+'.'+sign('RSA-SHA256',Buffer.from(data),privateKey).toString('base64url');
      return (await release.fetch(new Request('https://release-cert.studiamatch.com/package',{method:'POST',
        headers:{authorization:'Bearer '+token,'content-type':'application/json','x-content-sha256':hash},body}))).status;
    };
    await fire();assert.equal(storage.has('staging'),false);assert.equal(await gate(),425);
    if(fault==='ok'){
      for(const bad of [{event_name:'schedule'},{run_attempt:'2'},{ref:'refs/heads/main'},{sha:parent},{run_id:'12'},{workflow_ref:'otro'},{aud:'otro'}])
        assert.equal(await send(bad),403);
      assert.equal(await send({},raw+' '),403);
    }
    if(bridge&&fault==='ok'){
      const initial=env.INITIAL_HEAD;
      env.INITIAL_HEAD=merge45;assert.equal(await send(),403);env.INITIAL_HEAD=initial;
      for(const k of ['pending','staging','head','loading','ready','returns']){
        storage.set(k,before);assert.equal(await send(),403);storage.delete(k);
      }
    }
    if(gap&&!incident&&!i){
      const ready=storage.get('ready');
      storage.delete('ready');assert.equal(await send(),403);storage.set('ready',ready);
    }
    const previousGate=async()=> (await release.fetch(new Request('https://release-cert.studiamatch.com/ready/'+parent+'/'+tree))).status;
    if(gap&&!incident&&i)assert.equal(await previousGate(),204);
    let precheck;
    if(regenerate){
      const current=github['actions/runs/'+run],tip='6'.repeat(40);
      github['git/commits/'+head].parents.push({sha:tip});
      github['pulls/45'].head={sha:tip,repo:repository};github['pulls/45'].base.sha=parent;
      github['pulls/45/reviews?per_page=100'][0].commit_id=tip;
      const failed={...current,id:83,event:'push',conclusion:'failure',run_number:1};
      github['actions/workflows/entrega-cert.yml/runs?head_sha='+head+'&per_page=100']={
        total_count:2,workflow_runs:[failed,current]};
      const steps=[{number:2,name:'Descargar paquete del intento',conclusion:'failure'},
        {number:3,name:'Depositar bytes sin ejecutar código del paquete',conclusion:'skipped'}];
      const earlier=jobs.map((j,k)=>({...j,id:830+k,run_id:83}));
      Object.assign(earlier[1],{name:'deposit-'+('c'.repeat(64)),steps,conclusion:'failure'});
      github['actions/runs/83/attempts/1/jobs?per_page=100']={total_count:2,jobs:earlier};
      github['actions/runs/83/artifacts?per_page=100']={total_count:1,artifacts:[{expired:true}]};
      const settings={GITHUB_REF:'refs/heads/develop',GITHUB_RUN_ID:run,GITHUB_SHA:head,GITHUB_RUN_ATTEMPT:'1',
        GITHUB_REF_PROTECTED:'true',GITHUB_REPOSITORY:repo,GITHUB_EVENT_NAME:event};
      precheck=(extra={})=>manual({...settings,...extra},parent,tree,root,async(url,opts)=>{
        if(url.startsWith(base))return fetch(url,opts);
        assert.equal(url,'https://release-cert.studiamatch.com/ready/'+parent+'/'+tree);
        return release.fetch(new Request(url,opts));
      });
      current.status='in_progress';current.conclusion=null;
      for(const extra of [{GITHUB_RUN_ATTEMPT:'2'},{GITHUB_REF:'refs/heads/main'},{GITHUB_REF_PROTECTED:'false'}])
        await assert.rejects(precheck(extra));
      for(const [obj,key,value] of [[failed,'status','in_progress'],[failed,'conclusion','success'],
        [failed,'run_attempt',2],[failed,'head_sha',parent],[steps[1],'conclusion','failure'],
        [steps[1],'conclusion','cancelled'],[github['branches/develop'].commit,'sha',parent],
        [github['pulls/45/reviews?per_page=100'][0],'state','DISMISSED'],[github['actions/runs/'+ci],'event','workflow_dispatch']]){
        const old=obj[key];obj[key]=value;await assert.rejects(precheck());obj[key]=old;
      }
      steps[0].name='Obtener identidad sin enviar';
      await precheck();
      steps[1].conclusion='failure';await assert.rejects(precheck());steps[1].conclusion='skipped';
      steps[0].name='Descargar paquete del intento';
      await precheck();
      const history=github['actions/workflows/entrega-cert.yml/runs?head_sha='+head+'&per_page=100'];
      history.workflow_runs.push({...current,id:87,run_number:3});
      history.total_count++;
      await assert.rejects(precheck({GITHUB_RUN_ID:'87'}));
      await precheck();
      assert.ok(!storage.has('package')&&!storage.has('staging'));
      current.status='completed';current.conclusion='success';
      console.log('Recuperación manual tras descarga fallida y ZIP vencido, CI push y PR acreditados');
    }
    if(modern&&!i){
      assert.equal(await send(),403);env.NO_POST_51_SHA256='0'.repeat(64);assert.equal(await send(),403);
      env.NO_POST_51_SHA256=gap51.evidence;
      alarm=true;assert.equal(await send(),403);alarm=false;
    }else if(modern)delete env.NO_POST_51_SHA256;
    reads=0;
    assert.equal(await send(),201);assert.equal(reads,0);
    if(gap&&!incident&&i){
      assert.equal(await previousGate(),425);
      console.log('Último corte 204 → 425 por paquete en cuarentena');
    }
    if(regenerate){
      await assert.rejects(precheck());
      const prior=github['actions/runs/83/attempts/1/jobs?per_page=100'].jobs[1];
      prior.steps[1].conclusion='failure';await assert.rejects(fire());prior.steps[1].conclusion='skipped';
      assert.ok(storage.has('package')&&!storage.has('staging')&&writes.length===1);
    }
    if(fault==='lostDeposit'){
      github['actions/runs/'+run].conclusion='failure';
      await assert.rejects(fire());
      assert.ok(storage.has('package')&&!storage.has('staging')&&!writes.length&&!loads.length);
      assert.equal(await gate(),425);break;
    }
    assert.equal(await send(),403);
    if(gap&&!incident&&!i){
      if(modern){
        const job=github['actions/runs/'+gap51.failed+'/attempts/1/jobs?per_page=100'].jobs[1];
        for(const [obj,key,value] of [[job,'id',1],[job.steps[1],'conclusion','success'],[job.steps[0],'conclusion','failure']]){
          const saved=obj[key];obj[key]=value;await assert.rejects(fire());obj[key]=saved;
          assert.ok(!storage.has('staging')&&!loads.length);
        }
      }
      const prior=github['git/commits/'+merge48],next=github['git/commits/'+head];
      for(const code of [429,503]){
        temporary=code;await assert.rejects(fire());temporary=0;
        assert.ok(!storage.has('staging')&&storage.has('package'));
      }
      for(const [o,k,v] of [[jobs[0],'conclusion','failure'],[jobs[1],'status','in_progress'],
        [jobs[1],'run_id',999],[jobs[1],'head_sha',parent],[jobs[1],'id',jobs[0].id],
        [github['branches/develop'].commit,'sha',parent],
        [github['contents/'+workflow+'?ref='+head],'content','AAAA'],
        [prior.tree,'sha',root],[prior.parents[0],'sha',head],[prior.parents[1],'sha',head],
        [next.tree,'sha',parent],[next.parents[0],'sha',tree],[next.parents[1],'sha',parent],
        [github['pulls/48/reviews?per_page=100'][0],'state','DISMISSED'],
        [github['pulls/49/reviews?per_page=100'][0],'state','DISMISSED'],
        [github['actions/runs/52899401500'],'conclusion','failure'],
        [github['actions/runs/52899401465'],'conclusion','success'],
        [github['actions/runs/27'],'conclusion','failure']]){
        const saved=o[k];o[k]=v;await assert.rejects(fire());o[k]=saved;
        assert.ok(!storage.has('staging')&&storage.has('package')&&!loads.length&&!writes.length);
      }
      console.log(modern?'Continuidad #51':'Continuidad #48', ' veto de deriva y propagación antes de reservar');
    }
    if(incident&&!i){
      await fire();assert.equal(storage.get('loading'),'promote');
      Date.now=()=>clock()+136000;
      env.RECOVER_SHA=head;
      for(const k of ['read-stop:promote:'+head,'normal-wait:'+head]){
        storage.set(k,Date.now()-1000);await ledger.process();
        assert.ok(!storage.has('recovery:'+head)&&!alarm);
        storage.delete(k);
      }
      await fire();
      const old=structuredClone(storage.get('recovery:'+head));
      assert.equal(storage.get('loading'),'continue');
      assert.ok(!storage.has('pending')&&!alarm);
      env.CONTINUE_SHA=head;await fire();assert.equal(storage.has('continuation:'+head),false);
      Date.now=()=>clock()+280000;
      try{
        for(const [k,value] of [['pending',{sent:'uncertain'}],['closing',{}],['phase','continue'],
          ['loading','verify'],['checked','other'],['recovery:'+head,{...old,until:1}],
          ['deferred:'+head,1],['read-stop:continue:'+head,{}]]){
          const prior=storage.get(k);storage.set(k,value);await ledger.process();
          assert.ok(!storage.has('continuation:'+head)&&!alarm);
          if(prior===undefined)storage.delete(k);else storage.set(k,prior);
        }
        delete env.CONTINUE_SHA;await fire();assert.ok(!alarm&&!writes.length);
        env.CONTINUE_SHA=root;await assert.rejects(ledger.process());env.CONTINUE_SHA=head;
        assert.ok(!alarm&&!writes.length);
        for(const version of [undefined,id(),'invalid']){
          env.CONTINUE_GATEWAY_VERSION=version;await ledger.process();
          assert.ok(!storage.has('continuation:'+head)&&!alarm&&!writes.length);
        }
        env.CONTINUE_GATEWAY_VERSION=storage.get('receipt-flows')[gateway].version;
        if(fault==='cut50Review')github['pulls/50/reviews?per_page=100'][0].state='DISMISSED';
        if(fault==='cut50Drift')active.panel=id();
        await fire();await fire();await ledger.alarm({retryCount:1});
        assert.deepEqual(storage.get('recovery:'+head),old);
        assert.equal(storage.get('continuation:'+head).phase,'continue');
        assert.deepEqual(loads,[gateway]);
        if(seal){
          assert.deepEqual(writes,[gateway]);assert.equal(await gate(),425);
          const original=structuredClone(storage.get('continuation:'+head));
          env.SEAL_SHA=head;await fire();assert.ok(!alarm&&!storage.has('confirmation:'+head));
          Date.now=()=>clock()+430000;
          const p=storage.get('pending'),c=storage.get('closing');
          for(const [key,bad] of [['pending',{...p,sent:'uncertain'}],['pending',{...p,sent:'reserved'}],
            ['pending',{...p,done:[]}],['pending',{...p,done:['flows','flows']}],['closing',undefined],
            ['closing',{...c,cut:'other'}],['closing',{...c,parts:[]}],['loading','continue'],['phase','seal']]){
            const prior=storage.get(key);storage.set(key,bad);await ledger.process();
            assert.ok(!alarm&&!storage.has('confirmation:'+head));
            if(prior===undefined)storage.delete(key);else storage.set(key,prior);
          }
          const version=env.CONTINUE_GATEWAY_VERSION;
          env.CONTINUE_GATEWAY_VERSION=id();await ledger.process();assert.ok(!alarm);
          env.CONTINUE_GATEWAY_VERSION=version;
          if(fault==='cut50SealHead')github['branches/develop'].commit.sha=parent;
          if(fault==='cut50SealDrift')active.panel=id();
          await fire();await fire();await ledger.alarm({retryCount:1});
          assert.deepEqual(storage.get('continuation:'+head),original);
          assert.deepEqual(storage.get('recovery:'+head),old);
          assert.deepEqual(loads,[gateway]);assert.deepEqual(writes,[gateway]);
          assert.ok(storage.has('confirmation:'+head)&&!alarm);
          if(fault!=='cut50Seal'){
            const failed=storage.get('final-stop:'+head);
            assert.equal(failed.step,({cut50SealHead:'chain',cut50SealDrift:'effective',cut50SealTwice:'chain',cut50SealTx:'transaction'})[fault]);
            assert.equal(await gate(),425);assert.deepEqual(storage.get('pending'),p);assert.deepEqual(storage.get('closing'),c);
            break;
          }
          assert.equal(storage.get('final-read:'+head).reason,'github-429');
          delete env.SEAL_SHA;
          console.log('Cierre de v12 tras 429 sin carga ni activación adicional');
        }else if(fault!=='cut50'){
          assert.equal(await gate(),425);assert.equal(storage.get('head'),parent);
          assert.deepEqual(writes,fault==='cut50Lost'?[gateway]:[]);
          if(fault==='cut50Lost')assert.equal(storage.get('pending').sent,'uncertain');
          if(fault==='cut50Review')assert.equal(storage.get('read-stop:continue:'+head).category,'validation');
          break;
        }
        if(!seal)assert.equal(storage.get('read-wait:continue:'+head).category,'github-timeout');
        assert.equal(await gate(),204);assert.deepEqual(writes,[gateway]);
        if(!seal)console.log('Continuación #50 única, tiempo agotado antes de reserve, 204 sin recarga');
      }finally{Date.now=clock;delete env.CONTINUE_SHA;delete env.RECOVER_SHA;delete env.CONTINUE_GATEWAY_VERSION;}
    }
    if(blocked&&!i){
      const start=Date.parse('2026-12-31T18:07:05Z');
      Date.now=()=>start;
      await fire();
      const stop=storage.get('read-stop:promote:'+head),record='recovery:'+head;
      assert.equal(stop?.category,fault==='quota53'?'github-403':'github-forbidden');
      assert.equal(await gate(),425);assert.deepEqual(loads,uncertain?[gateway]:[gateway,'admin']);assert.deepEqual(writes,[]);
      if(fault==='legacy53')storage.set('read-stop:promote:'+head,{phase:'promote',category:'validation',at:stop.at,retry:false});
      ledger=new ReleaseLedger({storage},env);
      const claim=async()=>{await ledger.process();assert.ok(!alarm&&!storage.has(record));};
      try{
        Date.now=()=>start+136000;
        env.RECOVER_SHA=head;await claim();env.RECHECK_TREE=parent;await claim();env.RECHECK_TREE=root;
        if(fault==='quota53'){await claim();Date.now=()=>start+3603000;}
        for(const [k,v] of [['pending',{sent:'uncertain'}],['closing',{}],['normal-wait:'+head,1],
          ['read-stop:promote:'+head,{phase:'promote',category:'validation',at:stop.at,retry:false,format:2}]]){
          const prior=storage.get(k);storage.set(k,v);await claim();
          if(prior===undefined)storage.delete(k);else storage.set(k,prior);
        }
        const stopKey='read-stop:promote:'+head,prior=storage.get(stopKey);
        if(prior.category==='validation'){
          for(const at of [start-1,start+7000]){
            storage.set(stopKey,{...prior,at});await claim();
            assert.ok(!storage.has('probe:'+head));
          }
          storage.set(stopKey,{...prior,at:fault==='legacy53'?start+6999:start});
        }
        const tick=Date.now(),n=reads;
        temporary=403;await claim();temporary=0;
        assert.equal(reads,n+1);assert.equal(writes.length,0);
        ledger=new ReleaseLedger({storage},env);
        Date.now=()=>tick+179999;await claim();assert.equal(reads,n+1);
        if(fault==='quota53'){Date.now=()=>tick+180000;await claim();assert.equal(reads,n+1);}
        Date.now=()=>tick+(fault==='quota53'?3603000:180000);
        if(fault==='quota53'){
          const probe=Date.now(),before=issued;
          denyIssue=true;await claim();denyIssue=false;
          assert.equal(storage.get('probe:'+head),probe+300000);
          ledger=new ReleaseLedger({storage},env);
          Date.now=()=>probe+299999;await claim();
          assert.equal(issued,before+1);assert.equal(reads,n+1);assert.equal(writes.length,0);
          Date.now=()=>probe+300000;
        }
        if(fault==='head53'){
          github['branches/develop'].commit.sha=parent;
          await claim();github['branches/develop'].commit.sha=head;
          Date.now=()=>tick+4000000;await claim();
          assert.equal(await gate(),425);assert.deepEqual(writes,[]);
          console.log('Deriva previa, cero mandatos y promociones');break;
        }
        if(late)Date.now=()=>Date.parse('2027-01-01T01:27:37Z');
        console.log('403 previo, sin mandato ni sondeo anticipado',fault);
        await fire();
        const recovered=structuredClone(storage.get(record));
        assert.equal(recovered.until-recovered.claimed,135000);
        assert.ok(recovered.claimed>recovered.original.until);
        if(fault.startsWith('post')){
          denyIssue=false;
          const key='read-stop:continue:'+head,stop=structuredClone(storage.get(key)),at=Date.now(),count=issued;
          assert.equal(stop.category,fault==='post42953'?'github-429':'github-403');
          assert.equal(stop.notBefore,at+300000);assert.equal(stop.retry,false);
          assert.ok(!alarm&&!writes.length&&!storage.has('pending'));
          ledger=new ReleaseLedger({storage},env);
          Date.now=()=>at+299999;await fire();
          assert.equal(issued,count);assert.equal(await gate(),425);assert.ok(!storage.has('round:'+head));
          Date.now=()=>at+300000;
          for(const k of ['pending','closing']){
            storage.set(k,{sent:'uncertain'});await fire();storage.delete(k);
            assert.equal(issued,count);assert.ok(!alarm&&!storage.has('round:'+head));
          }
          await fire();assert.equal(storage.get('round:'+head),1);
          assert.deepEqual(storage.get(key),stop);assert.equal(await gate(),204);
          console.log('Emisión en continue, espera y veto comprobados, una ventana, 204',fault);
        }
        if(fault==='limit53'){
          const base=Date.now();
          for(let step=1;step<=4;step++){
            Date.now=()=>base+step*181000;
            ledger=new ReleaseLedger({storage},env);await fire();
            assert.equal(storage.get('round:'+head),Math.min(step,3));
            assert.equal(writes.length,0);assert.deepEqual(loads,uncertain?[gateway]:[gateway,'admin']);
          }
          assert.equal(await gate(),425);
          console.log('Tres ventanas de lectura agotadas sin activación ni recarga');break;
        }
        if(late){
          const key='read-stop:continue:'+head,fact=storage.get(key),at=Date.now();
          assert.equal(fact.category,'github-forbidden');assert.equal(fact.at,recovered.claimed+5000);
          assert.ok(!alarm&&!writes.length);
          // Forma persistida por v19. El banco diferencial usa directamente el binario previo.
          const old={phase:'continue',category:fact.category,retry:false,at};
          storage.set(key,old);
          ledger=new ReleaseLedger({storage},env);
          Date.now=()=>at+180001;
          for(const [k,v] of [[key,{...old,at:at-1}],[key,{...old,at:at+7000}],[key,{...old,category:'validation'}],
            ['pending',{sent:'uncertain'}],['closing',{}],['deferred:'+head,1]]){
            storage.set(k,v);await ledger.process();assert.ok(!alarm&&!storage.has('round:'+head));
            if(k===key)storage.set(key,old);else storage.delete(k);
          }
          await fire();
          assert.equal(storage.get('round:'+head),1);assert.deepEqual(storage.get(key),old);
          if(uncertain){
            const terminal=structuredClone(storage.get(key+':1'));
            assert.equal(terminal.category,'reserved');assert.equal(terminal.retry,false);
            assert.equal(terminal.notBefore,null);assert.equal(terminal.round,1);
            for(const elapsed of [400000,800000]){
              Date.now=()=>at+elapsed;ledger=new ReleaseLedger({storage},env);await fire();
              assert.deepEqual(storage.get(key),old);assert.deepEqual(storage.get(key+':1'),terminal);
              assert.equal(storage.get('pending').sent,'uncertain');assert.equal(await gate(),425);
              assert.deepEqual(loads,[gateway]);assert.deepEqual(writes,[gateway]);assert.ok(!alarm);
            }
            console.log('v19 intacta y reserved en ronda 1 tras dos reinicios, una activación y 425');break;
          }
          console.log('403 tras HEAD 200, v19 recuperada sin sustituir el mandato');
        }else Date.now=()=>tick+5000000;
        await fire();assert.deepEqual(storage.get(record),recovered);
        assert.deepEqual(loads,uncertain?[gateway]:[gateway,'admin']);
        const failed=fault==='lost53';
        assert.deepEqual(writes,failed?(fault==='lost53'?[gateway]:[]):[gateway,'admin']);
        assert.equal(await gate(),failed?425:204);
        if(fault==='lost53')assert.equal(storage.get('pending').sent,'uncertain');
        console.log('Relectura',fault,'sin recarga, estado',await gate());
        if(failed)break;
      }finally{delete env.RECOVER_SHA;delete env.RECHECK_TREE;Date.now=clock;}
    }
    if(fault.startsWith('resume')&&!i){
      const originalKey='recovery:'+head;
      const privateOnly=async()=>{
        const response=await release.fetch(new Request('https://release-cert.studiamatch.com/ready/'+head+'/'+root));
        assert.equal(response.status,425);assert.equal(await response.text(),'');
        assert.deepEqual([...response.headers],[['cache-control','no-store']]);
      };
      await fire();
      const halted=fault==='resumePreflight'?'preflight':'promote';
      assert.equal(storage.get('loading'),halted);assert.equal(alarm,false);
      await privateOnly();
      const original=structuredClone(storage.get('staging'));
      if(halted==='promote'){
        stale=publisher(storage,env,{sha:head,tree:root,before:merge48,proof:original.proof},true);
        await stale.preflight({target:'certification',sha:head,tree:root,before:parent},original.run,['flows'],merge48);
      }
      env.RECOVER_SHA=head;await ledger.process();assert.ok(!alarm);delete env.RECOVER_SHA;
      Date.now=()=>clock()+136000;
      try{
        await fire();assert.equal(storage.get('loading'),halted);
        assert.equal(await gate(),425);assert.deepEqual(loads,[gateway]);assert.deepEqual(writes,[]);
        env.RECOVER_SHA=tree;await fire();assert.ok(!alarm&&!writes.length);
        env.RECOVER_SHA=head;
        for(const [key,value] of [['pending',{sent:'reserved'}],['closing',{}],['phase','preflight'],['receipt-admin',undefined],['loading','admin']]){
          const old=storage.get(key);
          if(value===undefined)storage.delete(key);else storage.set(key,value);
          await ledger.process();assert.ok(!alarm&&!storage.has(originalKey));
          if(key==='phase'){await ledger.alarm({retryCount:0});assert.equal(storage.get(key),value);}
          if(old===undefined)storage.delete(key);else storage.set(key,old);
        }
        const old=storage.get('bytes0');storage.set('bytes0','bad');
        await assert.rejects(ledger.process());storage.set('bytes0',old);
        if(fault==='resumeDrift')active.panel=id();
        if(fault==='resumeReview')github['pulls/48/reviews?per_page=100'][0].state='DISMISSED';
        const priorReads=reads;
        await fire();
        const record=storage.get(originalKey);
        assert.deepEqual(record.original,original);assert.equal(record.phase,halted);
        assert.equal(record.until-record.claimed,135000);assert.ok(record.claimed>original.until);
        assert.equal(storage.has('deferred:'+head),['resume403','resume429','resume503','resumeTwice'].includes(fault));
        console.log('Reanudación',fault,'lecturas GitHub',reads-priorReads,'máximo por fase',peak);
        if(['resumeLost','resumeDrift','resumeReview','resumeTwice','resumeForbidden'].includes(fault)){
          Date.now=()=>clock()+300000;
          await privateOnly();assert.equal(storage.has('pending'),fault==='resumeLost');
          await fire();await ledger.alarm({retryCount:1});
          assert.equal(await gate(),425);assert.deepEqual(loads,[gateway]);
          assert.deepEqual(writes,fault==='resumeLost'?[gateway]:[]);
          assert.equal(storage.get('head'),parent);break;
        }
        assert.equal(await gate(),204);assert.deepEqual(writes,[gateway]);
        await fire();assert.deepEqual(writes,[gateway]);assert.deepEqual(storage.get(originalKey),record);
        console.log('Continuación sin recarga, mismo diario',fault);
      }finally{Date.now=clock;delete env.RECOVER_SHA;}
    }
    if(bridge&&fault==='ok'){
      const old=github['git/commits/'+merge45];
      for(const o of [old.tree,...old.parents]){
        const saved=o.sha;o.sha=tree;await assert.rejects(fire());assert.ok(!storage.has('staging'));o.sha=saved;
      }
      const ci45=github['actions/runs/52861277938'];
      for(const [o,k,v] of [[github['pulls/45'].head,'sha',tree],
        [ci45,'head_branch','main'],[ci45,'conclusion','failure'],[ci45,'event','pull_request'],
        [github['pulls/45/reviews?per_page=100'][0],'state','DISMISSED'],
        [github['pulls/46/reviews?per_page=100'][0],'state','DISMISSED'],
        [github['git/commits/'+head].parents[0],'sha',before],[github['git/commits/'+head].parents[0],'sha',tree],[github['pulls/46'].base,'ref','main']]){
        const saved=o[k];o[k]=v;await assert.rejects(fire());o[k]=saved;
        assert.equal(storage.has('staging'),false);assert.equal(loads.length,0);
      }
      console.log('Continuidad #45: rechazos previos sin reserva');
    }
    if(!(incident||fault.startsWith('resume'))||i)requests=0;
    if(fault.endsWith('Late')&&(fault!=='docsLate'||i)){
      await fire();
      const count=writes.length;
      assert.equal(count,i?7:6);
      await fire();await ledger.alarm({retryCount:1});
      assert.equal(count,writes.length);assert.equal(loads.length,count);
      console.log('Última promoción',fault,'avanzó',storage.get('head')===head,'pendiente',storage.has('pending'),'paquete',storage.has('package'),'Pages',await gate());
      assert.equal(storage.get('head')??before,parent);
      assert.notEqual(storage.get('ready')?.sha,head);
      assert.equal(storage.get('pending').sha,head);
      assert.equal(storage.get('package').sha,head);
      assert.equal(await gate(),425);
      break;
    }
    if(staged){
      await fire();await fire();
      assert.equal(loads.length,i+1);
      if(!i){
        assert.equal(missing,fault==='stageLost'?0:2);
        if(fault!=='stageRetry'){
          assert.equal(storage.get('loading'),'flows');assert.equal(await gate(),425);
          assert.ok(!alarm&&!writes.length&&!storage.has('pending'));
          if(['stageLost','stageMissing'].includes(fault))break;
          const original=structuredClone(storage.get('staging'));
          Date.now=()=>clock()+136000;
          Object.assign(env,{RECOVER_SHA:head,STAGED_TREE:root,STAGED_GATEWAY_VERSION:candidate});
          ledger=new ReleaseLedger({storage},env);
          const key='recovery:'+head;
          const stop=async()=>{
            await assert.rejects(ledger.process());
            assert.ok(!storage.has(key)&&!alarm&&!writes.length&&loads.length===1);
          };
          for(const k of ['pending','closing','phase','receipt-flows','receipt-admin','checked']){
            storage.set(k,{});await stop();storage.delete(k);
          }
          const cj=github['actions/runs/'+ci+'/attempts/2/jobs?per_page=100'].jobs;
          for(const [o,k,v] of [[cj[0],'run_attempt',1],[cj[1],'name','otro'],[cj[1],'conclusion','failure'],
            [jobs[0],'head_sha',parent],[github['branches/develop'].commit,'sha',parent],
            [github['pulls/45/reviews?per_page=100'][0],'state','DISMISSED'],
            [env,'STAGED_GATEWAY_VERSION',id()],[known[candidate].modules[0],'content_base64','YQ=='],
            [known[candidate].bindings.find(b=>b.name==='COMMIT'),'text',parent],
            [storage.get('receipt-services').panel,'version',id()],[storage.get('returns').prior.admin.admin,'previous',id()]]){
            const old=o[k];o[k]=v;await stop();o[k]=old;
          }
          const time=created;created='2020-01-01T00:00:00Z';await stop();created=time;
          duplicate=true;await stop();duplicate=false;
          const start=requests;
          await ledger.process();assert.ok(alarm);
          console.log('Lecturas de conciliación',requests-start);assert.ok(requests-start<=40);
          const m=structuredClone(storage.get(key));assert.deepEqual(m.original,original);
          assert.equal(m.until-m.claimed,135000);assert.equal(m.attempt,2);
          ledger=new ReleaseLedger({storage},env);
          duplicate=fault==='stageDrift';
          await fire();await fire();
          assert.deepEqual(storage.get(key),m);
          if(duplicate){
            assert.equal(await gate(),425);assert.ok(!writes.length&&!alarm);Date.now=clock;break;
          }
          assert.ok(!storage.has('receipt-admin')&&!storage.has('receipt-flows'));
          assert.deepEqual(writes,[gateway]);assert.deepEqual(loads,writes);
          if(fault==='stageUncertain'){
            assert.equal(storage.get('pending').sent,'uncertain');assert.equal(await gate(),425);
            Date.now=clock;break;
          }
          Date.now=clock;
          delete env.RECOVER_SHA;delete env.STAGED_TREE;delete env.STAGED_GATEWAY_VERSION;
        }
      }
      assert.equal(await gate(),204);assert.deepEqual(writes,Array(i+1).fill(gateway));
      console.log('Lectura de candidata',fault,i,'204');continue;
    }
    if(!blocked&&!gap&&fault!=='ok'&&fault!=='docsLate'){
      if(['candidateTag','candidateNamespace','candidateLink','preflightTag','artifact','lost','upload','crossStage','otherGroup','badChannel','duplicateKey','replay','reuseMac','crossActivate'].includes(fault))await fire();
      else await assert.rejects(fire());
      const count=loads.length;
      if(storage.has('staging'))await fire();
      assert.equal(loads.length,count);assert.deepEqual(writes,fault==='lost'?['panel']:[]);
      if(['candidateTag','candidateNamespace','candidateLink','preflightTag'].includes(fault))assert.equal(count,6);
      if(fault==='upload')assert.equal(count,1);
      if(['crossStage','otherGroup','badChannel','duplicateKey'].includes(fault))assert.equal(count,0);
      if(fault==='replay'||fault==='reuseMac')assert.equal(count,2);
      if(fault==='crossActivate')assert.equal(count,6);
      assert.equal(await gate(),425);break;
    }
    if(!fault.startsWith('resume')||i){await fire();await fire();}
    if(fault==='ok'&&i){
      const stop=storage.get('final-stop:'+head);
      assert.equal(stop.reason,'github-403');assert.equal(await gate(),425);
      const t=stop.at;
      try{
        Date.now=()=>t+310000;
        const pin={sha:head,tree:root,before:parent,hash,from:t,to:t+1000,expires:t+3600000,
          versions:Object.fromEntries(names.map(n=>[n,active[n]]))};
        env.FINAL_ONLY=JSON.stringify(pin);
        const tip='9'.repeat(40);
        github['actions/runs/'+ci].run_attempt=1;
        github['git/commits/'+head].parents=[{sha:parent},{sha:tip}];
        github['pulls/45'].base.sha=parent;github['pulls/45'].head={sha:tip,repo:repository};
        github['pulls/45/reviews?per_page=100'][0].commit_id=tip;
        const pending=storage.get('pending');
        storage.set('pending',{...pending,sent:'uncertain'});
        await assert.rejects(fire);assert.equal(await gate(),425);
        storage.set('pending',pending);
        await fire();await fire();
        assert.equal(storage.get('final-only:'+head).state,'done');
        assert.equal(await gate(),204);assert.equal(writes.length,7);
        assert.deepEqual(storage.get('final-stop:'+head),stop);
      }finally{Date.now=clock;delete env.FINAL_ONLY;}
    }
    if(incident&&i){
      if(seal)assert.equal(storage.get('final-read:'+head).reason,'github-timeout');
      else assert.equal(storage.get('read-wait:promote:'+head).category,'github-timeout');
      console.log('Siguiente corte automático con timeout y sin reenvío');
      Date.now=clock;
    }
    assert.deepEqual(writes,blocked?(i?[gateway,'admin',gateway]:[gateway,'admin']):gap?Array(i+1).fill(gateway):i?[...names,gateway]:names);assert.deepEqual(loads,writes);
    assert.equal(known[active[gateway]].bindings.find(b=>b.name==='COMMIT').text,head);
    console.log('Corte',incident?(i?'ordinario':'#50'):i?(fault.startsWith('resume')?'ordinario':'docs'):modern?'#51':gap?'#48':'mixto',raw.length,'bytes, solicitudes agregadas',requests,'máximo por invocación',peak);
    assert.ok(peak<=40);assert.equal(await gate(),204);
    assert.deepEqual(storage.get('ready').proof,{event,run,hash,build:jobs[0].id,deposit:jobs[1].id});
    if(regenerate){
      await assert.rejects(precheck());
      assert.equal(await send(),403);
      assert.equal(await gate(),204);
    }
    if(gap)console.log(i?'Sin ZIP ni metadatos':'ZIP vencido','204 con prueba de ambos trabajos');
    if(i){
      const currentAdmin=known[active.admin];
      assert.equal(currentAdmin.migration_tag,'admin-sessions-v1');
      delete currentAdmin.migration_tag;
      assert.notEqual(await gate(),204);
      currentAdmin.migration_tag='admin-sessions-v1';
      assert.equal(await gate(),204);
      const currentPanel=active.panel;
      active.panel=gap||blocked?id():versions.panel.id;
      if(gap||blocked)known[active.panel]={...versions.panel,id:active.panel};
      assert.notEqual(await gate(),204);
      active.panel=currentPanel;
      const back=storage.get('returns').prior.flows[gateway].previous;
      assert.equal(back,priorGateway);
      assert.equal(known[back].bindings.find(b=>b.name==='COMMIT').text,parent);
      // El proveedor simula una restauración independiente del único cambio.
      active[gateway]=back;
      assert.notEqual(await gate(),204);
      await fire();
      assert.equal(writes.length,blocked?3:gap?2:7);assert.equal(active[gateway],back);
      console.log('Rotación en segundo corte y retorno externo detectado sin reenvío');
    }
  }
  assert.ok(audit.every(x=>x.role===x.op));
  assert.equal(audit.length,writes.length+loads.length);
  console.log('Entrega privada',fault,'cargas',loads.length,'promociones',writes.length);
}
