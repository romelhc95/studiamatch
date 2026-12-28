import Link from 'next/link';
import { GraduationCap } from 'lucide-react';

export function Footer({ preview = false }: { preview?: boolean }) {
  return <footer className="sm-footer">
    <strong><GraduationCap size={18}/> StudIAMatch © 2026</strong>
    <a href={preview ? './index.html#como-funciona' : '/#como-funciona'}>Cómo funciona</a>
    <a href={preview ? './index.html#instituciones' : '/#instituciones'}>Para instituciones</a>
    {preview ? <span>Términos de uso</span> : <Link prefetch={false} href="/terminos">Términos de uso</Link>}
    {preview ? <span>Privacidad</span> : <Link prefetch={false} href="/privacidad">Privacidad</Link>}
  </footer>;
}
