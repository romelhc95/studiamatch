import {gap51} from './recovery.mjs';
import {missed} from './regenerate.mjs';
import {recovery,merge45,tip45,base45,merge48,base48,tree48,tip48} from './recovery.mjs';
import {Buffer} from 'node:buffer';
import {createRemoteJWKSet,jwtVerify} from 'jose';
import {check,exact,repo,repoId,ownerId,revision,whole,json} from './contrato.mjs';
import {groups,digest} from './delivery.mjs';

const issuer='https://token.actions.githubusercontent.com';
const keys=createRemoteJWKSet(new URL(issuer+'/.well-known/jwks'),{timeoutDuration:4000});
const ref='refs/heads/develop',workflow='.github/workflows/entrega-cert.yml';
const names=Object.values(groups).flat();
export const endpoint='https://release-cert.studiamatch.com/package';
const cap=6200000;

export async function unpack(raw){
  check(typeof raw==='string'&&raw.length<=cap);
  const p=JSON.parse(raw);
  exact(p,['run','sha','tree','before','modules']);
  check(whole(p.run)&&[p.sha,p.tree,p.before].every(revision)&&p.sha!==p.before);
  exact(p.modules,names);
  for(const n of names){
    const m=p.modules[n];
    exact(m,['sha256','data']);
    check(typeof m.data==='string'&&m.data.length<5300000);
    const bytes=Buffer.from(m.data,'base64');
    check(bytes.length>500&&bytes.toString('base64')===m.data&&await digest(bytes)===m.sha256);
  }
  return p;
}

async function github(path,read){
  const url='https://api.github.com/repos/'+repo+'/'+path;
  const r=await read(url,{headers:{'User-Agent':'StudiaMatch-Release'},redirect:'error',credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(6000)});
  if(r.status!==200)console.warn('Lectura de procedencia',r.status);
  check(!r.headers.get('link')?.includes('rel="next"'));
  return json(r,262144);
}

export async function ingress(req,env,jwks=keys){
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&req.url===endpoint&&req.method==='POST'&&
    req.headers.get('content-type')==='application/json'&&!req.headers.has('cookie')&&!req.headers.has('origin'));
  const auth=req.headers.get('authorization'),hash=req.headers.get('x-content-sha256');
  check(auth?.startsWith('Bearer ')&&auth.length<12288&&/^[0-9a-f]{64}$/.test(hash));
  const audience='urn:studiamatch:delivery:'+hash,subject='repo:romelhc95@'+ownerId+'/studiamatch@'+repoId+':ref:'+ref;
  const {payload:p,protectedHeader:h}=await jwtVerify(auth.slice(7),jwks,{issuer,audience,subject,algorithms:['RS256'],
    requiredClaims:['exp','nbf','iat','jti'],maxTokenAge:60});
  check(h.kid&&!h.jku&&!h.jwk&&!h.x5u&&p.aud===audience&&p.exp-p.iat<=600&&p.iat<=Date.now()/1000&&
    p.repository===repo&&p.repository_id===repoId&&p.repository_owner_id===ownerId&&p.repository_owner==='romelhc95'&&
    p.repository_visibility==='public'&&p.ref_type==='branch'&&p.ref===ref&&p.workflow_ref===repo+'/'+workflow+'@'+ref&&
    revision(p.sha)&&p.sha===p.workflow_sha&&(!p.job_workflow_ref||p.job_workflow_ref===p.workflow_ref)&&(!p.job_workflow_sha||p.job_workflow_sha===p.sha)&&['push','workflow_dispatch'].includes(p.event_name)&&
    p.runner_environment==='github-hosted'&&p.run_attempt==='1'&&whole(p.run_id));
  const parts=[];let size=0;
  for await(const part of req.body){check((size+=part.length)<=cap);parts.push(part);}
  const raw=new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(parts));
  check(await digest(raw)===hash);
  const {run,sha,tree,before}=await unpack(raw);
  check(sha===p.sha&&run===p.run_id);
  // Cuarentena. La propagación de GitHub no decide el acuse del único POST.
  check(/^[a-f0-9]{64}$/.test(env.PIPELINE_SHA256));
  await env.LEDGER.getByName('delivery').deposit({run,sha,tree,before,hash,event:p.event_name},raw);
}

export async function deposit(storage,env,meta,raw){
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&await digest(raw)===meta.hash);
  const prior=meta.before===gap51.merge?await storage.get('profile'):null;
  if(meta.before===gap51.merge)check(env.NO_POST_51_SHA256===gap51.evidence&&await storage.getAlarm()===null&&
    prior?.CUT_SHA256===await digest(prior.CUT));
  const chunks=[];for(let i=0;i<raw.length;i+=64000)chunks.push(raw.slice(i,i+64000));
  await storage.transaction(async tx=>{
    const head=await tx.get('head');
    check(meta.sha!==gap51.merge&&meta.sha!==merge45&&!await tx.get('package')&&!await tx.get('pending')&&!await tx.get('staging'));
    if(meta.event==='workflow_dispatch'){
      const receipt=await tx.get('ready');
      check(head&&head===receipt?.sha&&receipt.target==='certification'&&receipt.cut===await tx.get('checked')&&
        receipt.cut===(await tx.get('profile'))?.CUT_SHA256&&/^[a-f0-9]{64}$/.test(receipt.cut));
      for(const key of ['phase','loading','closing','bytes0'])check(await tx.get(key)===undefined);
    }
    if(meta.before===gap51.merge){
      const ready=await tx.get('ready'),profile=await tx.get('profile');
      check(head===gap51.base&&ready?.sha===head&&ready.target==='certification'&&ready.tree===gap51.baseTree&&
        ready.cut===await tx.get('checked')&&ready.cut===profile.CUT_SHA256&&profile.CUT===prior.CUT);
      for(const key of ['phase','loading','closing','bytes0','pending','package','staging'])check(await tx.get(key)===undefined);
    }else if(meta.before===merge48){
      const previous=await tx.get('ready');
      check(head===base48&&previous?.sha===head&&previous.target==='certification'&&
        previous.tree==='4075d849200cdf6c5b8979c68331ea43d454cb56'&&
        previous.cut===await tx.get('checked')&&previous.cut===(await tx.get('profile'))?.CUT_SHA256&&
        /^[a-f0-9]{64}$/.test(previous.cut));
      for(const key of ['phase','loading','closing','bytes0'])check(await tx.get(key)===undefined);
    }else if(meta.before===merge45){
      check(head===undefined&&recovery(meta.before,env.INITIAL_HEAD));
      for(const k of ['ready','returns','profile','phase','loading','checked','closing','bytes0',
        'receipt-services','receipt-flows','receipt-admin'])check(await tx.get(k)===undefined);
    }else check((head??env.INITIAL_HEAD)===meta.before);
    for(let i=0;i<chunks.length;i++)await tx.put('bytes'+i,chunks[i]);
    await tx.put('package',{...meta,count:chunks.length});
  });
}

