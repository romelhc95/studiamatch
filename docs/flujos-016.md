# Servicio de catálogo y entrega por cambios

La instalación 016 de certificación deja vacías las fuentes y las capturas del servicio. Ninguna migración previa cambia. Las órdenes históricas se conservan para consulta y regresión. La vía de servicio cierra si encuentra un plan u orden del piloto. Desvincular los lanzadores antiguos antes de montar el servicio.

## Iniciar y revisar

En **Actions → Flujos de catálogo**, elegir develop o main y ejecutar. GitHub debe conocer el archivo en la rama predeterminada. El trabajo valida rama protegida, revisión vigente y primer intento. Ejecuta FG1, FG2 y FG3 en orden con un resumen por paso. Solo acepta inicio manual. No se usa una etiqueta.

En **Administración → Horarios**, elegir **Ejecutar ahora** en la tarjeta de una estación. Requiere sesión vigente, MFA, rol Admin, cuota y una vista vigente de un uso. El aviso confirma la solicitud, no la captura. El despertador recoge la solicitud en su siguiente minuto. Caduca en cinco minutos. Actualizar para consultar las últimas diez ejecuciones de cada estación. Cada una muestra la hora de Lima, motivos de inicio, estado, duración y detalle de capturas. Una ejecución sin fuentes elegibles figura como **Sin capturas** y sustituye el resultado anterior. Un error HTTP conserva su código. La duración de una ejecución abierta corresponde al tiempo transcurrido hasta la consulta.

**Editar** permite elegir días, hora y pausa con motivo. Solo FG1 ofrece el último domingo. El inicio manual conserva la fecha de calendario y funciona con el horario apagado. La autorización de fuente, los límites y el permiso público siguen siendo obligatorios. No confundir la pausa de horario con la retirada de la fuente.

| Ambiente | Calendario inicial de Lima | Disparo manual |
|---|---|---|
| develop | Sin programar en una base limpia. Se respetan horarios explícitos guardados | Actions y Admin |
| main | FG1 el último domingo del mes a las 00:00, FG2 a diario a las 00:00, FG3 a diario a las 06:00 | Actions y Admin |

Montar **un solo** dispatch por ambiente con evento programado cada minuto (`* * * * *`). No añadir otro reloj a GitHub. El sondeo reclama las estaciones coincidentes antes del trabajo y procesa FG1 antes de FG2. Un corte no autoriza repetir el evento. La fecha de reserva de calendario impide consumir dos veces la misma ventana. Las señales perdidas no se recuperan retroactivamente. Cada captura se identifica por ejecución, estación y paso. Hay exclusión de capturas simultáneas por origen. Los inicios independientes siguen sujetos al intervalo y cuota, no constituyen una exclusión diaria del inicio manual.

## Coincidencias y conciliación

La tabla privada routine_execution registra una ejecución por estación desde la reserva. routine_run guarda las capturas relacionadas. Hay un índice único para la ejecución abierta de cada estación y otro para cada origen en vuelo. Si coinciden en el mismo minuto el botón de Admin, la ventana prevista y una señal de Actions, se conserva una ejecución con los tres motivos. Se registra la fecha de la ventana solo cuando efectivamente corresponde. El disparo que se suma queda sin trabajo propio. En Actions esto puede verse como idle. La comprobación definitiva es el historial del portal.

Una captura abierta durante al menos 30 segundos sin resultado, o una ejecución abierta durante 45 minutos, exige conciliación. No reenviar la señal ni el GET. El custodio debe cotejar el ambiente, estación, identificador de ejecución, trabajos pendientes y registros independientes. Si no hay certeza sobre el efecto de la captura, conservar la incertidumbre. Para cerrar de modo conservador, el custodio de instalación bajo postgres y rol temporal sm_catalog_owner puede invocar la función privada routine_reconcile con estación, ejecución exacta y huella única de 32 bytes de la constancia. Verificar esos datos antes de la llamada y retirar la pertenencia temporal en la misma transacción. La función confía en el custodio para acreditar la constancia, rechaza cierre anticipado o repetido y nunca acepta resultados de negocio. Mantiene la fecha de la primera ausencia y no inventa un estado HTTP. Una ejecución conciliada no se reutiliza. Esta operación no está disponible en el portal ni en la RPC del emisor.

