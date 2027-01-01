import {Buffer} from 'node:buffer';
import {phaseVersion,policyPin,workerId,groups,digest,settings,script} from './delivery.mjs';
import {check,exact,json,revision} from './contrato.mjs';

const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(x);
export {policyPin} from './delivery.mjs';
function inherit(b,version,sha,worker){
  const {name,type}=b;
  if(type==='secret_text'){
    check(!('text' in b)&&!('value' in b));
    return {name,type:'inherit',version_id:version};
  }
  if(type==='plain_text')return {name,type,text:name==='COMMIT'?sha:b.text};
  if(type==='service'){
    check((b.environment??'production')==='production');
    if(name==='CERT_ENGINE'){
      check(['routine-gateway','dispatch'].includes(worker)&&b.entrypoint==='Engine'&&b.service===script('custody'));
      return {name,type,service:b.service,entrypoint:'Engine'};
    }
    check(!b.entrypoint);
    return {name,type,service:b.service};
  }
  check(type==='durable_object_namespace'&&name==='ADMIN_SESSIONS'&&b.class_name==='AdminSession');
  return {name,type,class_name:b.class_name};
}

export async function inventory(env,order,artifacts,upload=false,read=fetch,until){
  const {COMPONENT:component,ACCOUNT:account}=env;
  const names=groups[component],workers=JSON.parse(env.WORKERS),policies=JSON.parse(env.POLICIES);
  check(component!=='database'&&order.target==='certification'&&revision(order.sha)&&revision(order.before)&&
    revision(order.tree)&&/^[a-f0-9]{32}$/.test(account));
  exact(artifacts,names);exact(workers,names);exact(policies,names);
  const {sha,before}=order,records={},modules={};
  for(const name of names){
    const worker=workers[name],root='https://api.cloudflare.com/client/v4/accounts/'+account+'/workers/';
    check(workerId(worker));
    const credential=upload?env.EDITOR:env.CF_READ_TOKEN;
    check(!env.CF_STAGE_TOKEN&&!env.CF_DELIVERY_TOKEN&&(upload?env.ACT==='stage'&&!env.CF_READ_TOKEN:!env.EDITOR&&!env.ACT));
    check(typeof credential==='string'&&credential.length>0);
    async function api(path,body){
      if(body)check(upload&&Date.now()<until);
      const url=root+path;
      const r=await read(url,{method:body?'POST':'GET',credentials:'omit',redirect:'error',cache:'no-store',
        signal:AbortSignal.timeout(15000),headers:{Authorization:'Bearer '+credential,'Content-Type':'application/json'},
        body:body&&JSON.stringify(body)});
      check(r.url===url&&!r.redirected);
      const response=await json(body&&r.status===201?new Response(r.body):r,6500000);
      check(response.success===true&&response.errors?.length===0&&response.result);
      return response.result;
    }
    const path='workers/'+worker;
    const identity=await api(path);
    check(identity.name===script(name)&&identity.id===worker&&identity.subdomain.previews_enabled===false&&
      (identity.account_id??account)===account);
    async function active(){
      const d=(await api('scripts/'+script(name)+'/deployments')).deployments[0];
      check(uuid(d.id)&&d.versions.length===1&&d.versions[0].percentage===100&&uuid(d.versions[0].version_id));
      return d.versions[0].version_id;
    }
    async function detail(id,candidate=false){
      const v=phaseVersion(name,await api(path+'/versions/'+id+'?include=modules'),candidate);
      check(v.id===id&&(v.worker_id??worker)===worker&&(v.account_id??account)===account&&
        Array.isArray(v.compatibility_flags)&&v.compatibility_flags.includes('fetch_redirect_error')&&v.compatibility_date==='2026-10-19'&&v.main_module===name+'.mjs'&&v.modules.length===1&&
        v.modules[0].name===v.main_module&&v.modules[0].content_type==='application/javascript+module'&&
        await policyPin(name,v)===policies[name]);
      return v;
    }
    const previous=await active(),v=await detail(previous);
    const bytes=Buffer.from(artifacts[name].data,'base64'),sha256=await digest(bytes);
    check(bytes.length>500&&bytes.length<=4000000&&sha256===artifacts[name].sha256);
    const bytesHash=v=>digest(Buffer.from(v.modules[0].content_base64,'base64'));
    const oldHash=await bytesHash(v);
    const gateway=name==='routine-gateway';
    if(gateway)check(v.bindings.filter(b=>b.name==='COMMIT').length===1&&
      v.bindings.find(b=>b.name==='COMMIT').text===before);
    const changed=gateway||sha256!==oldHash;

    const bindings=v.bindings.map(b=>inherit(b,previous,sha,name));
    const body={main_module:v.main_module,compatibility_date:v.compatibility_date,compatibility_flags:v.compatibility_flags,
      bindings,modules:[{name:v.main_module,content_type:'application/javascript+module',content_base64:bytes.toString('base64')}]};
    records[name]={worker,previous,sha256,oldHash,changed};
    if(upload)check(upload[name].worker===worker&&upload[name].changed===changed&&upload[name].previous===previous&&upload[name].oldHash===oldHash&&upload[name].sha256===sha256);
    modules[name]=async()=>{
      check(await active()===previous);
      let version=previous,metadata=v;
      if(changed){

        const ack=await api(path+'/versions?deploy=false',body);
        check(uuid(ack.id)&&ack.id!==previous);
        version=ack.id;

        metadata=await detail(version,true);
        check(await bytesHash(metadata)===sha256&&await active()===previous);
        if(gateway)check(metadata.bindings.find(b=>b.name==='COMMIT')?.text===sha);
      }
      return {worker,previous,version,sha256,settings:await digest(settings(metadata))};
    };
  }
  if(!upload)return records;
  const result={};
  for(const name of names)result[name]=await modules[name]();
  return result;
}
