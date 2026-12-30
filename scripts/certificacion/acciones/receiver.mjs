import {components,promote} from './promotion.mjs';
import {check,repo,repoId,whole,revision,json} from './contrato.mjs';

// El evento solo proporciona el ID. Los elementos de Git se vuelven a leer
// del repositorio fijado. El publicador por entorno recibe únicamente componentes.
export async function verified(runId,env,read=fetch){
  check(whole(runId)&&['develop','main'].includes(env.BRANCH));
  const target=env.BRANCH==='main'?'production':'certification';

  async function get(path){
    const res=await read('https://api.github.com/repos/'+repo+'/'+path,{
      headers:{'User-Agent':'StudiaMatch-Release',Accept:'application/vnd.github+json'},
      signal:AbortSignal.timeout(6000),redirect:'error',credentials:'omit',cache:'no-store'});
    check(!res.headers.get('link')?.includes('rel="next"'));
    return json(res,2097152);
  }
  async function head(branch){
    const r=await get('branches/'+branch);
    check(r.protected===true&&r.name===env.BRANCH&&revision(r.commit.sha));
    return r.commit.sha;
  }
  const r=await get('actions/runs/'+runId);
  check(String(r.id)===runId&&String(r.repository.id)===repoId&&r.repository.full_name===repo&&
    r.head_repository.full_name===repo&&r.path==='.github/workflows/catalogo.yml'&&r.head_branch===env.BRANCH&&
    r.status==='completed'&&r.conclusion==='success'&&r.event==='push'&&r.head_sha===await head(env.BRANCH));
  const sha=r.head_sha;
  const refs=await get('commits/'+sha+'/pulls?per_page=100');
  const prs=refs.filter(p=>p.merge_commit_sha===sha&&p.merged_at&&p.base.ref===env.BRANCH&&p.base.repo.full_name===repo);
  check(prs.length===1&&Number.isSafeInteger(prs[0].number));
  const pr=await get('pulls/'+prs[0].number);
  check(pr.number===prs[0].number&&pr.merged===true&&pr.merge_commit_sha===sha&&
    pr.base.ref===env.BRANCH&&pr.base.repo.full_name===repo&&pr.merged_at);
  const reviews=await get('pulls/'+pr.number+'/reviews?per_page=100');
  const latest=new Map();
  for(const review of reviews){
    if(['APPROVED','DISMISSED','CHANGES_REQUESTED'].includes(review.state))
      latest.set(review.user.id,review);
  }
  const valid=[...latest.values()];
  check(!valid.some(x=>x.state==='CHANGES_REQUESTED')&&valid.some(x=>x.state==='APPROVED'&&
    x.commit_id===pr.head.sha&&revision(x.commit_id)&&x.user.id!==pr.user.id&&
    ['MEMBER','OWNER','COLLABORATOR'].includes(x.author_association)&&Date.parse(x.submitted_at)<=Date.parse(pr.merged_at)));
  const commit=await get('git/commits/'+sha);
  check(commit.sha===sha&&[1,2].includes(commit.parents.length));
  const before=commit.parents[0].sha;

  const files=await get('pulls/'+pr.number+'/files?per_page=100');
  check(files.length>0&&files.length===pr.changed_files);
  check(revision(commit.tree.sha)&&revision(before)&&sha!==before);
  return {target,sha,commit,before,files,pr,r,head};
}
export async function receive(runId,env,read=fetch){
  const {target,sha,commit,before,files,pr,r,head}=await verified(runId,env,read);
  const publisher=env.PUBLISHER;
  check(await publisher.target()===target&&await publisher.previous(target)===before);
  if(target==='certification'){
    if(await publisher.preflight({target,sha,tree:commit.tree.sha,before},runId,components(env.BRANCH,files.flatMap(f=>f.previous_filename?[f.previous_filename,f.filename]:[f.filename])))===false)return [];
  }
  const published=await promote(runId,{
    target,head,completed:()=>({id:runId,repository:repo,repositoryId:repoId,event:r.event,workflow:r.path,
      result:r.conclusion,protected:true,sha,before,tree:commit.tree.sha,branch:env.BRANCH,
      mergeSha:pr.merge_commit_sha,base:pr.base.ref,review:'APPROVED',merged:true}),
    changed:()=>files.flatMap(f=>f.previous_filename?[f.previous_filename,f.filename]:[f.filename]),
    reserve:request=>publisher.reserve(request),publish:request=>publisher.publish(request),
    effective:(scope,component)=>publisher.effective(scope,component)
  });
  check(await head(env.BRANCH)===sha);
  await publisher.complete(before,sha,commit.tree.sha,published);
  return published;
}

// Único sondeo programado. La lectura previa evita entregar dos veces.
export async function latest(env,read=fetch){
  check(['main','develop'].includes(env.BRANCH));
  const url='https://api.github.com/repos/'+repo+'/actions/workflows/catalogo.yml/runs?event=push&status=success&per_page=1&branch='+env.BRANCH;
  const value=await json(await read(url,{headers:{'User-Agent':'StudiaMatch-Release'},
    signal:AbortSignal.timeout(6000),redirect:'error',credentials:'omit',cache:'no-store'}),131072);
  const run=value.workflow_runs[0];
  if(!run||await env.PUBLISHER.previous(env.BRANCH==='main'?'production':'certification')===run.head_sha)return [];
  return receive(String(run.id),env,read);
}
