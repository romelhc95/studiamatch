import {modelName} from '../../admin/cloudflare/harvester-models.mjs';
import {createCipheriv,createDecipheriv,randomBytes} from 'node:crypto';
import {validate,check,evidence} from './extraction.mjs';
import {Rejected,Unusable,directory} from './providers.mjs';
const denied=()=>{throw Error('Configuración privada no disponible');};

export function custody(master,providers,timeout=12000){
  function binding(provider,model){
    modelName(provider,model);
    if(provider==='cloudflare')return null;
    if(!Buffer.isBuffer(master)||master.length!==32)denied();
    return Buffer.from(JSON.stringify(['studiamatch-cert-FG2-v1',provider,model]));
  }
  function seal(provider,model,key){
    if(!providers.has(provider))denied();
    const aad=binding(provider,model);
    if(!aad){
      if(key!==undefined)denied();
      return {provider,model};
    }
    if(typeof key!=='string'||!/^[-A-Za-z0-9_.]{8,2048}$/.test(key))denied();
    const iv=randomBytes(12),cipher=createCipheriv('aes-256-gcm',master,iv);
    cipher.setAAD(aad);
    const cipherText=Buffer.concat([cipher.update(key,'utf8'),cipher.final()]);
    return {provider,model,iv:iv.toString('hex'),tag:cipher.getAuthTag().toString('hex'),cipher:cipherText.toString('hex')};
  }
  function open({provider,model,iv,cipher,tag}){
    const aad=binding(provider,model);
    if(!aad)return;
    check(/^[a-f0-9]{24}$/.test(iv) && /^[a-f0-9]{32}$/.test(tag) && /^(?:[a-f0-9]{2}){8,2048}$/.test(cipher));
    const decipher=createDecipheriv('aes-256-gcm',master,Buffer.from(iv,'hex'));
    decipher.setAAD(aad);
    decipher.setAuthTag(Buffer.from(tag,'hex'));
    return Buffer.concat([decipher.update(Buffer.from(cipher,'hex')),decipher.final()]);
  }
  async function bounded(task){
    const controller=new AbortController();
    let timer;
    try{
      const deadline=Date.now()+timeout;
      const expiry=new Promise((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(Error());},timeout);});
      return await task(async fn=>{
        check(!controller.signal.aborted && Date.now()<deadline);
        const value=await Promise.race([fn(controller.signal),expiry]);
        check(!controller.signal.aborted && Date.now()<deadline);
        return value;
      });
    }catch{return denied();}finally{clearTimeout(timer);}
  }
  return {
    seal,
    async directory(refresh,transport){
      const enabled=[...providers].filter(([id,adapter])=>adapter.canList &&
        (id==='cloudflare'||(Buffer.isBuffer(master)&&master.length===32))).map(([id])=>id);
      if(!refresh)return {enabled,source:'local'};
      try{
        const entries=await bounded(run=>run(signal=>directory(signal,transport)));
        return {enabled,source:'index',entries};
      }catch{return {enabled,source:'offline'};}
    },
    catalog(provider,key){
      return bounded(async run=>{
        check(provider==='cloudflare'||(Buffer.isBuffer(master)&&master.length===32));
        const aliases=await run(signal=>providers.get(provider).catalog(key,signal));
        check(aliases.length);
        return aliases.map(model=>seal(provider,model,key));
      });
    },
    enrich(config,request){
      return bounded(async run=>{
        const chain=Array.isArray(config)?config:[config],attempts=[];
        check(chain.length>0 && chain.length<=3 && new Set(chain.map(c=>c.provider)).size===chain.length);
        for(const item of chain){
          modelName(item.provider,item.model);
          check(Object.keys(item).sort().join(',')===(item.provider==='cloudflare'?'model,provider':'cipher,iv,model,provider,tag'));
        }
        const input=evidence({description_long:request.description,
          mode:request.missing.includes('mode')?null:true,duration:request.missing.includes('duration')?null:true});
        check(input && JSON.stringify(request)===JSON.stringify(input));
        for(const item of chain){
          const {provider,model}=item;
          const entry={provider,model,result:'unavailable'};
          attempts.push(entry);
          if(!providers.has(provider))continue;
          const secret=open(item);
          try{
            const raw=await run(signal=>providers.get(provider).extract({model,request:input,signal,...(secret?{secret}:{})}));
            let answer;
            try{answer=validate(input,raw);}catch{throw new Unusable();}
            entry.result='confirmed';
            return {attempts,answer};
          }catch(error){
            if(error instanceof Rejected){entry.result='rejected';continue;}
            if(error instanceof Unusable){entry.result='unusable';continue;}
            entry.result='uncertain';
            break;
          }finally{secret?.fill(0);}
        }
        return {attempts,answer:null};
      });
    }
  };
}
