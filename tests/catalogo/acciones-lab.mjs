import {register,createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {randomUUID,generateKeyPairSync} from 'node:crypto';
import assert from 'node:assert/strict';
import {run} from '../../scripts/certificacion/acciones/cliente.mjs';
import {gateway} from '../../scripts/certificacion/acciones/pasarela.mjs';
import {file,repo,repoId,endpoint,audience} from '../../scripts/certificacion/acciones/contrato.mjs';
import {nextCommand,hash} from '../../scripts/certificacion/night.mjs';
const local=createRequire(new URL('../../scripts/certificacion/acciones/package.json',import.meta.url));
const {SignJWT,exportJWK,createLocalJWKSet}=await import(pathToFileURL(local.resolve('jose')));
const loader=`export async function resolve(s,c,next){
 if(s!=='cloudflare:workers')return next(s,c);
 const src='export class DurableObject {constructor(ctx,env){this.ctx=ctx;this.env=env}};export class WorkflowEntrypoint extends DurableObject{}';
 return {shortCircuit:true,url:'data:text/javascript,'+encodeURIComponent(src)};
}`;
register('data:text/javascript,'+encodeURIComponent(loader));
const {Once,Immediate,tagFor}=await import('../../scripts/certificacion/acciones/pulso.mjs');
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const keys=createLocalJWKSet({keys:[{...await exportJWK(publicKey),kid:'lab',alg:'RS256'}]});

export function example(){
  const cases=['ecommerce','spa_js_heavy','traditional_ssr'].map((type,i)=>{
    const institution=randomUUID();
    const recipe=JSON.stringify(['profile-v1',{institution,reader:{type},url:'https://case'+i+'.invalid/detail',course:randomUUID(),edition:String(i+1)}]);
    return {institution,recipe,extractor:hash(recipe),pair:hash(institution)};
  });
  const now=Date.now();
  return {mode:'now',state:'running',starts:new Date(now).toISOString(),ends:new Date(now+14400000).toISOString(),
    digest:hash(randomUUID()),operator:hash('operator'),verifier:hash('verifier'),human:hash('admin'),target:hash('target'),
    history:[],cases,active:0,steps:0};
}
function record(plan){
  const doc=nextCommand(plan), q=doc.order??doc, action=doc.action??(doc.kind==='origin'?'origin':q.station);
  const item=plan.cases.find(x=>x.institution===q.institution);
  const row={ref:randomUUID(),institution:item.institution,action,recorded:true,consumed:new Date().toISOString(),
    digest:hash(JSON.stringify(doc))};
  if(action==='enable')plan.active=1;
  if(action==='FG1')row.source=randomUUID();
  if(action==='FG2'&&item!==plan.cases[0]){
    const {course:id,edition,url}=JSON.parse(item.recipe)[1];
    const times={round:randomUUID(),at:(Date.now()-1000)*1000,until:Date.parse(plan.ends)*1000};
    row.grant={id,edition,url,initial:{...times,capture:randomUUID(),http:200,rawHash:hash('row')},
      decision:{...times,approval:randomUUID(),digest:hash('decision'),publication:'approved'}};
  }
  if(action==='disable')plan.active=0;
  plan.history.push(row);plan.steps++;
  if(plan.history.filter(r=>r.action==='disable').length===3)plan.state='closed';
  return 'RECORDED';
}
export function lab(plan=example(),ports={}){
  const sha='a'.repeat(40),tag=tagFor(plan.digest,sha),ref='refs/tags/'+tag, workflow=repo+'/'+file+'@'+ref;
  const env={GITHUB_ACTIONS:'true',GITHUB_REPOSITORY:repo,GITHUB_REPOSITORY_ID:repoId,GITHUB_REPOSITORY_OWNER_ID:'18040405',GITHUB_EVENT_NAME:'push',GITHUB_REF_PROTECTED:'true',
    GITHUB_REF_TYPE:'tag',GITHUB_RUN_ATTEMPT:'1',GITHUB_RUN_ID:'28',PILOT_RUNNER:'github-hosted',
    GITHUB_REF:ref,GITHUB_REF_NAME:tag,GITHUB_SHA:sha,GITHUB_WORKFLOW_REF:workflow,GITHUB_WORKFLOW_SHA:sha,
    ACTIONS_ID_TOKEN_REQUEST_URL:'https://lab.actions.githubusercontent.com/test',ACTIONS_ID_TOKEN_REQUEST_TOKEN:randomUUID()};
  const event={repository:{fork:false,private:false,full_name:repo,id:Number(repoId),owner:{id:18040405}},created:true,deleted:false,forced:false,
    before:'0'.repeat(40),ref,after:sha};
  const results=[],store=new Map(),instances=new Map(),stat={calls:0,posted:0,tokens:0,gets:0},opts={};
  const signal={NIGHT:plan.digest,COMMIT:sha,
    WITNESS:{read:async pin=>ports.read?ports.read(pin):structuredClone(plan)},
    COORDINATOR:{async advance(...args){
      assert.equal(args.length,0);stat.calls++;
      const outcome=ports.runner?await ports.runner.advance():record(plan);
      if(opts.unconfirmed)plan.history.at(-1).recorded=false;
      if(opts.cut)throw Error();
      return outcome;
    }},
    ONCE:{idFromName:()=>1,getByName:()=>new Once({id:1,storage:{
      transactionSync:f=>f(),sync:async()=>{},kv:{get:k=>store.get(k),put:(k,v)=>store.set(k,v)}
    }},signal)}};
  const immediate=new Immediate({},signal);
  const step={do(name,options,f){assert.equal(options.retries.limit,0);return f({attempt:opts.attempt??1});}};
  const binding={
    async create({id,...extra}){
      assert.deepEqual(extra,{});
      if(instances.has(id))throw Error();
      instances.set(id,null);
      const output=await immediate.run({instanceId:id},step);
      instances.set(id,{id,status:async()=>{
        stat.gets++;
        if(opts.delay)return {status:'running'};
        if(opts.moved)opts.branch='0'.repeat(40);
        return {status:'complete',output};
      }});
      return {id};
    },
    async get(id){return instances.get(id);}
  };
  const config={TAG:tag,COMMIT:sha,OWNER_ID:'18040405',RULESET:'112',IMMEDIATE:binding};
  const api=async url=>{
    const root='https://api.github.com/repos/'+repo;
    if(url===root+'/rulesets/112')return Response.json({id:112,source:repo,source_type:'Repository',
      target:'tag',enforcement:'active',conditions:{ref_name:{include:['refs/tags/cert-fg-014-*'],exclude:[]}},
      rules:['creation','update','deletion'].map(type=>({type})),...opts.rules});
    if(url===root+'/branches/develop')return Response.json({name:'develop',protected:!opts.open,commit:{sha:opts.branch??sha}});
    assert.equal(url,root+'/git/ref/tags/'+tag);
    return Response.json({ref,object:{type:opts.type??'commit',sha}});
  };
  async function token(aud,change={}){
    const now=Math.floor(Date.now()/1000);
    return new SignJWT({iss:'https://token.actions.githubusercontent.com',aud,iat:now,nbf:now-1,exp:now+300,jti:randomUUID(),
      sub:'repo:romelhc95@18040405/studiamatch@1510608913:ref:'+ref,
      repository:repo,repository_id:repoId,repository_owner:'romelhc95',repository_owner_id:'18040405',
      repository_visibility:'public',event_name:'push',ref,ref_type:'tag',ref_protected:'true',sha,workflow_ref:workflow,
      workflow_sha:sha,runner_environment:'github-hosted',run_attempt:'1',run_id:'28',actor_id:'111',...change})
      .setProtectedHeader({alg:'RS256',kid:'lab'}).sign(privateKey);
  }
  const route=req=>gateway(req,config,keys,api);
  async function send(url,init){
    if(url.startsWith('https://api.github.com/'))return api(url);
    if(url.startsWith('https://lab.actions.githubusercontent.com/test?')){
      stat.tokens++;return Response.json({value:await token(new URL(url).searchParams.get('audience'))});
    }
    assert.equal(url,endpoint(tag));
    assert.equal(init.redirect,'error');
    if(init.method==='POST')stat.posted++;
    const res=await route(new Request(url,init));
    if(opts.lost)throw Error();
    return res;
  }
  async function call(n,change={},bad=false){
    const jwt=await token(audience(tag,n,'POST'),change);
    return route(new Request(endpoint(tag),{method:'POST',headers:{authorization:'Bearer '+(bad?jwt+'a':jwt),'X-Pilot-Step':String(n)}}));
  }
  return {env,event,config,plan,stat,opts,results,call,signal,token,tag,route,
    start:()=>run(env,event,m=>results.push(m),{send,pause:async()=>{}})};
}
