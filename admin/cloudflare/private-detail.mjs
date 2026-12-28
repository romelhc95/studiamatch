// Adaptador SSR de la composición local. Se empaqueta desde la misma compilación Next.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createElement as h } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const require = createRequire(import.meta.url);
const { Header } = require('./detail/components/Header.js');
const { Footer } = require('./detail/components/Footer.js');

const EditionBar = existsSync(new URL('./detail/components/courses/EditionBar.js',import.meta.url))
  ? require('./detail/components/courses/EditionBar.js').EditionBar : null;
const Renderer = require('./detail/components/courses/CoursePublicRenderer.js').default;
const css = readFileSync(new URL('./detail/public.css',import.meta.url),'utf8') + `
section:has(input[value=info]:checked) [data-panel=requisitos],
section:has(input[value=requisitos]:checked) [data-panel=info] {display:none}
label:has(input[type=radio]:focus-visible) {outline:3px solid #164cc7;outline-offset:2px}
#editor {margin:36px auto;padding:24px;width:min(94%,64rem);background:#fff;border:1px solid #d1ddee;
  border-radius:18px;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));
  gap:24px;overflow-wrap:anywhere;color:#0a2540;font:15px/1.6 Inter,sans-serif}
#editor section {min-width:0}
#editor h2 {font-size:19px;font-weight:600}
#editor p {margin:.5rem 0;color:#455b78}
#editor label {display:block;margin:16px 0}
#editor textarea {display:block;width:100%;border:1px solid #8196ac;border-radius:8px;padding:10px;margin-top:6px}
#editor button,#editor a {display:block;font-weight:600;margin:10px 0;padding:10px 14px;color:#184496;
  background:#edf3ff;border-radius:8px;text-align:center;cursor:pointer}
#editor button[value=publish],#editor button[value=edit] {background:#174bc5;color:white}
#editor :focus-visible {outline:3px solid #153381;outline-offset:3px}
#editor>form {grid-column:1/-1;border-top:1px solid #dae3ef}
`;
const pin=createHash('sha256').update(css).digest('base64');

// No hidratar Next ni trasladar enlaces, navegación, descargas o acciones al navegador.
export function privateDetail(course,controls,local=true) {
  const detail=renderToStaticMarkup(h('div',{className:'flex flex-col min-h-full',id:'ficha'},
    !local && h('p',{className:'bg-amber-50 px-3 py-1 text-center text-xs font-medium text-amber-950'},'Certificación · Free'),
    h(Header),local && h('p',{className:'bg-amber-100 p-2 text-center text-xs'},'Laboratorio local · Datos ficticios'),
    h('div',{className:'flex-1'},EditionBar && h(EditionBar,{selected:course}),
      h(Renderer,{course,activeTab:'info',nativeTabs:true,previewCompare:!EditionBar})),h(Footer)))
    .replace(/<a\b[^>]*>/g,tag=>tag.replace(/ (href|target|rel)="[^"]*"/g,'').replace('<a','<a inert'));
  if (/<(?:form|script|iframe|img|link)\b|<[^>]+ (?:href|src|action)=/i.test(detail)) throw Error('Ficha no verificable');
  return new Response(`<!doctype html><html lang="es" class="h-full antialiased"><head>
    <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Vista previa del borrador · StudiaMatch</title><style>${css}</style></head>
    <body class="min-h-full flex flex-col">${detail}
      <aside id="editor" aria-label="Controles privados de revisión">${controls}</aside>
    </body></html>`,{headers:{
      'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store, private',
      'Content-Security-Policy':`default-src 'none'; style-src 'sha256-${pin}'; font-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`,
      'X-Content-Type-Options':'nosniff','X-Robots-Tag':'noindex, nofollow','Referrer-Policy':'same-origin',
    }});
}

// Servicio de render privado, sin credenciales de sesión ni formularios en la petición.
export async function render(display,marker) {
  if (!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(marker)) throw Error('Marcador inválido');
  return {html:await privateDetail(display,marker,false).text(),style:pin};
}
