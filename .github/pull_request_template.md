<!-- Plantilla reutilizable. Completar con la evidencia del candidato real antes de abrir o actualizar el PR.
Marcar únicamente comprobaciones realizadas. Enlazar las fuentes vigentes y el registro de impacto.
Mantener fuera del PR los documentos privados del cliente, los secretos y los datos personales. -->

## Resumen

<!-- Describir el cambio, requerimiento o criterio del cliente, alcance autorizado y veredicto acotado.
Identificar rama, base, SHA completo y manifiesto de fuentes, build y resultados. Si hay trabajo
sin confirmar, registrar su diff y huella. Enlazar estado, atestación y evidencia sanitizada. -->

## Evidencia De Este PR

<!-- Indicar comandos y casos ejecutados, fecha, ambiente, entradas, configuración y grado de prueba
(mock, runtime o remoto). Enlazar artefactos sanitizados recuperables. Distinguir NO-EJECUTADO
de PASS y evidencia histórica de vigente. Registrar el SHA completo observado en cada fila.
En Free y Pro se permiten las lecturas dentro del alcance autorizado. Las escrituras y los cambios
de esquema (DDL) requieren autorización específica previa para cada destino. Enlazarla por separado.
Para CI indicar evento, ejecución, intento y job. Para Pages indicar versión, origen del build,
dominio y comprobación de contenido. Distinguir push automático de ejecución manual.
Para Admin identificar versión del Worker y estado de acceso. Para BD indicar destino y
huella de la consulta o migración. Un SHA de código no acredita por sí solo una operación.
Usar N/A justificado o pendiente cuando corresponda. No deducir despliegues del resultado de CI. -->

Consultar [ejecuciones de GitHub Actions](https://github.com/romelhc95/studiamatch/actions) y [commits de develop](https://github.com/romelhc95/studiamatch/commits/develop/). Vincular la ejecución y el commit exactos en la matriz.

| Entorno y operación | SHA completo | Evidencia y resultado | Autorización y límites |
|---|---|---|---|
| GitHub CI · catalogo-ci | | | |
| Pages web · develop · certificación | | | |
| Worker Admin · certificación independiente | | | |
| Supabase Free · lectura autorizada | | | |
| Supabase Free · escritura o DDL con autorización específica | | | |
| Web · main · www con autorización específica | | | |
| Worker Admin · producción con autorización específica | | | |
| Supabase Pro · lectura autorizada | | | |
| Supabase Pro · escritura o DDL con autorización específica | | | |

## Avances Del Cambio

<!-- Registrar rutas incluidas y excluidas, consumidores, contratos y cambios de mantenimiento.
Identificar trabajo en curso y artefactos. Cotejar el diff con el alcance aprobado y las protecciones. -->

| Componente/contrato | Cambio implementado | Consumidores/impacto | Evidencia |
|---|---|---|---|

## Pilares Obligatorios

<!-- Completar cada estado con el veredicto real o N/A justificado, responsable y riesgo residual. -->

| Pilar | Estado | Resultado validado y límites |
|---|---|---|
| Funcionalidad | | |
| Escalabilidad | | |
| Seguridad | | |
| Mantenimiento | | |
| Calidad | | |
| Rendimiento | | |

## Transicion Transparente

<!-- Describir el orden de los consumidores, la compatibilidad, la reversión y la recuperación.
Comprobar que se conserva la funcionalidad. Justificar fases no aplicables en cambios de
documentación o herramientas. Registrar únicamente despliegues efectivamente realizados. -->

| Fase | Alcance/resultado real | Evidencia / autorización cuando aplique |
|---|---|---|
| expand | | |
| compatibilidad | | |
| deploy | | |
| contract | | |
| Rollback/recuperación | | |
| No degradacion funcional | | |

## Evidencia Para Cliente

<!-- Enlazar criterio y atestación sanitizada, resultado por ambiente y pendientes. Distinguir
la aceptación local del cierre contractual remoto. Para excepciones indicar causa, prueba,
responsable, riesgo, vencimiento y aprobación humana. Usar cifras del candidato evaluado. -->

## Validaciones

<!-- Registrar solo resultados ejecutados, código de salida y casos. Para cada pendiente o N/A
indicar causa, riesgo residual y responsable. Identificar qué controles se ejecutaron en Docker. -->

| Validacion | Resultado/exit/casos | Ambiente/grado | Evidencia/límites/owner |
|---|---|---|---|
| Credential scan | | | |
| Python tests | | | |
| Python compile | | | |
| PostgreSQL DB Change Gate | | | |
| ESLint | | | |
| TypeScript | | | |
| Static build | | | |
| actionlint / ShellCheck | | | |
| UAT/runtime/integración | | | |
| security-audit / CI independiente efectivo | | | |
| CodeQL si aplica | | | |
| Cloudflare Pages / smoke preview | | | |
| Browser snapshot si aplica | | | |
| security-auditor | | | |
| Documentación / trazabilidad / fuente cliente | | | |

## Seguridad Y Datos

- [ ] El análisis automático y la revisión de los cambios confirman que el código y la evidencia están libres de credenciales, datos personales, firmas y tokens JWT.
- [ ] Se preservaron las claves de API, la identidad, las políticas de acceso por fila (RLS), los roles, la autenticación multifactor y la protección del último administrador cuando corresponde.
- [ ] No quedan hallazgos de gravedad alta o crítica. Se documentaron los hallazgos y las excepciones con su responsable y aprobación.
- [ ] Se obtuvo autorización expresa, separada y para el momento de ejecución antes de escribir en la base de datos, aplicar DDL, intervenir en secretos o producción, restaurar, programar tareas o activar procesos de escritura.

## Alcance Y Limites

- [ ] El requerimiento o la incidencia y el criterio de aceptación están vinculados. El PR enlaza la sesión de trabajo.
- [ ] La rama, la base, los cambios y las rutas incluidas respetan el alcance autorizado, sus controles y las protecciones de rama.
- [ ] Se identificó la evidencia vigente, la que se conserva y la que perdió validez por el impacto del cambio.
- [ ] Se detallaron las promociones, las operaciones remotas y la limpieza pendientes. Este PR no las autoriza.

## Checklist Tecnico

- [ ] Se ejecutaron en Docker las comprobaciones necesarias sobre el candidato exacto y se registraron los resultados reales.
- [ ] Se actualizaron la ficha de impacto, los consumidores, los contratos y la documentación técnica.
- [ ] Se revisaron el modelo y la constancia del cliente, los seis pilares, la transición y la reversión.
- [ ] Se completaron la revisión y la integración continua requeridas sin reducir controles ni omitir comprobaciones por resultados anteriores.
- [ ] Se distinguió la aprobación local del PR de la aprobación en el entorno de desarrollo. La siguiente promoción requiere una decisión independiente.
