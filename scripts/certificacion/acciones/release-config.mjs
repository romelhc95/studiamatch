import {check,revision} from './contrato.mjs';
import {fileURLToPath} from 'node:url';

// Crear el descriptor junto al paquete compilado. Ningún valor de cuenta.
export function descriptor(branch,head,pin){
  check(['develop','main'].includes(branch)&&revision(head));
  const cert=branch==='develop',prefix=cert?'sm-cert':'sm-pro';
  const bindings=['database','services','flows','admin'];
  if(!cert)bindings.push('pages');
  return {
    name:prefix+'-release',main:'release.mjs',compatibility_date:'2026-10-19',
    workers_dev:false,preview_urls:false,triggers:{crons:[cert?'*/3 * * * *':'*/5 * * * *']},
    vars:{BRANCH:branch,TARGET:cert?'certification':'production',INITIAL_HEAD:head,...cert?{PIPELINE_SHA256:pin}:{}},
    compatibility_flags:['nodejs_compat','fetch_redirect_error'],
    durable_objects:{bindings:[{name:'LEDGER',class_name:'ReleaseLedger'}]},
    migrations:[{tag:'release-v1',new_sqlite_classes:['ReleaseLedger']}],
    services:bindings.flatMap(name=>
      (!cert||name==='database'?['delivery']:['delivery','stage','activate']).map(act=>({
        binding:((act==='delivery'?'':act+'_')+name).toUpperCase(),service:prefix+'-'+act+'-'+name
      }))),
    routes:cert?[{pattern:'release-cert.studiamatch.com',custom_domain:true}]:[]
  };
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
  check(process.argv[2]==='develop'?process.argv.length===5&&/^[a-f0-9]{64}$/.test(process.argv[4]):process.argv.length===4);
  console.log(JSON.stringify(descriptor(process.argv[2],process.argv[3],process.argv[4]),null,2));
}