## Registro y calidad

El custodio controla routine_source bajo el propietario temporal de catálogo. Registrar solo directorios y perfiles acreditados con semilla, origen, huella del par, reglas de URL, límite diario, separación y vigencia. Una edición de política incrementa su revisión. La inserción deja el origen deshabilitado por defecto. No se activa el perfil del piloto. Consultar el formato en tests/pg17/routine.mjs sin trasladar los datos de ensayo.

* FG1 registra instituciones candidatas desde directorios JSON-LD autorizados. El descubrimiento no concede acceso a nuevos dominios.
* FG2 elige una institución por ejecución según antigüedad, sigue solo enlaces autorizados del perfil o una entrada directa y valida los pilares de 011, identidad y fecha. No usa motores externos. Una incidencia entra en la cola editorial con su enlace. Es una revisión de evidencia, sin inventar una edición editable. Corregir la fuente o regla acreditada y capturar de nuevo.
* FG3 comprueba las fichas calificadas. Prioriza las URL sin vigilancia anterior y después la de vigilancia más antigua, incluso si pertenecen al mismo origen y comparten cuota. Fecha diferente o evidencia inconsistente impide la lectura. Un 404/410 inicia la gracia y otro posterior a 72 horas permite baja terminal. Un 503 no la cancela. Un cambio de fecha requiere nueva captura válida y monitor posterior.

Site de certificación exige permiso del origen con publish_until vigente, modalidad y demás datos completos, inicio vigente, captura de menos de siete días y monitor 200 posterior concordante de menos de 24 horas. Usar el modo CERT_NUEVA_PILOTO 016 con corte service-016 independiente. Contacto cerrado. Calcular la capacidad antes de activar. Con más de siete instituciones y una rotación diaria algunas evidencias caducarán. Un retraso de FG3 también puede dejar un intervalo sin visibilidad.

## Aislamiento y despliegue

Compilar con scripts/certificacion/acciones/build.mjs y las dependencias fijadas de los dos paquetes. Los módulos pulso y pasarela se conservan solo por compatibilidad de pruebas históricas.

1. Fijar BRANCH y COMMIT por pasarela routine-gateway. Los hosts de trigger.mjs son referencias de montaje. La audiencia de Actions incluye rama, estación y paso. El receptor coteja el HEAD protegido. No se admiten secretos de publicación en Actions.
2. Vincular PUBLIC_SOURCE a public-source sin ruta pública y restringir PUBLIC_ORIGINS y PERMITTED_URLS mediante listas JSON independientes. El montaje de salida debe excluir DNS privados y destinos internos. Se rechazan redirecciones y no se reenvían cabeceras del solicitante.
3. En certificación configurar el ámbito HTTPS routine del contrato 008 con clave independiente. Revisar con Seguridad la superficie sm_routine accesible a anon solo con firma y control de repetición. El panel mantiene su propia identidad y firma. No dar permisos de tabla al navegador.
4. En main vincular PRODUCTION a Production y ADMIN_PRO_FLOWS a ProductionSchedule del paquete production, en dos instancias distintas con PRO_SCOPE routine o panel, PRO_PUBLICABLE, PRO_HTTPS_KEY y PRO_WITNESS propios. Se rechaza mezcla con certificación. El servidor de Pro debe acreditar por separado los RPC sm_panel y sm_routine, incluido poll bajo bloqueo, valores iniciales defaults solo si no existe configuración, historial y revalidación de sesión. Esta migración de Free **no instala** esos contratos en Pro. El botón en Pro se limita al vínculo exclusivo de operaciones de horario.
5. Montar Release como se indica abajo. Es independiente del reloj de FG y no inicia capturas.

El repositorio aporta el receptor y los adaptadores, no las capacidades de publicación del titular. Ensayar con dobles antes de vincular. Quedan por validar recursos de red, cuotas, permisos y contratos en cada destino. Cada ejecución tiene un máximo de 100 pasos por estación. Una separación superior a 60 segundos detiene el conductor antes de seguir. Verificar también límites del runtime y carga del sondeo antes de activar.

