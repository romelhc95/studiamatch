// Única discontinuidad comprobada antes de llegar al receptor. El paquete
// conserva su padre Git. La comparación con los Workers usa la base aplicada.
export const base45='11e3ac69c2e1ab5e3af1f5e5b0c8a6b1f74362f1';
export const merge45='7e9af222d180e3a8bcb9461a6ceede7c36301dc8';
export const recovery=(parent,prior)=>parent===merge45&&prior===base45;
export const tip45='e921a2b6fd125d7e0277b4380a3bc561e822a77a';
