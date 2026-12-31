// Primera discontinuidad comprobada antes de llegar al receptor. El paquete
// conserva su padre Git. La comparación con los Workers usa la base aplicada.
export const base45='11e3ac69c2e1ab5e3af1f5e5b0c8a6b1f74362f1';
export const merge45='7e9af222d180e3a8bcb9461a6ceede7c36301dc8';
export const recovery=(parent,prior)=>(parent===merge45&&prior===base45)||(parent===merge48&&prior===base48)||(parent===gap51.merge&&prior===gap51.base);
export const tip45='e921a2b6fd125d7e0277b4380a3bc561e822a77a';

// Segundo corte omitido. Solo entre el diario cerrado de #47 y el hijo de #48.
export const base48='fe8919400ace204b8d564e615878d26222774817';
export const merge48='90f7109bec6686aaa4d7f33f0374cc38200fcb86';
export const tip48='260f509e63944a038cd20ace2a11165b2293faa8';
export const tree48='d0b409bee887ceede13d2c74c7bdac7b461e1c64';

// El fallo agrupado de #51 solo se admite con la constancia independiente del GET.
export const gap51={
  base:'6bfc11f9fe5cf3c9854e5714272dd1986b9a63bc',baseTree:'2c9fd25a1926bf337fabf1a449b5c6473ef25a90',
  merge:'2cf1cccae29b364a52339fdefa042b4098d502c7',tree:'e79d75b7a9288b3bb3864224cd49d5eacedf7309',
  tip:'a12bd3928dfd2f42c82c8f842be066180d9c22e1',ci:52936575748,failed:52936575885,
  evidence:'805e2e4823eebbede90c475cd9914986851b7a9826a71845be2f9e490fa465eb'
};
