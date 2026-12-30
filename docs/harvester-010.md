# Harvester de certificación · 010

Para el esquema actual consultar [perfiles, autorización y lectura de 011](calidad-011.md). El transporte sigue en 008.

[Operación y doble aprobación](operacion-007.md) · [Servicios privados](servicios-007.md) · [Prueba de DMC](piloto-dmc.md)

## Antes de autorizar una lectura

Requiere 009 exacta, 28 pares inactivos sin operaciones previas y sin motor configurado. Instalar por el canal de migraciones y exigir dos lecturas del esquema `20261229200357`. Los cinco servicios conservan el transporte 008 y su versión `20261229032727`. La migración no configura un modelo ni activa perfiles. No cambiar los permisos de API.

Solo el administrador autenticado con MFA vigente puede guardar el motor en **Administrar portal → Harvester**. Cada proveedor tiene su propio selector obligatorio de modelo y pide un motivo. El modelo guardado aparece seleccionado en su formulario y junto al horario. El otro selector queda sin elección. Cambiar el modelo del mismo proveedor usa la misma operación y no requiere recompilar. Guardar una opción reemplaza la anterior en `flow_control.engine` y registra la operación en `admin_privado.access_audit` con responsable, fecha, motivo y selección. Un cambio durante un lote vigente se rechaza. Ante un aviso incierto, conciliar la configuración y la auditoría antes de decidir. No escribir claves en el motivo.

## Configuración de despliegue separada

Preparar `custody.mjs` con `nodejs_compat` y `fetch_redirect_error`, sin rutas HTTP. En Admin vincular `CERT_CUSTODY` a Seal y en Flow vincular `CERT_ENGINE` a Engine. Limitar cada enlace a su función. No habilitar registros de argumentos, cuerpos o cabeceras. Para disponer de ambos proveedores a la vez en el selector, configurar los dos permisos siguientes en el servicio de custodia. Solo se usará el que guarda Admin.

| Opción | Requisito en custodia | Configuración en el panel |
|---|---|---|
| Solo reglas | Ningún proveedor | Elimina el motor y permite extracción local. |
| OpenAI | `CERT_OPENAI_ENABLED=1`, secreto `CERT_MASTER` de 32 bytes en hexadecimal minúsculo y egreso aprobado al endpoint de Responses | Introducir la clave de OpenAI en cada guardado de este formulario, incluso al cambiar de modelo. No se recupera la anterior. El servidor guarda un sobre AES-256-GCM ligado a proveedor y modelo. Elegir `gpt-4.1-mini` o `gpt-4.1-nano`. |
| Cloudflare Workers AI | `CERT_WORKERS_AI_ENABLED=1` y binding privado `AI` autorizado | Sin clave de formulario. Elegir `@cf/meta/llama-3.3-70b-instruct-fp8-fast` o `@cf/meta/llama-3.1-8b-instruct`. PG conserva el alias exacto sin el prefijo `@cf/meta/`. |

No compartir el secreto maestro con otros servicios. Sustituir la selección no revoca una clave externa. Antes de rotar el maestro pausar FG2, esperar el cierre del lote, seleccionar reglas y volver a introducir la clave de OpenAI tras la rotación. Desactivar permisos y quitar los enlaces tras el piloto. Guardar no prueba la disponibilidad, las cuotas o la validez en destino. Una llamada real puede consumir saldo y requiere autorización independiente.

