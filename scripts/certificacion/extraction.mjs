// Contrato compartido por Flow y Engine. Solo se pueden completar estos huecos.
export const patterns={
  duration:/^[1-9][0-9]{0,2} (?:horas?(?: (?:lectivas|académicas))?|semanas?|mes(?:es)?|días?)$/iu,
  mode:/^(?:en línea|online|virtual|presencial|híbrid[ao]|semipresencial|a distancia)(?: en vivo)?$/iu
};
export function check(ok){if(!ok)throw Error('Extracción no acreditada');}
function matches(description,field){
  // Evitar negaciones y coincidencias parciales de un decimal o de un intervalo.
  if(/\b(?:no|sin|excepto|antes|hasta|máximo|mínimo)\b/iu.test(description)||
    (field==='duration' && /\d\s*(?:[.,–-]|a)\s*\d/u.test(description)))return [];
  return Array.from(description.matchAll(new RegExp('(?<![\\p{L}\\p{N}])(?:'+
    patterns[field].source.slice(1,-1)+')(?![\\p{L}\\p{N}])','giu')));
}
export function evidence(course){
  const missing=Object.keys(patterns).filter(k=>course[k]==null);
  const description=course.description_long;
  if(!missing.length||!description?.trim())return null;
  check(typeof description==='string' && description.length<=1000 &&
    !/[<>@\x00-\x1f]|https?:|www\.|(?:\d[ .()-]*){7}|\b(?:token|password|clave|bearer|sk-)/iu.test(description));
  // El proveedor solo recibe fragmentos literales de vocabulario cerrado.
  const candidates=missing.map(field=>matches(description,field)).filter(list=>list.length===1);
  if(!candidates.length)return null;
  return {description:candidates.map(list=>list[0][0]).join(' · '),missing};
}
export function validate(request,answer){
  check(answer && typeof answer==='object' && Object.keys(answer).sort().join(',')==='duration,mode');
  for(const [field,value] of Object.entries(answer)){
    if(value===null)continue;
    check(request.missing.includes(field) && typeof value==='string' && value.length<=100 && patterns[field].test(value));
    // Una coincidencia parcial de «4 horas» dentro de «14 horas» no es evidencia.
    const hits=matches(request.description,field);
    check(hits.length===1 && hits[0][0]===value);
  }
  return answer;
}
