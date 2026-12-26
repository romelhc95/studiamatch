#!/bin/sh
set +x
set -eu

if [ "${CF_PAGES:-}" != 1 ] || [ "${CF_PAGES_BRANCH:-}" != develop ] ||
   { [ "${CERTIFICACION_MODO:-}" != ensayo ] && [ "${CERTIFICACION_MODO:-}" != free ]; } || [ "${CERT_PERIMETRO:-}" != verificado ]; then
  exit 1
fi

case "${CF_PAGES_URL:-}" in
  https://studiamatch-certificacion-git.pages.dev|\
  https://[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f].studiamatch-certificacion-git.pages.dev) ;;
  *) exit 1 ;;
esac

unset NODE_OPTIONS
npm ci --prefix web --ignore-scripts --no-audit --no-fund &&
  node web/scripts/certificacion.mjs