OpenAI usa un único POST a `https://api.openai.com/v1/responses`, sin redirección, con `store:false` y JSON Schema estricto. Workers AI usa una única llamada a `AI.run` con formato JSON. Ambos requieren respuesta con solo `duration` y `mode`, texto literal o null. Los límites locales son 128 tokens de salida y 12 segundos de espera. El vencimiento no garantiza la cancelación de trabajo externo. Si el modelo no está disponible o la respuesta identifica otro modelo, FG2 se detiene sin confirmar una captura. No hay reintento ni cambio automático de modelo o proveedor. Consultar [salidas estructuradas](https://developers.openai.com/api/docs/guides/structured-outputs/), [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini/), [GPT-4.1 nano](https://developers.openai.com/api/docs/models/gpt-4.1-nano/), [binding de Workers AI](https://developers.cloudflare.com/workers-ai/configuration/bindings/) y [modo JSON](https://developers.cloudflare.com/workers-ai/features/json-mode/).

## Qué llega al modelo y cómo comprobarlo

La orden de estación no contiene modelo ni clave. Flow consulta el ajuste del lote admitido y revalida la orden antes de llamar. Usa solo fragmentos de vocabulario cerrado y coincidencia única de la descripción pública para campos ausentes. Si no hay evidencia utilizable no invoca un modelo. No envía HTML, contactos, perfiles, títulos, fechas o precios. Las dos capas comprueban las respuestas. Si el proveedor devuelve null se conserva el campo desconocido. Un error de transporte o validación corta el intento.

Una única admisión de FG2 por institución consume el caso incluso si se pierde un acuse. Ante incertidumbre detenerse. Verificar el lote, recibo y captura mediante lectura privada. El resultado de clasificación deja la procedencia junto a la huella en `stage_result.field_sources.inference`. `used` acredita un resultado aceptado por el servicio. Cuando vale true también constan proveedor, alias de modelo y dos booleanos para los campos completados. Cuando vale false, el curso procede de reglas. Un lote sin resultado no prueba ausencia de consumo. La auditoría editorial posterior sigue separada.

```sql
SELECT b.batch,b.phase,r.outcome,s.field_sources->'inference' AS inference
FROM catalogo_privado.flow_batch b
LEFT JOIN catalogo_privado.flow_receipt r USING(batch,station,institution_id)
LEFT JOIN catalogo_privado.intake i ON i.batch=b.batch AND i.item=r.item
LEFT JOIN catalogo_privado.stage_result s ON s.capture_id=i.capture_id AND s.stage='classified' AND s.done
WHERE b.station='FG2';
```

## Tres tipos y acreditación de edición

Una activación y un cierre por tipo. Los enlaces son propuestas para las órdenes privadas. El custodio debe comprobar las semillas, el origen y el permiso de lectura antes de activar. No gastar el alta si falta una comprobación. Para una ficha directa FG1 y FG2 reciben la misma URL. FG1 comprueba la identidad y el inicio antes de registrar la propuesta. Un segundo actor aprueba su origen antes de FG2. No ejecutar JavaScript de la fuente ni seguir redirecciones.

- Comercio electrónico. Mantener el [listado y la ficha DMC](piloto-dmc.md). Solo allí se admite equivalencia funcional del monitor.
- Aplicación con JavaScript. [DataPath](https://www.datapath.ai/rutas/bootcamp-data-engineer) requiere la semilla ya presente, una única instancia de curso y coincidencia del día civil entre la instancia, las dos respuestas de FAQPage y sus dos pares en el HTML. Separar 10 semanas, 30 sesiones y 120 horas académicas. [EducaciónIT](https://www.educacionit.com/curso-de-python-con-ia) queda excluida mientras no exista una fecha de inicio vinculada. La prueba positiva de esa alternativa solo usa una instancia sintética dentro del producto. Nunca activar ambas.
- HTML de servidor. La única ampliación propuesta es [Programa en Python](https://posgrado.utec.edu.pe/cursos/programa-en-python). Si falta en el perfil, la orden de alta debe incluir el campo de texto `extra_seed` con esa URL exacta, bajo doble aprobación de todos los bytes. El evento de alta conserva la decisión. La URL se incorpora exclusivamente a la proyección de semillas mientras el par esté activo. No cambia el perfil, su huella ni el recibo anterior. Omitir el campo al cerrar. Solo la etiqueta Inicio determina la fecha. Conservar la mención de asistencia presencial de Horario para revisión antes de publicar.

En las muestras de estas tres fichas no quedan huecos con evidencia literal utilizable por IA. La selección y las dos inferencias se ensayan aparte con descripciones sintéticas que sí requieren completar un campo. No suprimir información de las fichas para forzar una llamada.

## Reproducción

En copia aislada y sin red usar `node --test tests/catalogo/harvester.test.mjs`, el [banco workerd](piloto-dmc.md#validar-antes-de-una-orden) y el [banco de PG17](operacion-007.md). CI comprueba además los paquetes compilados y los recibos de laboratorio. Las pruebas usan dobles de los dos proveedores y entradas sintéticas. Revisar en destino los permisos, límites y respuestas antes de declarar aceptación.
