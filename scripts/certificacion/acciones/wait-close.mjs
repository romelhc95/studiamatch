import {check} from './contrato.mjs';

// Solo releer el cierre. No se vuelve a emitir la toma ni la captura.
export async function waitClosed(read,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
  for(let i=0;i<30;i++){
    const state=await read();
    if(state==='closed')return;
    check(state==='joined');
    if(i<29)await wait(5000);
  }
  throw Error('Cierre pendiente de conciliación');
}