Para retirar, detener el despertador y los dos ingresos manuales, conciliar reservas pendientes, deshabilitar orígenes y retirar vínculos y secretos propios. Conservar el historial. La inversa Git no desinstala SQL. Una base ya actualizada requiere una migración compensatoria revisada.

### Coincidencia entre estaciones

Si Actions se incorpora a una ejecución abierta, recibe `joined`. El cliente consulta exclusivamente el cierre de esa ejecución con `watch` y su propia audiencia OIDC. Hace hasta 30 consultas separadas por cinco segundos. Solo `closed` permite seguir. Una respuesta dudosa, una conciliación o el agotamiento del plazo detienen el avance y requieren revisar el historial antes de proceder. No se repite la captura.

El reloj reserva primero las ventanas y espera antes de tomar FG2. En la base, el mismo bloqueo serializa el cotejo de FG1 y la toma de FG2. La ventana registrada se conserva aunque falle la espera. El adaptador de producción debe admitir también `watch` con la misma semántica y aislamiento de ejecuciones.

### Release después del merge

La única entrada que inicia una entrega es el sondeo de Release cada cinco minutos por ambiente. No añadir workflow_run, otro aviso o un segundo publicador. Los dos trabajos de Catálogo siguen sin credenciales de despliegue. El receptor relee la ejecución push aprobada, la rama protegida, la revisión independiente del SHA del PR, el merge, su primer padre y los archivos afectados. No pide una segunda aprobación.

Preparar dos directorios distintos, cada uno con release.mjs del build de acciones. Generar en cada uno su descriptor desde la raíz de la copia revisada. BRANCH debe ser develop o main y INITIAL_HEAD el SHA instalado, cotejado en ese ambiente antes de la primera entrega.

```sh
node scripts/certificacion/acciones/release-config.mjs "$BRANCH" "$INITIAL_HEAD" > "$DESTINO/wrangler.json"
```

El descriptor es una propuesta de montaje. Validar con el custodio nombres de servicios, propiedad del dominio, cuota, coste y los dos espacios SQLite independientes antes de usarlo. No conectar un segundo servicio al diario. Conservar su identidad en actualizaciones. El primer montaje y las actualizaciones del propio receptor son independientes de los componentes que entrega.

* En develop, DATABASE solo implementa effective(). Debe acreditar por lectura independiente el SHA, árbol, componente y destino de la instalación nativa de Free. No se envía SQL. SERVICES, FLOWS y ADMIN reservan antes de publicar y exigen esa misma comprobación. Cada vínculo privado tiene alcance exclusivo por ambiente y componente. publish recibe únicamente component, target, sha, tree y before. effective devuelve component, target, sha y tree del corte efectivo.
* En certificación, la integración Git de Pages es el único publicador web. No hay vínculo PAGES. Tras validar CI y esquema, la compilación consulta por GET el dominio fijo release-cert.studiamatch.com en /ready/COMMIT/ARBOL. Espera hasta 24 intervalos de 15 segundos ante 425. Solo 204 permite avanzar. Revalida sin espera antes de mover el export a out. La consulta comprueba el diario y relee las versiones efectivas, nunca inicia la entrega. Rechaza redirecciones. Configurar ausencia de caché y limitar solicitudes en el perímetro de esa ruta de lectura. El dominio y el servicio deben estar operativos antes del primer build que los necesita. Un fallo conserva la versión web anterior.
* En main no se habilita la consulta de certificación. El vínculo DATABASE es exclusivo de Pro. PAGES publica en último lugar mediante el constructor y los controles de producción existentes. Excluir cualquier despliegue Git paralelo allí. No reutilizar un vínculo de Free.
* Un corte sin cambios de aplicación solo mueve la referencia del diario tras verificar CI y revisión. Serializar merges por rama. Si el primer padre difiere del último corte, hay paginación, falta revisión o no hay acuse inequívoco, detener y conciliar por separado. Un componente reservado deja la entrega pendiente aunque se pierda la respuesta. No reiniciar el diario para repetir. La salida automática no cubre la reparación de un incidente.
* Para retirar, pausar el cron de Release, comprobar pendientes y conservar el diario. Revertir el consumidor de Pages antes de retirar su consulta. El retorno del código no revierte efectos ya aplicados ni la BD.
