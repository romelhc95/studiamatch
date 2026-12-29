import {modelName} from '../../admin/cloudflare/harvester-models.mjs';
// Panel recibe seal. Flow recibe enrich. Los errores nunca incluyen la respuesta remota.
import {createCipheriv,createDecipheriv,randomBytes} from 'node:crypto';
import {validate,check,evidence} from './extraction.mjs';
const denied=()=>{throw Error('Configuración privada no disponible');};
export function custody(master,providers,timeout=12000){
  function binding(provider,model){
    if(!providers.has(provider))denied();
    modelName(provider,model);
    if(provider==='cloudflare')return null;
    if(provider!=='openai'||!Buffer.isBuffer(master)||master.length!==32)denied();
    return Buffer.from(JSON.stringify(['studiamatch-cert-FG2-v1',provider,model]));
  }
  return {
    seal(provider,model,key){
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
    },
    async enrich(config,request){
      let secret,timer;
      const controller=new AbortController();
      try{
        const {provider,model,iv,cipher,tag}=config;
        const aad=binding(provider,model);
        check(Object.keys(config).sort().join(',')===(aad?'cipher,iv,model,provider,tag':'model,provider'));
        const input=evidence({description_long:request.description,
          mode:request.missing.includes('mode')?null:true,duration:request.missing.includes('duration')?null:true});
        check(input && JSON.stringify(request)===JSON.stringify(input));
        if(aad){
          check(/^[a-f0-9]{24}$/.test(iv) && /^[a-f0-9]{32}$/.test(tag) && /^(?:[a-f0-9]{2}){8,2048}$/.test(cipher));
          const decipher=createDecipheriv('aes-256-gcm',master,Buffer.from(iv,'hex'));
          decipher.setAAD(aad);
          decipher.setAuthTag(Buffer.from(tag,'hex'));
          secret=Buffer.concat([decipher.update(Buffer.from(cipher,'hex')),decipher.final()]);
        }
        const expiry=new Promise((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(Error());},timeout);});
        const call=providers.get(provider).extract({model,request:input,signal:controller.signal,...(aad?{secret}:{})});
        return validate(input,await Promise.race([call,expiry]));
      }catch{return denied();}finally{clearTimeout(timer);secret?.fill(0);}
    }
  };
}
