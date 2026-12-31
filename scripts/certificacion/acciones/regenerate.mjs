import {gap51} from './recovery.mjs';
import {check,json,repo,repoId,revision,whole} from './contrato.mjs';
import {merge48,base48} from './recovery.mjs';
import {verified} from './receiver.mjs';

const workflow='.github/workflows/entrega-cert.yml';
const step='Depositar bytes sin ejecutar código del paquete';

// No basta que el run haya fallado. GitHub debe acreditar que no inició el POST.
export async function missed({sha,run},get){
  check(revision(sha)&&whole(run));
  const list=await get('actions/workflows/entrega-cert.yml/runs?head_sha='+sha+'&per_page=100');
  const rows=list.workflow_runs;
  check(rows.length===list.total_count&&rows.length>=2&&rows.length<=100&&
    new Set(rows.map(r=>r.id)).size===rows.length&&rows.every(r=>Number.isSafeInteger(r.id)&&r.id>0&&
      Number.isSafeInteger(r.run_number)&&r.run_number>0&&r.path===workflow&&r.head_sha===sha&&r.head_branch==='develop'&&
      r.repository.full_name===repo&&String(r.repository.id)===repoId&&
      r.head_repository.full_name===repo&&String(r.head_repository.id)===repoId));
  const current=rows.find(r=>String(r.id)===run),push=rows.filter(r=>r.event==='push');
  check(current?.event==='workflow_dispatch'&&current.run_attempt===1&&push.length===1&&
    push[0].run_number<current.run_number&&new Set(rows.map(r=>r.run_number)).size===rows.length);
  // Una petición manual posterior no puede invalidar la anterior. Solo
  // examinar intentos anteriores, dentro del presupuesto de lecturas.
  check(rows.filter(r=>r.run_number<current.run_number).length<=5);
  for(const r of rows){
    if(r===current||r.event==='workflow_dispatch'&&r.run_number>current.run_number)continue;
    check((r===push[0]||r.event==='workflow_dispatch')&&r.run_attempt===1&&
      r.status==='completed'&&r.conclusion==='failure');
    const {jobs,total_count}=await get('actions/runs/'+r.id+'/attempts/1/jobs?per_page=100');
    check(total_count===2&&jobs.length===2&&jobs.every(j=>j.run_id===r.id&&j.head_sha===sha&&j.status==='completed'));
    const build=jobs.find(j=>j.name==='build'),deposit=jobs.find(j=>/^deposit-(?:[a-f0-9]{64})?$/.test(j.name));
    check(build&&deposit);
    if(build.conclusion==='failure'&&deposit.conclusion==='skipped'&&!deposit.steps?.length)continue;
    check(build.conclusion==='success'&&deposit.conclusion==='failure');
    const post=deposit.steps.filter(s=>s.name===step);
    check(post.length===1&&post[0].conclusion==='skipped'&&
      deposit.steps.some(s=>['Descargar paquete del intento','Obtener identidad sin enviar'].includes(s.name)&&s.conclusion==='failure'&&s.number<post[0].number));
  }
}

// Solo en el runner de build, antes de instalar dependencias o solicitar identidad.
export async function manual(env,parent,parentTree,tree,read=fetch){
  const {GITHUB_SHA:sha,GITHUB_RUN_ID:run}=env;
  check(env.GITHUB_EVENT_NAME==='workflow_dispatch'&&env.GITHUB_REF==='refs/heads/develop'&&
    env.GITHUB_RUN_ATTEMPT==='1'&&env.GITHUB_REF_PROTECTED==='true'&&env.GITHUB_REPOSITORY===repo&&
    [parent,parentTree,tree].every(revision));
  const request=url=>read(url,{headers:{'User-Agent':'StudiaMatch-Release'},redirect:'error',
    credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(6000)});
  const get=async path=>{
    const res=await request('https://api.github.com/repos/'+repo+'/'+path);
    check(!res.headers.get('link')?.includes('rel="next"'));
    return json(res,2097152);
  };
  await missed({sha,run},get);
  const ci=await get('actions/workflows/catalogo.yml/runs?event=push&status=success&per_page=1&branch=develop');
  const prior=parent===gap51.merge?gap51.base:parent===merge48?base48:parent;
  const priorTree=parent===gap51.merge?gap51.baseTree:parent===merge48?'4075d849200cdf6c5b8979c68331ea43d454cb56':parentTree;
  const cut=await verified(String(ci.workflow_runs[0].id),{BRANCH:'develop'},read,prior);
  check(cut.sha===sha&&cut.commit.tree.sha===tree&&cut.commit.parents[0].sha===parent&&cut.before===prior&&
    cut.commit.parents.length===2&&cut.commit.parents[1].sha===cut.pr.head.sha&&
    cut.pr.head.repo.full_name===repo&&cut.pr.base.sha===parent);
  const gate=await request('https://release-cert.studiamatch.com/ready/'+prior+'/'+priorTree);
  check(gate.status===204&&!gate.redirected);
}
