import {test} from 'node:test';
import assert from 'node:assert/strict';
import {dmc,editionFacts} from '../../scripts/certificacion/dmc.mjs';
import {monitorFor} from '../../scripts/certificacion/course.mjs';
import {createHash} from 'node:crypto';

const date=['Inicio del programa','7 de enero, 2027'], hours=['Duración','28 horas'];
const blocks=[date,hours,date,hours];
const linked={titles:['MLOps y LLMOps'],links:[{url:dmc.url,more:true}],lines:['07/01/2027','28 hrs']};
const other={titles:['Otra'],links:[{url:dmc.origin+'/otra',more:true}],lines:['27/01/2027','92 hrs']};

test('DMC coteja dos inicios completos con la única tarjeta enlazada',()=>{
  assert.deepEqual(editionFacts(blocks,[other,linked]),{start:'2027-01-07',duration:'28 horas'});
  for(const values of [['Inicio del programa','7 de enero'],['Inicio del programa','7 de enero, 2028'],
    ['Inicio del programa',null,'7 de enero, 2027'],['Duración','31 horas']])
    assert.throws(()=>editionFacts([...blocks,values],[linked]));
  for(const cards of [[other],[linked,linked],[{...linked,links:[]}],[{...linked,links:other.links}],
    [{...linked,lines:other.lines}],[{...linked,lines:['07/01/2028','28 hrs']}]])
    assert.throws(()=>editionFacts(blocks,cards));
});

test('DMC distingue la fecha de los importes en soles de la misma tarjeta',()=>{
  const card=(...dates)=>({...linked,lines:[...dates,'28 hrs','S/ 2','S/ 1']});
  assert.equal(editionFacts(blocks,[card('07/01/2027')]).start,'2027-01-07');
  for(const dates of [[],['7/1/2027'],['07/01/2027','07/01/2027'],['08/01/2027']])
    assert.throws(()=>editionFacts(blocks,[card(...dates)]),/DMC_(EDITION|DATE)/);
});

test('FG3 fuera de DMC mantiene la comprobación de bytes aunque la fecha sea idéntica',()=>{
  const body=Buffer.from('7 de enero, 2027');
  const task={url:other.links[0].url,approval:'prueba'};
  const check=monitorFor({url:task.url,start:'2027-01-07',decision:{approval:task.approval,round:1,digest:'revision'},
    initial:{round:1,rawHash:createHash('sha256').update(body).digest('hex')}});
  assert.equal(check(body,task).matched,true);
  assert.equal(check(Buffer.concat([body,Buffer.from(' ')]),task).matched,false);
});
