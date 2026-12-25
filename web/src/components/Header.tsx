import Link from 'next/link';
import { GraduationCap, Coins, ChevronDown } from 'lucide-react';

export function Header({ preview = false }: { preview?: boolean }) {
  return <header className="sm-nav">
    <a className="sm-logo" href={preview ? './index.html' : '/'}>
      <span><GraduationCap size={21}/></span>StudIAMatch
    </a>
    <nav aria-label="Principal">
      <a href={preview ? './index.html#?vista=resultados' : '/?vista=resultados'}>Explorar</a>
      <Link prefetch={false} href="/compare">Comparar</Link>
      <a href={preview ? './index.html#como-funciona' : '/#como-funciona'}>Cómo funciona</a>
      <a href={preview ? './index.html#instituciones' : '/#instituciones'}>Para instituciones</a>
    </nav>
    <div className="sm-extras">
      <span title="Moneda de referencia"><Coins size={15}/> S/. Soles <ChevronDown size={13}/></span>
      <button type="button" disabled title="Registro fuera de esta etapa">Registrarse</button>
    </div>
    {preview && <strong className="sm-label">CERTIFICACIÓN · Datos ficticios</strong>}
  </header>;
}
