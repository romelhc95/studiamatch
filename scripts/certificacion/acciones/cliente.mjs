import {repo,repoId,ownerId,file,tagPattern,whole,check,head,json,endpoint,audience,report,exact} from './contrato.mjs';
export function context(env,event){
  const tag=env.GITHUB_REF_NAME, ref='refs/tags/'+tag, sha=env.GITHUB_SHA;
  check(env.GITHUB_ACTIONS==='true'&&env.GITHUB_REPOSITORY===repo&&env.GITHUB_REPOSITORY_ID===repoId&&
    env.GITHUB_REPOSITORY_OWNER_ID===ownerId&&String(event.repository?.owner?.id)===ownerId&&
    env.GITHUB_EVENT_NAME==='push'&&env.GITHUB_REF_PROTECTED==='true'&&env.GITHUB_REF_TYPE==='tag'&&
    env.GITHUB_RUN_ATTEMPT==='1'&&whole(env.GITHUB_RUN_ID)&&env.PILOT_RUNNER==='github-hosted'&&
    env.GITHUB_REF===ref&&tagPattern.test(tag)&&env.GITHUB_WORKFLOW_REF===repo+'/'+file+'@'+ref&&
    env.GITHUB_WORKFLOW_SHA===sha&&event.repository?.fork===false&&event.repository?.private===false&&
    event.repository?.full_name===repo&&String(event.repository?.id)===repoId&&
    event.created===true&&event.deleted===false&&event.forced===false&&event.before==='0'.repeat(40)&&
    event.ref===ref&&event.after===sha);
  return {tag,sha};
}
export async function identity(env,aud,send){
  const u=new URL(env.ACTIONS_ID_TOKEN_REQUEST_URL);
  check(u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&!u.hash&&
    u.hostname.endsWith('.actions.githubusercontent.com')&&env.ACTIONS_ID_TOKEN_REQUEST_TOKEN&&
    !u.searchParams.has('audience'));
  u.searchParams.set('audience',aud);
  const token=await json(await send(u.href,{headers:{Authorization:'Bearer '+env.ACTIONS_ID_TOKEN_REQUEST_TOKEN},
    redirect:'error',credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(8000)}));
  check(typeof token.value==='string'&&/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token.value));
  return token.value;
}

export async function run(env,event,publish,{send=fetch,pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))}={}){
  const {tag,sha}=context(env,event);
  await head(tag,sha,send);
  const doneSchools=new Set();
  let last;
  for(let n=1;n<=18;n++){
    async function call(method,jwt){
      return json(await send(endpoint(tag),{method,credentials:'omit',cache:'no-store',redirect:'error',
        headers:{authorization:'Bearer '+jwt,'X-Pilot-Step':String(n)},signal:AbortSignal.timeout(15000)}),512);
    }
    // Un solo POST. Las consultas nunca recrean una instancia.
    const ack=await call('POST',await identity(env,audience(tag,n,'POST'),send));
    exact(ack,['accepted']);check(ack.accepted===true);
    const jwt=await identity(env,audience(tag,n,'GET'),send);
    let done=false;
    for(let poll=0;poll<48;poll++){
      await pause(2500);
      const state=await call('GET',jwt);
      if(state.pending===true){exact(state,['pending']);continue;}
      const row=report(state,n);
      if(!last){
        check(row.operation==='enable'&&!doneSchools.has(row.school));
      }else{
        const sequence={enable:'FG1',FG1:'origin',origin:'FG2',FG2:'FG3',FG3:'disable'};
        check(row.school===last.school&&(row.operation==='disable'||sequence[last.operation]===row.operation));
      }
      if(row.operation==='disable'){doneSchools.add(row.school);last=null;}else last=row;
      check((doneSchools.size===3)===(row.end==='complete'));
      publish(row);
      if(row.end==='complete')return;
      check(row.end==='continue');done=true;
      break;
    }
    check(done);
  }
  check(false);
}
