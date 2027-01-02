import {gap51} from './recovery.mjs';
import {recovery,merge45,tip45,merge48,tip48,base48} from './recovery.mjs';
import {components,promote} from './promotion.mjs';
import {check,repo,repoId,whole,revision,json} from './contrato.mjs';

// El evento solo proporciona el ID. Los elementos de Git se vuelven a leer
// del repositorio fijado. El publicador por entorno recibe únicamente componentes.
export async function verified(runId,env,read=fetch,prior,attempt){
  check(whole(runId)&&['develop','main'].includes(env.BRANCH));
  const target=env.BRANCH==='main'?'production':'certification';

  async function get(path){
    const res=await read('https://api.github.com/repos/'+repo+'/'+path,{
      headers:{'User-Agent':'StudiaMatch-Release',Accept:'application/vnd.github+json'},
      signal:AbortSignal.timeout(6000),redirect:'error',credentials:'omit',cache:'no-store'});
    check(!res.headers.get('link')?.includes('rel="next"'));
    if(res.status!==200)console.warn('Lectura de revisión',res.status);
    return json(res,2097152);
  }
  async function head(branch,shaExpected){
    const r=await get('branches/'+branch);
    if(shaExpected&&r.commit?.sha!==undefined&&r.commit.sha!==shaExpected)console.warn("HEAD distinto del corte");
    check(r.protected===true&&r.name===env.BRANCH&&revision(r.commit.sha));
    return r.commit.sha;
  }
  const r=await get('actions/runs/'+runId);
  check(String(r.id)===runId&&String(r.repository.id)===repoId&&r.repository.full_name===repo&&
    r.head_repository.full_name===repo&&r.path==='.github/workflows/catalogo.yml'&&r.head_branch===env.BRANCH&&
    r.status==='completed'&&r.conclusion==='success'&&r.event==='push'&&r.head_sha===await head(env.BRANCH,r.head_sha));
  const sha=r.head_sha;
  if(attempt!==undefined){
    check(target==='certification'&&Number.isSafeInteger(r.run_attempt)&&r.run_attempt>0&&
      (attempt===null||attempt===r.run_attempt)&&String(r.head_repository.id)===repoId);
    const list=await get('actions/runs/'+runId+'/attempts/'+r.run_attempt+'/jobs?per_page=100');
    const jobs=list.jobs;
    check(list.total_count===2&&jobs.length===2&&jobs[0].id!==jobs[1].id&&
      ['catalogo-ci','migraciones-free'].every(name=>jobs.some(j=>j.name===name))&&
      jobs.every(j=>Number.isSafeInteger(j.id)&&j.id>0&&j.run_id===r.id&&j.head_sha===sha&&
        j.run_attempt===r.run_attempt&&j.status==='completed'&&j.conclusion==='success'));
  }
  async function reviewed(sha,number){
    const pr=await get('pulls/'+number);
    check(pr.number===number&&pr.merged===true&&pr.merge_commit_sha===sha&&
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
    const files=await get('pulls/'+pr.number+'/files?per_page=100');
    check(files.length>0&&files.length===pr.changed_files);
    return {files,pr};
  }
  const refs=await get('commits/'+sha+'/pulls?per_page=100');
  const prs=refs.filter(p=>p.merge_commit_sha===sha&&p.merged_at&&p.base.ref===env.BRANCH&&p.base.repo.full_name===repo);
  check(prs.length===1&&Number.isSafeInteger(prs[0].number));
  const commit=await get('git/commits/'+sha);
  check(commit.sha===sha&&[1,2].includes(commit.parents.length));
  const before=commit.parents[0].sha;
  check(revision(commit.tree.sha)&&revision(before)&&sha!==before);
  const current={commit,before,...await reviewed(sha,prs[0].number)};
  if(attempt!==undefined){
    const {pr}=current;
    check(before===prior&&commit.parents.length===2&&commit.parents[1].sha===pr.head.sha&&
      pr.base.sha===before&&pr.head.repo.full_name===repo&&
      components('develop',current.files.flatMap(f=>f.previous_filename?[f.previous_filename,f.filename]:[f.filename])).join(',')==='flows');
  }
  if(target==='certification'&&[merge48,gap51.merge].includes(before)&&prior!==before){
    const modern=before===gap51.merge;
    const {base,tip,ci:id}=modern?gap51:{base:base48,tip:tip48,ci:52899401500};
    const number=modern?51:48;
    const {pr}=current;
    check(prior===base&&pr.number>number&&pr.head.repo.full_name===repo&&pr.base.sha===before&&
      commit.parents.length===2&&commit.parents[1].sha===pr.head.sha&&r.run_attempt===1);
    const ci=await get('actions/runs/'+id);
    check(ci.id===id&&ci.path===r.path&&ci.conclusion==='success'&&ci.run_attempt===1&&
      ci.repository.full_name===repo&&ci.head_repository.full_name===repo&&String(ci.repository.id)===repoId&&
      String(ci.head_repository.id)===repoId&&ci.event==='push'&&ci.head_branch==='develop'&&
      ci.head_sha===before&&ci.status==='completed');
    const old=await reviewed(before,number);
    check(old.pr.head.sha===tip&&old.pr.head.repo.full_name===repo&&old.pr.base.sha===base&&
      old.files.some(f=>f.filename==='scripts/certificacion/acciones/'+(modern?'prepare':'routine-gateway')+'.mjs'));
    return {target,sha,commit,before:prior,files:old.files.concat(current.files),pr,r,head};
  }
  if(target==='certification'&&before===merge45){
    const {commit,pr}=current;
    check(recovery(before,prior)&&pr.number>45&&commit.parents.length===2&&
      commit.parents[1].sha===pr.head.sha&&pr.head.repo.full_name===repo&&pr.base.sha===merge45);
    const ci=await get('actions/runs/52861277938');
    check(ci.id===52861277938&&ci.run_attempt===1&&ci.repository.full_name===repo&&
      ci.head_repository.full_name===repo&&String(ci.repository.id)===repoId&&
      ci.path===r.path&&ci.event==='push'&&ci.head_branch==='develop'&&ci.head_sha===merge45&&
      ci.status==='completed'&&ci.conclusion==='success');
    const old=await reviewed(merge45,45);
    check(old.pr.head.sha===tip45&&old.pr.head.repo.full_name===repo&&
      old.files.length===80&&components('develop',old.files.map(f=>f.filename)).join(',')==='database,services,flows,admin,pages');
    return {target,sha,commit,before:prior,files:old.files.concat(current.files),pr,r,head};
  }
  return {target,sha,...current,r,head};
}
export async function receive(runId,env,read=fetch){
  const publisher=env.PUBLISHER;
  const prior=await publisher.previous(await publisher.target());
  const {target,sha,commit,before,files,pr,r,head}=await verified(runId,env,read,prior,env.stageAttempt);
  check(await publisher.target()===target&&await publisher.previous(target)===before);
  if(target==='certification'){
    if(await publisher.preflight({target,sha,tree:commit.tree.sha,before},runId,components(env.BRANCH,files.flatMap(f=>f.previous_filename?[f.previous_filename,f.filename]:[f.filename])),commit.parents[0].sha)===false)return [];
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
