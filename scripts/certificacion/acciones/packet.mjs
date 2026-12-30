import {recovery,merge45,base45,tip45} from './recovery.mjs';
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
  check(!r.headers.get('link')?.includes('rel="next"'));
  return json(r,262144);
}

export async function ingress(req,env,jwks=keys,read=fetch){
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
    revision(p.sha)&&p.sha===p.workflow_sha&&(!p.job_workflow_ref||p.job_workflow_ref===p.workflow_ref)&&(!p.job_workflow_sha||p.job_workflow_sha===p.sha)&&p.event_name==='push'&&
    p.runner_environment==='github-hosted'&&p.run_attempt==='1'&&whole(p.run_id));
  const parts=[];let size=0;
  for await(const part of req.body){check((size+=part.length)<=cap);parts.push(part);}
  const raw=new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(parts));
  check(await digest(raw)===hash);
  const {run,sha,tree,before}=await unpack(raw);
  check(sha===p.sha&&run===p.run_id);
  const branch=await github('branches/develop',read);
  check(branch.protected===true&&branch.name==='develop'&&branch.commit.sha===sha);
  const commit=await github('git/commits/'+sha,read);
  check(commit.sha===sha&&commit.tree.sha===tree&&commit.parents[0].sha===before);
  if(before===merge45){
    const old=await github('git/commits/'+merge45,read);
    check(old.sha===merge45&&old.tree.sha==='7752c99cdb9cd2b596f19cfddf0b5fffd3790793'&&
      old.parents.length===2&&old.parents[0].sha===base45&&old.parents[1].sha===tip45);
  }
  const file=await github('contents/'+workflow+'?ref='+sha,read);
  check(file.path===workflow&&file.encoding==='base64'&&await digest(Buffer.from(file.content,'base64'))===env.PIPELINE_SHA256);
  await env.LEDGER.getByName('delivery').deposit({run,sha,tree,before,hash},raw);
}

export async function deposit(storage,env,meta,raw){
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&await digest(raw)===meta.hash);
  const chunks=[];for(let i=0;i<raw.length;i+=64000)chunks.push(raw.slice(i,i+64000));
  await storage.transaction(async tx=>{
    const head=await tx.get('head');
    check(meta.sha!==merge45&&!await tx.get('package')&&!await tx.get('pending')&&!await tx.get('staging'));
    if(meta.before===merge45){
      check(head===undefined&&recovery(meta.before,env.INITIAL_HEAD));
      for(const k of ['ready','returns','profile','phase','loading','checked','closing','bytes0',
        'receipt-services','receipt-flows','receipt-admin'])check(await tx.get(k)===undefined);
    }else check((head??env.INITIAL_HEAD)===meta.before);
    for(let i=0;i<chunks.length;i++)await tx.put('bytes'+i,chunks[i]);
    await tx.put('package',{...meta,count:chunks.length});
  });
}

export async function packet(storage,read){
  const meta=await storage.get('package');
  if(!meta)return null;
  const run=await github('actions/runs/'+meta.run,read);
  check(String(run.id)===meta.run&&run.run_attempt===1&&run.event==='push'&&run.head_branch==='develop'&&
    run.head_sha===meta.sha&&run.path===workflow&&String(run.repository.id)===repoId&&String(run.head_repository.id)===repoId);
  if(run.status!=='completed')return null;
  check(run.conclusion==='success');
  const list=await github('actions/runs/'+meta.run+'/artifacts?per_page=100',read);
  check(list.total_count===1&&list.artifacts.length===1&&list.artifacts[0].expired===false&&
    list.artifacts[0].name==='cut-'+meta.hash&&list.artifacts[0].workflow_run?.head_sha===meta.sha&&
    String(list.artifacts[0].workflow_run.id)===meta.run);
  return stored(storage,meta);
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
