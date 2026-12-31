import {waitClosed} from './wait-close.mjs';
import {repo,repoId,ownerId,check,whole,revision,json} from './contrato.mjs';
import {identity} from './cliente.mjs';
import {appendFileSync} from 'node:fs';
const e=process.env, station=process.argv[2];
try{
  const main=e.GITHUB_REF==='refs/heads/main', branch=main?'main':'develop';
  check(['FG1','FG2','FG3'].includes(station)&&e.GITHUB_ACTIONS==='true'&&e.GITHUB_REPOSITORY===repo&&
    e.GITHUB_REPOSITORY_ID===repoId&&e.GITHUB_REPOSITORY_OWNER_ID===ownerId&&e.GITHUB_RUN_ATTEMPT==='1'&&
    e.GITHUB_REF==='refs/heads/'+branch&&e.GITHUB_REF_PROTECTED==='true'&&e.GITHUB_EVENT_NAME==='workflow_dispatch'&&
    whole(e.GITHUB_RUN_ID)&&revision(e.GITHUB_SHA)&&e.GITHUB_WORKFLOW_SHA===e.GITHUB_SHA);
  const host=main?'flujos':'flujos-cert';
  async function send(n){
    const jwt=await identity(e,'urn:studiamatch:flows:'+branch+':'+station+':'+n,fetch);
    return json(await fetch('https://'+host+'.studiamatch.com/'+station+'/'+n,{
      method:'POST',headers:{'User-Agent':'StudiaMatch-Actions-Flows/1.0',Authorization:'Bearer '+jwt},redirect:'error',credentials:'omit',cache:'no-store',
      signal:AbortSignal.timeout(25000)}),256);
  }
  for(let n=1;n<=100;n++){
    const row=await send(n);
    if(row.state==='joined'){
      check(n===1&&row.wait===0);
      console.log(station+' · incorporado, esperando cierre');
      await waitClosed(async()=> (await send('watch')).state);
      appendFileSync(e.GITHUB_STEP_SUMMARY,'- '+station+' · cierre compartido confirmado\n');
      break;
    }
    check(['recorded','hold','qualified','review','retired','current','date_changed','idle','outside'].includes(row.state)
      &&Number.isInteger(row.wait)&&row.wait>=0&&row.wait<=86400);
    const terminal=n===100&&!['idle','outside'].includes(row.state);
    check(terminal?row.closed===true:row.closed===undefined);
    const line=station+' · '+n+' · '+row.state+(terminal?' · cierre por límite confirmado':'');
    console.log(line);
    appendFileSync(e.GITHUB_STEP_SUMMARY,'- '+line+'\n');
    if(terminal||['idle','outside'].includes(row.state))break;
    if(row.wait>60)throw Error();
    await new Promise(done=>setTimeout(done,row.wait*1000));
  }
}catch{console.error('Flujo detenido. Revisar los recibos privados antes de continuar.');process.exitCode=1;}
