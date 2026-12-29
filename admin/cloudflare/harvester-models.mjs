// Los valores del formulario son los alias persistidos en FG2. No hay modelo implícito.
export const models=Object.freeze({
  openai:Object.freeze(['gpt-4.1-mini','gpt-4.1-nano']),
  cloudflare:Object.freeze(['llama-3.3-70b-instruct-fp8-fast','llama-3.1-8b-instruct'])
});

export function modelName(provider,alias){
  if(!Object.hasOwn(models,provider)||!models[provider].includes(alias))
    throw Error('Modelo no admitido');
  return provider==='cloudflare'?'@cf/meta/'+alias:alias;
}
