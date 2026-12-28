// El panel solo recibe seal. El ejecutor recibe enrich. Nunca devolver al
// navegador el sobre, el contenido descifrado ni errores del proveedor.
import {createCipheriv,createDecipheriv,randomBytes} from 'node:crypto';
const denied=()=>{throw Error('Configuración privada no disponible');};
export function custody(master,providers){
  if(!Buffer.isBuffer(master)||master.length!==32 || !(providers instanceof Map))denied();
  function binding(provider,model){
    if(!providers.get(provider)?.models?.includes(model))denied();
    return Buffer.from(JSON.stringify(['studiamatch-cert-FG2-v1',provider,model]));
  }
  return {
    seal(provider,model,key){
      if(typeof key!=='string'||!/^\S{8,2048}$/.test(key))denied();
      const iv=randomBytes(12);
      const cipher=createCipheriv('aes-256-gcm',master,iv);
      cipher.setAAD(binding(provider,model));
      const cipherText=Buffer.concat([cipher.update(key,'utf8'),cipher.final()]);
      return {provider,model,iv:iv.toString('hex'),tag:cipher.getAuthTag().toString('hex'),cipher:cipherText.toString('hex')};
    },
    async enrich(config,course){
      const {provider,model,iv,cipher,tag}=config;
      let secret;
      try{
        const decipher=createDecipheriv('aes-256-gcm',master,Buffer.from(iv,'hex'));
        decipher.setAAD(binding(provider,model));
        decipher.setAuthTag(Buffer.from(tag,'hex'));
        secret=Buffer.concat([decipher.update(Buffer.from(cipher,'hex')),decipher.final()]);
        // Solo se aceptan extractos de la ficha. El modelo no cambia identidad,
        // URLs, clasificación acreditada, precios, fechas ni reglas del portal.
        const response=await providers.get(provider).extract({model,secret,
          name:course.name,description:course.description_long});
        const evidence=course.description_long??'';
        if(!response||typeof response!=='object'||Array.isArray(response)||
           Object.keys(response).some(k=>!['duration','mode'].includes(k)||typeof response[k]!=='string'||
           !response[k].trim()||!evidence.includes(response[k])))denied();
        return {...course,duration:course.duration??response.duration??null,mode:course.mode??response.mode??null};
      }catch{return denied();}finally{secret?.fill(0);}
    }
  };
}
