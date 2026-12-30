> Referencia histórica del piloto. Para los flujos de servicio consulte [Flujos de catálogo](flujos-016.md).

# Ejecutar ahora desde Actions · certificación 014

Esta vía solo sirve para el plan único de [tres fichas de certificación](piloto-014.md). El PR no publica la pasarela, no crea etiquetas y no autoriza la ejecución. No activar el programador nocturno ni otro llamador privado simultáneamente.

## Montaje pendiente de aprobación

1. Revisar y proteger `develop`. Reservar en el repositorio público original una regla activa de repositorio para tags que incluya únicamente `refs/tags/cert-fg-014-*` o la referencia exacta, sin exclusiones. Restringir creación, actualización y borrado, revisar por separado quién puede omitir las restricciones y limitar la creación al custodio autorizado. Excluir modificación y reutilización. Verificar que el tag no active otras publicaciones. No cambiar la rama predeterminada.
2. Contrastar la revisión aprobada, las protecciones, la identidad del propietario y el plan de 014 bajo custodia. Fijar el SHA Git de 40 caracteres del HEAD protegido como `COMMIT`. Con el digest privado de 64 hex minúsculas como `NIGHT`, calcular en privado `TAG` uniendo el prefijo `cert-fg-014-` y los primeros 32 hex minúsculos de SHA-256 de los bytes UTF-8 de `actions-014/v1\n<COMMIT>\n<NIGHT>` (saltos LF, sin LF final). La etiqueta será pública. Nunca incluir en ella el digest original, identificadores de personas, datos de las fichas o credenciales.
3. Empaquetar los dos módulos de esta misma revisión. Mantener la fecha de compatibilidad 2026-10-19 con `nodejs_compat` y `fetch_redirect_error`. No habilitar previsualizaciones, workers.dev, caché, captura de cabeceras o cuerpos, redirecciones, cron ni colas. Verificar integridad y coste antes de cualquier instalación.
4. Comprobar en dos inventarios independientes la topología exacta, protección del tag, permisos y vigencias, plan y versiones, un solo Workflow, una reserva duradera y un único origen de señales. Acreditar Admin con MFA, emisores separados, 28 pares inactivos, estaciones manuales sin mantenimiento, Site cerrado y sin enlaces de IA, inferencia ni permisos de publicación. Los dos inspectores de 014 conservan su veto por orden.

| Paquete | Únicos enlaces y textos permitidos |
| --- | --- |
| `pasarela.mjs` | `IMMEDIATE` al Workflow privado Immediate del otro servicio. Textos `COMMIT`, `TAG`, `OWNER_ID` y `RULESET` con `OWNER_ID` fijado en `18040405` y el ID decimal de la regla verificada en `RULESET`. |
| `pulso.mjs` | Clase Workflow `Immediate`, enlace propio `IMMEDIATE`, Durable Object SQLite `ONCE` a la clase `Once` con espacio persistente exclusivo. `WITNESS` al punto privado Witness de lectura, `COORDINATOR` al punto Night y textos `COMMIT` y `NIGHT`. Sin entrada HTTP. |

Solo la pasarela necesita una entrada HTTPS y únicamente si se autoriza aparte. El cliente fija el subdominio `fg014-<sufijo del tag>` bajo `studiamatch.com`, TLS normal y ruta única `/pulso`. Nada selecciona otro host o una CA. Denegar el resto de rutas y consumidores, evitar registrar Authorization, limitar abusos y comprobar la posibilidad de retirar esa entrada. Night conserva su único consumidor privado Once, con cero disparadores propios. No dar a la pasarela credenciales de despliegue, enlaces a Night, acceso a PG o al inventario. El enlace de Witness no entrega claves ni JWT al llamador.

## Orden y comprobaciones

