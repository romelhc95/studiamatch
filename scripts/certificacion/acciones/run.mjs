import {appendFileSync,readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {run} from './cliente.mjs';
const label={enable:'Alta',FG1:'FG1 · descubrimiento',origin:'Origen aprobado',
  FG2:'FG2 · captura',FG3:'FG3 · vigilancia',disable:'Cierre'};
try{
  if(execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim()!==process.env.GITHUB_SHA)throw Error();
  let last;
  await run(process.env,JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH,'utf8')),row=>{
    const skip=row.operation==='disable'&&last?.operation==='FG2'&&last.school===row.school;
    const line=row.school+' · '+(skip?'FG3 sin ejecutar · ':'')+label[row.operation]+' · efecto verificado';
    last=row;
    console.log(line);
    appendFileSync(process.env.GITHUB_STEP_SUMMARY,'- '+line+'\n');
  });
  console.log('Tres fuentes cerradas. Solo se indican los pasos acreditados en certificación.');
}catch{
  console.error('Ejecución detenida. Conciliar en privado antes de continuar. No repetir el trabajo.');
  process.exitCode=1;
}
