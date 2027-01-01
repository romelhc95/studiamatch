const assert=require('node:assert/strict');
const load=require('node:module').createRequire(process.cwd()+'/test.cjs');
const {readQueue}=load('./queue/queue.js');
const Renderer=load('./admin/cloudflare/detail/components/courses/CoursePublicRenderer.js').default;
const {createElement}=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
async function verify(){
  const item={course:'curso',job:'uno',version:0,editable:false,history:[],start:'2027-02-15',
    institution:'UTEC',category:'Programación',price_pen:null,price_status:'consultar',
    fields:{name:'Programa en Python',mode:'Online en vivo',duration:'94 horas lectivas',description_long:null}};
  async function preview(fields){
    const result=await readQueue(async()=>[{error:null,analysis:[{...item,fields}]}],
      {previous:{captures:[item.job]},form:new URLSearchParams({move:'capture:0'})},()=>assert.fail());
    return result.view.capture.display;
  }
  // analysis.fields de 018 omite el tipo. routine_cut de 016 lo proyecta explícitamente.
  const privateCourse=await preview(item.fields);
  const publicCourse={...item.fields,institution_name:item.institution,category:item.category,
    start_date:item.start,start_date_text:null,course_type:'course',price_pen:null,price_status:'consultar'};
  assert.equal(Object.hasOwn(item.fields,'course_type'),false);
  assert.equal(privateCourse.start_date,item.start);
  const cases=[[{},'15/02/2027','Curso'],[{course_type:'curso'},'15/02/2027','Curso'],
    [{course_type:'Curso',start_date_text:'15 de febrero'},'15 de febrero','Curso'],
    [{course_type:'Diplomado'},'15/02/2027','Diplomado'],
    [{course_type:null},'15/02/2027','Programa'],
    [{course_type:'unknown',start_date:null},'Sin confirmar','Programa'],
    [{start_date:'2027-02-29',start_date_text:'  '},'Sin confirmar','Curso']];
  for(const [patch,date,type] of cases){
    const {course_type,...rest}=patch;
    const draft=Object.hasOwn(patch,'course_type')?await preview({...item.fields,course_type}):privateCourse;
    if(Object.hasOwn(patch,'course_type'))assert.equal(draft.course_type,course_type);
    for(const [nativeTabs,course] of [[false,{...publicCourse,...patch}],[true,{...draft,...rest}]]){
      const html=renderToStaticMarkup(createElement(Renderer,{course,nativeTabs,activeTab:'info',hideContact:true}));
      assert.ok(html.includes('>'+date+'</p>')&&html.includes('>'+type+'</span>'),
        (nativeTabs?'018':'016')+' esperaba '+date+' y '+type);
    }
  }
  for(const value of [undefined,null,'  ','\n\nContenido acreditado']){
    const fields={...item.fields,description_long:value};
    const draft=await preview(fields);
    for(const [nativeTabs,row] of [[false,publicCourse],[true,draft]]){
      const course=Object.freeze({...row,description_long:value,requirements:value,target_audience:'Profesionales'});
      for(const activeTab of ['info','requisitos']){
        const html=renderToStaticMarkup(createElement(Renderer,{course,nativeTabs,activeTab,hideContact:true}));
        assert.ok(html.includes('>15/02/2027</p>') && html.includes('>Curso</span>'));
        assert.doesNotMatch(html,/No existen prerrequisitos|oportunidad estratégica/);
        assert.equal(html.split(value?.trim() || 'Información por confirmar').length-1,nativeTabs?2:1);
      }
    }
  }
  assert.equal(privateCourse.course_type,'course');
  console.log('016 pública y 018 privada, 14 comprobaciones de fecha y tipo');
}
verify().catch(e=>{console.error(e);process.exitCode=1;});
