import {createRemoteJWKSet,jwtVerify} from 'jose';
import {repo,repoId,ownerId,whole,revision,check,json} from './contrato.mjs';
import {store,source,single} from './dispatch.mjs';
const issuer='https://token.actions.githubusercontent.com';
const keys=createRemoteJWKSet(new URL(issuer+'/.well-known/jwks'),{timeoutDuration:4000});
const answer=(v,status)=>Response.json(v,{status,headers:{'cache-control':'no-store'}});
export async function handle(req,env,jwks=keys,read=fetch){
  try{
    const m=/^https:\/\/(flujos-cert|flujos)\.studiamatch\.com\/(FG[123])\/([1-9]\d?|100|watch)$/.exec(req.url);
    check(m&&req.method==='POST'&&!req.headers.has('cookie')&&!req.headers.has('origin'));
    // Node envía Content-Length: 0 y workerd puede entregar un stream vacío.
    const length=req.headers.get('content-length');
    check(!req.headers.has('transfer-encoding')&&(length===null||length==='0'));
    if(req.body){
      check(length==='0');
      const reader=req.body.getReader();
      try{check((await reader.read()).done);}finally{reader.releaseLock();}
    }
    const [,host,station,seq]=m, main=host==='flujos',branch=main?'main':'develop';
    check(env.BRANCH===branch&&revision(env.COMMIT));
    const ref='refs/heads/'+branch,path=repo+'/.github/workflows/'+station.toLowerCase()+'.yml@'+ref;
    const auth=req.headers.get('authorization');
    check(auth?.startsWith('Bearer ')&&auth.length<12288);
    const audience='urn:studiamatch:flows:'+(main?'main':'develop:v2')+':'+station+':'+seq;
    const {payload:p,protectedHeader:h}=await jwtVerify(auth.slice(7),jwks,{issuer,audience,
      subject:'repo:romelhc95@'+ownerId+'/studiamatch@'+repoId+':ref:'+ref,algorithms:['RS256'],
      requiredClaims:['exp','nbf','iat','jti'],maxTokenAge:60});
    check(h.kid&&!h.jku&&!h.jwk&&!h.x5u&&p.aud===audience&&p.exp-p.iat<=600&&p.iat<=Date.now()/1000&&
      p.repository_visibility==='public'&&p.repository===repo&&p.repository_id===repoId&&p.repository_owner_id===ownerId&&p.repository_owner==='romelhc95'&&
      p.ref===ref&&p.ref_type==='branch'&&p.workflow_ref===path&&p.workflow_sha===env.COMMIT&&p.sha===env.COMMIT&&
      (p.job_workflow_ref===undefined||p.job_workflow_ref===path)&&(p.job_workflow_sha===undefined||p.job_workflow_sha===env.COMMIT)&&
      p.runner_environment==='github-hosted'&&p.run_attempt==='1'&&whole(p.run_id)&&whole(p.actor_id)&&
      p.event_name==='workflow_dispatch');
    if(main){
      const effective=await json(await read('https://api.github.com/repos/'+repo+'/branches/'+branch,{
        headers:{'User-Agent':'StudiaMatch-flows'},redirect:'error',credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(4000)}),131072);
      check(effective.name===branch&&effective.protected===true&&effective.commit?.sha===env.COMMIT);
    }
    const db=store(env);
    if(seq==='watch'){
      const state=await db.step('watch',{station,run:p.run_id,slot:null});
      check(['joined','closed','blocked'].includes(state));
      return answer({state,wait:0},200);
    }
    const result=await single(db,source(env),station,p.run_id,Number(seq));
    return answer(result,200);
  }catch{return answer({state:'blocked'},403);}
}
export default {fetch:(req,env)=>handle(req,env)};
