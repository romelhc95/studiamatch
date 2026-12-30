// Para el receptor de CI bajo custodia. El repositorio aporta código y pruebas,
// nunca credenciales de publicación. El receptor vuelve a leer los metadatos.
import {check,repo,repoId,revision,whole} from './contrato.mjs';

export function components(branch,paths){
  check(['develop','main'].includes(branch)&&Array.isArray(paths)&&paths.length);
  // La audiencia OIDC exige el HEAD incluso cuando solo cambió documentación.
  const changed=new Set(['flows']);
  for(const file of paths){
    check(typeof file==='string'&&!file.startsWith('/')&&!file.includes('..'));
    if(/^(tests\/|docs\/|\.github\/)|\.md$/.test(file))continue;
    if(file.startsWith('db/')){
      if(file.startsWith('db/certificacion/')&&branch==='main')continue;
      changed.add('database');
    }else if(file.startsWith('admin/')){
      changed.add('admin');changed.add('services');
    }else if(file.startsWith('web/')){
      changed.add('pages');changed.add('services');
    }else if(file.startsWith('scripts/certificacion/acciones/'))changed.add('flows');
    else if(file.startsWith('scripts/certificacion/')){
      changed.add('flows');changed.add('services');
    }else throw Error('Cambios sin clasificación de entrega');
  }
  if(changed.has('services'))changed.add('flows');
  return ['database','services','flows','admin','pages'].filter(x=>changed.has(x));
}

export async function promote(runId,ports){
  check(whole(runId));
  const r=await ports.completed(runId);
  check(r.id===runId&&r.repository===repo&&r.repositoryId===repoId&&r.event==='push'&&
    r.workflow==='.github/workflows/catalogo.yml'&&r.result==='success'&&r.protected===true&&
    revision(r.sha)&&revision(r.before)&&r.sha!==r.before&&revision(r.tree)&&
    r.mergeSha===r.sha&&r.base===r.branch&&r.review==='APPROVED'&&r.merged===true);
  const target=r.branch==='develop'?'certification':'production';
  check(ports.target===target);
  const list=components(r.branch,await ports.changed(r.before,r.sha));
  const effects=[];
  for(const component of list){
    // Pages Free ya compila desde Git y espera el cierre del diario.
    if(component==='pages'&&target==='certification')continue;
    check(await ports.head(r.branch)===r.sha);
    const request={component,target,sha:r.sha,tree:r.tree,before:r.before};
    // El receptor reserva de forma durable por destino, commit y componente.
    // Un acuse perdido no autoriza una segunda publicación.
    check(await ports.reserve(request)===true);
    await ports.publish(request);
    const got=await ports.effective(target,component);
    check(got.sha===r.sha&&got.tree===r.tree&&got.target===target&&got.component===component&&(component!=='flows'||got.gatewaySha===r.sha));
    effects.push(component);
  }
  return effects;
}