- El titular comprueba las tres fichas, indica el motivo y confirma **Ejecutar ahora** una vez en Admin con MFA. Releer el consentimiento vigente antes del tag. El piloto dura cuatro horas, con los últimos cinco minutos para el cierre. Una elección nocturna no admite este canal.
- Solo con autorización adicional, crear una única etiqueta ligera protegida en el SHA fijado. Actions admite el evento de creación por push en el repositorio original. Usa un runner hospedado, lectura del contenido y permiso de identidad de job. El cliente comprueba el evento y la revisión local, relee la etiqueta y la cabeza protegida de develop. No usa secretos del repositorio ni credenciales de la base, de despliegue o de IA.
- La pasarela verifica RS256 y claves del emisor de Actions por HTTPS, repositorio e IDs, visibilidad, propietario, referencia, SHA, evento, archivo del workflow, intento 1 y runner hospedado. Exige el [sujeto inmutable de GitHub](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims) `repo:romelhc95@18040405/studiamatch@1510608913:ref:refs/tags/<etiqueta>`, audiencia exclusiva por tag, ordinal y método y vigencia corta (edad máxima de 60 s para iniciar y 165 s para consultar). Antes de **cada** creación consulta la regla de tags por ID, el tag ligero y la rama protegida, incluso si el token omite el indicador de protección. Se rechaza el sujeto anterior sin IDs. La referencia `workflow_ref` conserva el formato `romelhc95/studiamatch/.github/workflows/piloto-014.yml@refs/tags/<etiqueta>` y `workflow_sha` debe coincidir con `sha` y `COMMIT`. Una contradicción o consulta fallida cierra el paso. Verificar previamente que el repositorio suministra esas declaraciones, que la regla es visible por lectura pública y que hay capacidad para hasta 54 consultas públicas desde la pasarela y dos desde el cliente, además de las claves del emisor. No hay credenciales alternativas.
- Cada POST sin cuerpo inicia una instancia por su ID fijo, sin argumentos. GET solo lee esa instancia. Un paso sin reintento y un objeto persistente por piloto atan el primer run y los ordinales consecutivos. Witness exige el plan exacto, `now`, estado vigente y sin efectos previos al inicio. El consentimiento procede del control de Admin de 014. La base conserva la prueba personal y revalida al consumir. Actions no aprueba ni recibe la identidad.
- Once registra la reserva antes de llamar a `Night.advance()` una sola vez. Exige `RECORDED` y relee la misma historia con el nuevo efecto consumido, fuente y acción exactas antes de admitir otro ordinal. Hasta 18 transiciones en total. Sin origen o decisión, se omiten los pasos que carecen de respaldo y se verifica el cierre. La salida pública se limita a institución, etapa y progreso. Una decisión interna no habilita Site.

## Detención y retorno

Cancelar la ejecución no revoca el consentimiento ni detiene una operación en vuelo. Revocar en Admin y conciliar por separado los recibos y pares activos. Ante corte, falta de acuse, espera agotada o deriva, parar y conservar el espacio de Once. No relanzar, borrar reservas, crear otra etiqueta ni deducir ausencia de efecto por un fallo. Si el avance todavía está acreditado, la 014 permite el cierre compensatorio. Si el canal está detenido y hay un par abierto, aplicar la [recuperación bajo custodia](piloto-014.md) con autorización expresa y sin solapar emisores. Desconectar entrada y enlaces temporales, comprobar cero activos y preservar historial. El cambio se retira con la inversa del parche tras aislar el disparador. No hay migración de BD.

## Pruebas sin proveedor

Con Node 20.20.2 y los paquetes fijados ya descargados, en una copia limpia desde la raíz, ejecutar

```sh
npm ci --offline --prefix scripts/certificacion/acciones --ignore-scripts --no-audit --no-fund
npm ci --offline --prefix scripts/certificacion/services --ignore-scripts --include=dev --include=optional --no-audit --no-fund
node --test tests/catalogo/acciones-014.test.mjs tests/catalogo/migraciones.test.mjs
node scripts/certificacion/acciones/build.mjs "$(mktemp -d)/paquete"
```

CI de develop realiza la instalación fijada, las pruebas con identidad efímera local y el empaquetado sin pedir tokens de identidad. Estos ensayos no acreditan la entrega del evento en GitHub, los límites o la configuración de los servicios alojados.

La [lectura posterior de certificación](visibilidad-015.md) requiere el esquema 015 y autorización editorial separada tras los tres cierres. El piloto conserva Site cerrado durante la ejecución.

El montaje de inspección para nuevas ejecuciones se describe en [Observación 016](observacion-016.md).
