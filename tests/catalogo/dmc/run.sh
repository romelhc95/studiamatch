#!/bin/bash
# Copia de prueba sin red. El script no instala herramientas.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
workerd=$(command -v "${WORKERD:-/workerd}")
esbuild="${ESBUILD:-/bundler/.bin/esbuild}"
test "$("$esbuild" --version)" = 0.28.2
tmp=$(mktemp -d /tmp/dmc.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
"$esbuild" control.mjs --bundle --platform=node --format=esm --external:cloudflare:* --target=es2022 --loader:.html=text --outfile="$tmp/control.mjs"
cp check.capnp "$tmp"
cd "$tmp"
"$workerd" --version
"$workerd" test check.capnp
