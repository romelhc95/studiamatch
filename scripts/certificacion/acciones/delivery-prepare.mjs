// Perfiles efímeros por corte y descriptores persistentes de montaje.
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {groups} from './delivery.mjs';
import {check,exact} from './contrato.mjs';

// Montaje único. Políticas verificadas de forma independiente.
export function installation({account,workers,policies}){
  exact(workers,Object.values(groups).flat());
  exact(policies,Object.keys(workers));
  check(Object.values(policies).every(p=>/^[a-f0-9]{64}$/.test(p)));
  const ids=Object.values(workers);
  check(/^[a-f0-9]{32}$/.test(account)&&new Set(ids).size===ids.length&&ids.every(x=>typeof x==='string'&&
    /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(x)));
  return Object.keys(groups).map(component=>({
    name:'sm-cert-delivery-'+component,main:'delivery-'+component+'.mjs',compatibility_date:'2026-10-19',
    compatibility_flags:['nodejs_compat','fetch_redirect_error'],workers_dev:false,preview_urls:false,routes:[],triggers:{crons:[]},
    vars:{COMPONENT:component,ACCOUNT:account,
      POLICIES:JSON.stringify(Object.fromEntries(groups[component].map(k=>[k,policies[k]]))),
      WORKERS:JSON.stringify(Object.fromEntries(
      groups[component].map(k=>[k,workers[k]])))}
  }));
}

if(process.argv[1]===fileURLToPath(import.meta.url)){
  try{
    const [input,modules,out]=process.argv.slice(2);
    check(process.argv.length===5);
    const profiles=installation(JSON.parse(readFileSync(input)));
    mkdirSync(out,{mode:0o700});
    for(const config of profiles){
      writeFileSync(join(out,config.name+'.json'),JSON.stringify(config),{mode:0o600,flag:'wx'});
      writeFileSync(join(out,config.main),readFileSync(join(modules,config.main)),{mode:0o600,flag:'wx'});
    }
  }catch{console.error('Preparación privada detenida. No usar resultados parciales.');process.exitCode=1;}
}
