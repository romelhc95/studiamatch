function exact(text){
  const value=JSON.parse(text);
  if(JSON.stringify(value)!==text)throw Error(); // duplicados, redondeos, escapes ambiguos
  return value;
}

// Solo declaraciones de modelos JSON conectadas a 0. Las filas I y HL
// conservan el flujo literal completo, incluidos identificadores y orden.
export function models(stream){
  if(stream.length>262144||!stream.endsWith('\n'))return null;
  const lines=stream.slice(0,-1).split('\n');
  if(lines.length<2||lines.length>256)return null;
  const rows=new Map(),modules=new Set();
  let literal=false;
  for(const line of lines){
    if(line.startsWith(':HL')){
      const hint=exact(line.slice(3));
      if(!Array.isArray(hint)||hint.length!==2||!hint.every(x=>typeof x==='string'&&x))return null;
      literal=true;
      continue;
    }
    const m=/^(0|[1-9a-f][0-9a-f]{0,6}):/.exec(line);
    if(!m||rows.has(m[1]))return null;
    const data=line.slice(m[0].length);
    if(data.startsWith('I')){
      const mod=exact(data.slice(1));
      if(m[1]==='0'||!Array.isArray(mod)||mod.length!==3||!Number.isSafeInteger(mod[0])||
        mod[0]<0||!Array.isArray(mod[1])||!mod[1].every(x=>typeof x==='string')||typeof mod[2]!=='string')return null;
      modules.add(m[1]);
      literal=true;
      rows.set(m[1],null);
    }else rows.set(m[1],exact(data));
  }
  if(!rows.has('0'))return null;
  // Numerar por primera referencia desde la raíz, nunca por orden de llegada.
  const ids=new Map(),active=new Set(),graph=[];
  let count=0;
  function resolve(id,depth){
    if(!rows.has(id)||active.has(id))throw Error();
    if(ids.has(id))return ids.get(id);
    const index=ids.size;
    ids.set(id,index);
    active.add(id);
    graph[index]=visit(rows.get(id),depth); // también alias de valor primitivo
    active.delete(id);
    return index;
  }
  function visit(value,depth){
    if(++count>10000||depth>32)throw Error();
    if(typeof value==='string'&&value.startsWith('$')&&value!=='$'&&!value.startsWith('$$')){
      const m=/^\$(L?)([0-9a-f]+)$/.exec(value);
      if(!m||(!m[1]&&modules.has(m[2])))throw Error();
      return '$'+m[1]+resolve(m[2],depth+1).toString(16);
    }
    if(value&&typeof value==='object'){
      for(const key of Object.keys(value)){
        if(key.startsWith('$')||key==='__proto__')throw Error();
        value[key]=visit(value[key],depth+1);
      }
    }
    return value;
  }
  resolve('0',0);
  if(ids.size!==rows.size)return null;
  return literal?['literal',stream]:['models',graph];
}

// Un solo tramo de llamadas contiguas con cadenas no vacías del canal 1.
const boots=['<script>(self.__next_f=self.__next_f||[]).push([0])</script>',
  '<script>self.__next_f.push([0])</script>'];
const open='<script>self.__next_f.push([1,',end='])</script>',suffix='</body></html>';
export async function flight(text){
  const start=text.indexOf(open);
  if(start<0||!text.endsWith(suffix)||text.length-start>524288)return null;
  try{
    const prefix=text.slice(0,start),parts=[];
    const boot=boots.find(b=>prefix.endsWith(b));
    if(!boot)return null;
    const before=prefix.slice(0,-boot.length);
    if(before.includes('__next_f'))return null;
    let pos=start;
    while(text.startsWith(open,pos)){
      const from=pos+open.length,to=text.indexOf(end,from);
      if(to<0||parts.length>=128)return null;
      const literal=text.slice(from,to);
      if(literal.includes('<'))return null;
      const part=exact(literal);
      if(typeof part!=='string'||!part||/[\ud800-\udfff]/u.test(part))return null;
      parts.push(part);
      pos=to+end.length;
    }
    if(text.slice(pos)!==suffix)return null;
    const graph=models(parts.join(''));
    if(!graph)return null;
    // Quitar únicamente en una copia de comprobación. Si no son hijos de
    // body (comentario, atributo, plantilla, etc.) el resto no coincide.
    // Dejar intactos scripts anteriores. Cualquier discrepancia entre
    // el conteo literal y el parser obliga a la comparación estricta.
    let previous=before.split('<script>').length-1,removed=0;
    const parser=new HTMLRewriter().on('html > body > script',{
      element(el){if([...el.attributes].length===0&&previous--<=0){el.remove();removed++;}}
    });
    const rest=await parser.transform(new Response(text)).text();
    return removed===parts.length+1&&rest===before+suffix ? JSON.stringify([prefix,graph]) : null;
  }catch{return null;}
}