// Comprobar contenido inmutable antes de reservar. La promoción vuelve a
// contrastar revisiones, CI, HEAD y el paquete con el mismo digest.
export async function provenance(item,pin,read){
  const get=path=>github(path,read);
  const file=await github('contents/'+workflow+'?ref='+item.sha,read);
  check(file.path===workflow&&file.encoding==='base64'&&await digest(Buffer.from(file.content,'base64'))===pin);
  if(item.proof.event==='workflow_dispatch')await missed(item,get);
  if(item.before===merge45){
    const previous=await get('git/commits/'+merge45);
    check(previous.sha===merge45&&previous.tree.sha==='7752c99cdb9cd2b596f19cfddf0b5fffd3790793'&&
      previous.parents.length===2&&previous.parents[0].sha===base45&&previous.parents[1].sha===tip45);
  }
  if(item.before===merge48||item.before===gap51.merge){
    const {merge,tree,base,tip,failed:id}=item.before===gap51.merge?gap51:
      {merge:merge48,tree:tree48,base:base48,tip:tip48,failed:52899401465};
    const skipped=await get('git/commits/'+merge);
    check(skipped.sha===merge&&skipped.tree.sha===tree&&skipped.parents.length===2&&
      skipped.parents[0].sha===base&&skipped.parents[1].sha===tip);
    const failed=await get('actions/runs/'+id);
    check(failed.id===id&&failed.path===workflow&&failed.conclusion==='failure'&&
      failed.run_attempt===1&&failed.repository.full_name===repo&&failed.head_repository.full_name===repo&&
      String(failed.repository.id)===repoId&&String(failed.head_repository.id)===repoId&&
      failed.event==='push'&&failed.head_branch==='develop'&&failed.head_sha===merge&&failed.status==='completed');
    if(merge===gap51.merge){
      const jobs=await get('actions/runs/'+id+'/attempts/1/jobs?per_page=100');
      const job=jobs.jobs.find(j=>j.id===163892511482);
      check(jobs.total_count===2&&jobs.jobs.length===2&&jobs.jobs.every(j=>j.run_id===id&&j.head_sha===merge&&j.status==='completed')&&
        jobs.jobs.some(j=>j.name==='build'&&j.conclusion==='success')&&job?.conclusion==='failure'&&
        /^deposit-[a-f0-9]{64}$/.test(job.name)&&job.steps.some(x=>x.name==='Descargar paquete del intento'&&x.conclusion==='success')&&
        job.steps.some(x=>x.name==='Depositar bytes sin ejecutar código del paquete'&&x.conclusion==='failure'));
    }
  }
}

export async function packet(storage,read){
  const meta=await storage.get('package');
  if(!meta)return null;
  const run=await github('actions/runs/'+meta.run,read);
  check(String(run.id)===meta.run&&run.run_attempt===1&&['push','workflow_dispatch'].includes(meta.event)&&run.event===meta.event&&run.head_branch==='develop'&&
    run.head_sha===meta.sha&&run.path===workflow&&String(run.repository.id)===repoId&&String(run.head_repository.id)===repoId);
  if(run.status!=='completed')return null;
  check(run.conclusion==='success');
  // El nombre del trabajo procede del hash que calculó build en otro runner.
  // Sigue verificable aunque ya no exista el ZIP de transporte.
  const list=await github('actions/runs/'+meta.run+'/attempts/1/jobs?per_page=100',read);
  check(list.total_count===2&&list.jobs.length===2&&list.jobs.every(job=>
    Number.isSafeInteger(job.id)&&job.id>0&&String(job.run_id)===meta.run&&job.head_sha===meta.sha&&
    job.status==='completed'&&job.conclusion==='success'));
  const build=list.jobs.find(job=>job.name==='build');
  const deposit=list.jobs.find(job=>job.name==='deposit-'+meta.hash);
  check(build&&deposit&&build.id!==deposit.id);
  const item=await stored(storage,meta);
  check(['run','sha','tree','before'].every(k=>item[k]===meta[k]));
  return {...item,proof:{event:meta.event,run:meta.run,hash:meta.hash,build:build.id,deposit:deposit.id}};
}
export async function currentHead(read){
  const b=await github('branches/develop',read);
  check(b.protected===true&&b.name==='develop');
  return b.commit.sha;
}
export async function stored(storage,meta){
  let raw='';
  for(let i=0;i<meta.count;i++)raw+=await storage.get('bytes'+i);
  check(await digest(raw)===meta.hash);
  return unpack(raw);
}
