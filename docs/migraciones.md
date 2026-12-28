# Migraciones de catálogo

El único flujo de CI es `.github/workflows/catalogo.yml`. En PR y push, el job `migraciones-free` o `migraciones-pro` precede a `catalogo-ci`. El segundo job falla si el primero no da `success`. Pages sigue comprobando ambos jobs del intento exacto antes de leer Free y al terminar. El constructor Pro conserva su control de main y de las mismas dos pruebas.

| Rama | Destino | Corte histórico | Última versión |
|---|---|---:|---|
| develop | Free | 85 | 20261225020219 |
| main | Pro | 26 | 20261223183801 |

`db/ejecutor.mjs` conserva las huellas agregadas independientes del corte del 26/12/2026. La huella de versiones se calcula sobre los IDs ordenados unidos por comas. La de pares cubre JSON compacto UTF-8 de la lista ordenada de objetos `{h,v}` y un LF final. `h` es la huella de la representación registrada de las sentencias. Los pares originales y los SQL históricos quedan fuera del repositorio. La igualdad textual no acredita equivalencia funcional.

## Revisar un cambio

1. Añadir exclusivamente una versión nueva en `db/migraciones.json` con `version`, `up` y `down`. Los dos últimos son SHA-256 de los bytes de `db/migrations/<version>.sql` y `db/migrations/<version>.down.sql`. La versión usa `AAAAMMDDhhmmss_nombre`, en orden ascendente y posterior al corte del destino.
2. El alcance implementado admite crear una tabla nueva en `public` con columnas simples `int`, `integer`, `bigint`, `boolean` o `uuid`, sin restricciones ni valores predeterminados. El retorno debe ser `DROP TABLE` del mismo objeto. Operaciones sobre tablas existentes, datos, permisos, SQL complejo y `supabase/` se rechazan. La comprobación del objeto exige la identidad física y el contrato esperado. En el retorno se bloquea la tabla, se comprueba que está vacía y se deja que PostgreSQL rechace dependencias.
3. El delta es SHA-256 del JSON compacto `[huellaH2,listaDeVersiones]`. Cada evento conserva el compromiso del prefijo hasta esa versión. El plan distingue pendiente, omitir y revertido. La fase de revisión no es una autorización de escritura.

| Fase | Evidencia exigida |
|---|---|
| PR sin versiones nuevas | Comparar la lista y las huellas con la base. Si hay versiones instaladas, cotejar la constancia vigente de ese estado. Con manifiesto vacío el control usa el corte fijado y el contrato H2. |
| PR con delta | `phase=review`, `reviewed=true`, `applied=false`, `history` anterior, huella del delta y revisión exacta. En main, constancia de Free del mismo delta. |
| Escritura controlada | Permiso independiente `phase=write` para la versión, la acción, el delta, el destino, la rama, el historial, el propietario y el plazo. La huella de permiso y la exclusividad las aporta el custodio. |
| Push y entrega con versiones | `phase=applied`, `approved=true`, `applied=true`, historial final y SHA y árbol exactos. En Pro, `freeReceipt` debe vincular el recibo vigente del mismo delta en Free. |

El control de CI comprueba los recibos agregados `MIGRACIONES_FREE` o `MIGRACIONES_PRO` contra sus variables `_SHA256`. Cada uno identifica repositorio, rama, origen, commit, árbol, `schema`, `baseline`, `history`, `compatible` y vigencia `issuedAt` y `expiresAt` en milisegundos UTC. El pin cubre los bytes UTF-8 exactos. No introducir SQL, claves, datos de usuarios ni permisos de escritura en esas variables. El manifiesto vacío no exige configurar variables.

## Ejecución y retorno

`db/ejecutor.mjs` expone `forecast` y `execute`. El adaptador PG17 del banco en `tests/pg17/migraciones.mjs` es el único que realiza transacciones. La política exige una comprobación previa y una relectura posterior, incluida la pérdida de acuse. El adaptador de laboratorio usa un socket Unix de vida limitada, sin conexión exterior. Una respuesta incierta se concilia mediante lectura, sin reenvío. El retorno es explícito y exige su propio permiso. Free precede a Pro y el retorno sigue el orden inverso.

Antes de cualquier uso real faltan un adaptador privado revisado, custodia independiente de los pines, verificación del proyecto y del historial instalado, exclusividad del escritor, aprobación del titular y prueba de respaldo y retorno. Debe descartarse la doble aplicación por la integración nativa. CI, Pages y los constructores carecen de vía de escritura. La identidad física solo sirve dentro de su propia instancia. La simulación no acredita la instalación de una migración en proveedores ni habilita la salida de producción.

## Pruebas

Con las dependencias fijadas de web ya instaladas, desde la raíz con Node 20.20.2 y PG17 en una sesión aislada, sin privilegios y sin red.

```bash
node --test tests/catalogo/migraciones.test.mjs
bash tests/pg17/compile-queue.sh tests/compiled
bash tests/pg17/run.sh
```

El banco crea y detiene un clúster desechable. Ejecuta H2, genera dos historiales sintéticos de 85 y 26 filas, comprueba el orden, los duplicados, la deriva del objeto, el fallo transaccional y la pérdida de acuse. A continuación ensaya el manifiesto real y el retorno en bases nuevas. El caso sintético se ejecuta también con el manifiesto vacío. Las tablas y datos de prueba se crean exclusivamente durante el ensayo.
