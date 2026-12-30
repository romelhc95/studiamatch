// Entrada separada del ejecutor. No acepta órdenes, destinos, firmas ni parámetros de negocio.
import {createRemoteJWKSet,jwtVerify} from 'jose';
import {repo,repoId,ownerId,file,tagPattern,whole,revision,check,exact,endpoint,audience,head,report} from './contrato.mjs';

const issuer='https://token.actions.githubusercontent.com';
const githubKeys=createRemoteJWKSet(new URL(issuer+'/.well-known/jwks'),{timeoutDuration:4000});
const response=(value,status=200)=>Response.json(value,{status,headers:{
  'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'
}});

async function authorize(req,env,n,keys){
  const auth=req.headers.get('authorization');
  check(auth&&auth.length<12288&&/^Bearer [\w-]+\.[\w-]+\.[\w-]+$/.test(auth));
  const aud=audience(env.TAG,n,req.method),ref='refs/tags/'+env.TAG;
  const path=repo+'/'+file+'@'+ref;
  const [owner,name]=repo.split('/');
  const subject=`repo:${owner}@${ownerId}/${name}@${repoId}:ref:${ref}`;
  const {payload:p,protectedHeader:h}=await jwtVerify(auth.slice(7),keys,{
    algorithms:['RS256'],issuer,audience:aud,subject,
    requiredClaims:['exp','iat','nbf','jti'],maxTokenAge:req.method==='POST'?60:165
  });
  check(typeof h.kid==='string'&&h.kid.length>0&&h.kid.length<=160&&
    !h.jku&&!h.x5u&&!h.jwk&&p.aud===aud&&Number.isSafeInteger(p.exp)&&
    Number.isSafeInteger(p.iat)&&Number.isSafeInteger(p.nbf)&&p.iat<=p.exp&&p.exp-p.iat<=600&&
    typeof p.jti==='string'&&p.jti.length>0&&p.repository===repo&&p.repository_id===repoId&&
    p.repository_owner===owner&&p.repository_owner_id===ownerId&&
    p.repository_visibility==='public'&&p.event_name==='push'&&p.ref===ref&&p.ref_type==='tag'&&
    (!Object.hasOwn(p,'ref_protected')||p.ref_protected==='true'||p.ref_protected===true)&&p.sha===env.COMMIT&&
    p.workflow_ref===path&&p.workflow_sha===env.COMMIT&&
    (!Object.hasOwn(p,'job_workflow_ref')||p.job_workflow_ref===path)&&
    (!Object.hasOwn(p,'job_workflow_sha')||p.job_workflow_sha===env.COMMIT)&&
    p.runner_environment==='github-hosted'&&p.run_attempt==='1'&&whole(p.run_id)&&whole(p.actor_id));
  return 'go014-'+env.TAG.slice(-32)+'-'+p.run_id+'-'+String(n).padStart(2,'0');
}

export async function gateway(req,env,keys=githubKeys,read=fetch){
  try{
    exact(env,['TAG','COMMIT','OWNER_ID','RULESET','IMMEDIATE']);
    const raw=req.headers.get('x-pilot-step'),n=Number(raw);
    check(tagPattern.test(env.TAG)&&revision(env.COMMIT)&&env.OWNER_ID===ownerId&&whole(env.RULESET)&&
      req.url===endpoint(env.TAG)&&['GET','POST'].includes(req.method)&&
      !req.headers.has('cookie')&&!req.headers.has('origin')&&
      String(n)===raw&&Number.isInteger(n)&&n>=1&&n<=18);
    if(req.body){
      check(req.headers.get('content-length')==='0');
      check((await req.body.getReader().read()).done);
    }
    const id=await authorize(req,env,n,keys);
    if(req.method==='POST'){
      await head(env.TAG,env.COMMIT,read,env.RULESET);
      // La unicidad del ID protege la creación. Once reserva el efecto antes de llamar a Night.
      const instance=await env.IMMEDIATE.create({id});
      check(instance.id===id);
      return response({accepted:true});
    }
    const instance=await env.IMMEDIATE.get(id);
    check(instance.id===id);
    const state=await instance.status();
    if(['queued','running'].includes(state.status))return response({pending:true});
    check(state.status==='complete');
    return response(report(state.output,n));
  }catch{return response({accepted:false},403);}
}
export default {fetch:(req,env)=>gateway(req,env)};
