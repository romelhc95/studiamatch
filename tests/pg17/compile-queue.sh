#!/usr/bin/env bash
set -euo pipefail
dest=${1:?Directorio nuevo de compilación}
mkdir -m755 "$dest"
node web/node_modules/typescript/bin/tsc --allowJs --skipLibCheck --strict \
  --target es2022 --module commonjs --moduleResolution node --outDir "$dest" admin/cloudflare/queue.ts
test -s "$dest/queue.js"
