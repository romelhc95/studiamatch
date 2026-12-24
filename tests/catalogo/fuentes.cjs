// CSS de prueba local para el mecanismo de mocks de Next. Usa los dos
// archivos latin que ya vienen dentro de la dependencia fijada por el lock.
const path = require('node:path');
const local = path.resolve(__dirname, '../../web/node_modules/next/dist/next-devtools/server/font');
module.exports = new Proxy({}, {
  get(_target, key) {
    if (typeof key !== "string" || !key.startsWith("https://fonts.googleapis.com/css2?")) return undefined;
    const family = new URL(key).searchParams.get("family")?.split(":")[0];
    const file = {"Geist": "geist-latin.woff2", "Geist Mono": "geist-mono-latin.woff2"}[family];
    if (!file) throw new Error("Fuente fuera de la prueba");
    console.log("fixture: " + family);
    return `/* latin */
@font-face {
  font-family: '${family}';
  font-style: normal;
  font-weight: 100 900;
  font-display: swap;
  src: url(${local}/${file}) format('woff2');
}`;
  }
});
