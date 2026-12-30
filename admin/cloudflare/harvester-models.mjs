// Registro revisado. Los identificadores y nombres del índice externo nunca fijan destinos.
// Las mismas familias se validan en engine_order de 011 y en cada fase de FG2.
export const integrations=Object.freeze({
  openai:{label:'OpenAI',base:'https://api.openai.com/v1',api:'responses',
    family:/^gpt-(4o(-mini)?|4[.]1(-mini|-nano)?|5([.][0-9]+)?(-mini|-nano)?)(-[0-9]{4}-[0-9]{2}-[0-9]{2})?$/,key:/^sk-/},
  groq:{label:'Groq',base:'https://api.groq.com/openai/v1',api:'chat',prefix:'openai/',
    family:/^(gpt-oss-(20|120)b|llama-3[.]3-70b-versatile|llama-3[.]1-8b-instant)$/,key:/^gsk_/},
  google:{label:'Google Gemini',base:'https://generativelanguage.googleapis.com/v1beta/openai',api:'chat',
    family:/^gemini-(2[.]5|3([.][0-9]+)?)-(flash(-lite)?|pro)(-preview(-[0-9]{2}-[0-9]{2})?)?$/,key:/^(AIza|AQ[.])/},
  mistral:{label:'Mistral',base:'https://api.mistral.ai/v1',api:'chat',
    family:/^(mistral-(small|medium|large)|ministral-(3b|8b|14b))(-[0-9]{1,2})?-(latest|[0-9]{4})$/,key:/^(?!AIza|AQ[.])[A-Za-z0-9]{16,128}$/},
  cloudflare:{label:'Cloudflare Workers AI',directory:'cloudflare-workers-ai',api:'binding',prefix:'@cf/meta/',
    family:/^llama-(3[.]3-70b-instruct-fp8-fast|3([.]1)?-8b-instruct)$/}
});
for(const spec of Object.values(integrations))Object.freeze(spec);
export function compatible(provider,alias){
  return Object.hasOwn(integrations,provider) && typeof alias==='string' && alias.length<=80 &&
    integrations[provider].family.test(alias);
}
export function modelName(provider,alias){
  if(!compatible(provider,alias))throw Error('Modelo no admitido');
  if(provider==='groq' && alias.startsWith('llama-'))return alias;
  return (integrations[provider].prefix??'')+alias;
}
