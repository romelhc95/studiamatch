# Paquetes privados de certificación sobre 007 y transporte 008

En el piloto [013](ordenes-013.md) prevalece el montaje manual de órdenes. Flow debe quedar sin `CERT_ENGINE`, Approve recibe el documento completo y Site permanece cerrado. El transporte sigue en 008.

Para el esquema actual consultar [perfiles, autorización y lectura de 011](calidad-011.md). El transporte sigue en 008.

Usar junto con [operación y retorno](operacion-007.md) y el [contrato de Admin](../admin/cloudflare/README.md). La preparación no habilita cuentas, origen, firma, cuota, trabajos ni correo. Mantener las rutas públicas existentes. Los servicios auxiliares son módulos RPC privados de Workers, sin ruta, cron, listener HTTP ni workers.dev. No entregar un binding de servicio al navegador. Desactivar el registro de entradas, cabeceras, valores, SQL y errores remotos.

## Compilación y montaje

En una copia de empaquetado, con Node 22, dependencias bloqueadas de web y de scripts/certificacion/services (incluido esbuild para la plataforma) y la misma compilación Next aprobada que sirve la portada, conservar .next, out y las fuentes de ese build. Ejecutar en la raíz, usando como primer argumento del compilador el directorio real del build, incluso cuando se haya creado en un workspace temporal.

```bash
export NODE_PATH="$PWD/web/node_modules"
STUDIAMATCH_BUILD_TARGET=certificacion node admin/cloudflare/compilar-previa.cjs web admin/cloudflare
node scripts/certificacion/services/build.mjs ../paquetes-privados
```

Usar directorios de salida nuevos. Si la compilación vacía limpia su workspace, empaquetar antes de limpiarlo o repetirla en aislamiento y cotejar los CSS del manifiesto y las tres fuentes. Mantener los módulos fuera de Pages. El panel incluye la maqueta React y el CSS compilado con fuentes locales. Renderizar en la misma modalidad estática o por ediciones que la web.

## Compatibilidad por servicio

Conservar el descriptor cerrado anterior. Preparar ocho módulos ESM autónomos con `compatibility_date = "2026-10-19"` y `nodejs_compat`. En Admin, Enrol, Panel, Flow, Approve, Custody y Site añadir `fetch_redirect_error` para rechazar redirecciones antes de transmitir una segunda petición. Manual solo necesita `nodejs_compat`. Conservar los namespaces SQLite y cuotas de Admin y Site. Quitar enlaces de base anteriores. No montar controladores PostgreSQL, cadenas de conexión ni rutas alternativas.

## Transporte 008

1. Antes de autorizar la migración contrastar clúster, historial exacto de siete versiones, `pilotGuard`, recibo y estado de los 28 pares. Debe haber cero clientes de BD o los cinco bloqueados, sin grupos. En un entorno autorizado comprobar primero con reversión que el instalador ordinario puede usar temporalmente `authenticator` para crear la función privada que verifica su propio TLS. Poder cambiar de rol por sí solo no acredita este permiso. 008 devuelve los permisos temporales dentro de la sentencia y comprueba el inventario final antes de confirmar. Si la plataforma lo impide, detenerse.
2. Tras instalar verificar `httpsGuard` de `db/free-nueva/contrato.mjs` con `search_path=pg_catalog`, historial, 28 tablas privadas con RLS forzada y las dos nuevas vacías. Autorizar la custodia y la ventana de cada servicio por separado. Desde sesión administrativa directa de `postgres`, bajo transacción y bloqueo de instalación, habilitar temporalmente solo SET de `sm_admin_reader` por el mismo patrón del operador de membresía. Mediante parámetros protegidos provisionar en `admin_privado.https_keys` una fila por ámbito con `scope`, `k` de 32 bytes aleatorios únicos, `starts` y `expires` finitos. Restituir el rol, revocar el enlace temporal, verificar otra vez `httpsGuard` y cotejar únicamente ámbitos y plazos. Exigir un canal de custodia sin exposición de valores en trazas antes de aprovisionar. El paquete deja las claves sin provisionar.
3. En cada servicio fijar `CERT_SERVICE` al ámbito exacto de la tabla siguiente, `CERT_VERSION=20261229032727`, `CERT_AUTH_PUBLICABLE` con pin de certificación y `CERT_DB_WITNESS` de 64 caracteres hexadecimales minúsculos. El testigo es SHA-256 de la concatenación UTF-8 con separador `|` de `studiamatch-cert-v2`, nombre de clúster, base y OID de `admin_privado.signing_keys`. Entregar solo su `CERT_HTTPS_KEY` en hexadecimal minúsculo mediante el almacén de secretos del servicio. Separarla de la firma interior de Admin y del emisor de Auth. No registrar cuerpos ni cabeceras. Rechazar la coexistencia de variables de conexiones anteriores.
4. Comprobar los cinco `databaseReady()` privados sin efecto de negocio. Cada operación usa un solo POST HTTPS al proyecto fijado, `/rest/v1/rpc/sm_` seguido del ámbito. El cuerpo firmado HMAC-SHA-256 vincula destino, versión, ámbito, operación, argumentos, nonce, segundo de emisión y, cuando procede, sesión. Máximo 65536 bytes antes de envolver, respuesta de hasta 1049600 bytes, espera de 6500 ms. Sin SQL en tránsito. El servidor exige la ruta interna exacta, TLS del backend, usuario de sesión `authenticator`, rol de petición y ausencia de `Prefer`. El Worker envía `apikey` sin Bearer para las rutas de máquina. La puerta de entrada puede dejar que PostgREST resuelva el rol anónimo o añadir un JWT breve propio. 008 exige `role=anon` y permite únicamente fechas Unix numéricas `iat`, `nbf` y `exp` vigentes y destino coherente si se indica. El campo `ref` debe coincidir con la referencia del proyecto, `iss` con Supabase (`supabase`), el origen fijado o su emisor de Auth, y `aud` con `anon` o el origen fijado. Se rechazan sujeto, sesión, privilegios y campos desconocidos. Si cambia este contrato, mantener el servicio cerrado y contrastar los metadatos del gateway sin registrar valores.
5. Para `panel_command` y `enrol.complete` transmitir en privado el JWT del usuario verificado exclusivamente en la petición correspondiente. Exigir AAL2, emisor y plazo válidos, TOTP no futuro, sujeto y sesión concordantes. El alta requiere TOTP de menos de cinco minutos. En Panel rige el máximo fijo de 30 minutos desde la emisión de la sesión del Worker. Cada operación vuelve a comprobar el rol, la generación y la membresía activa. El segundo factor debe constar desde el último cambio de membresía. No se amplía la sesión al consultar el panel ni se modifica la vigencia del formulario previo a la contraseña. PostgREST valida el JWT. Las operaciones de 007 siguen comprobando la autorización de negocio. En el resto basta la clave publicable junto con la firma del servicio. Cotejar el recibo por versión, ámbito y nonce. Salvo disponibilidad, la transacción reserva el nonce hasta el fin de los 30 segundos del sobre, incluso si el JWT vence antes. Un corte exige conciliación independiente antes de cualquier decisión nueva. No reenviar.
6. Para retirar o rotar, pausar el servicio, cerrar su intervalo por el mismo canal privado, conciliar operaciones inciertas y esperar a que terminen los sobres en vuelo. Sustituir únicamente la clave del ámbito detenido y su intervalo sin borrar recibos, retirar la anterior del Worker y volver a comprobar la sonda. Mantener las siete versiones previas y el historial de 008. Ante duda dejar desactivados los enlaces y la lectura positiva.

## Comprobaciones antes de activar

Tras las migraciones, `catalogo-ci` ejecuta [pruebas HTTPS](../tests/catalogo/servicios.test.mjs) y [empaquetado](../tests/catalogo/paquetes.mjs), compila la vista previa, comprueba los ocho módulos y su sintaxis. PG17 prueba la transición y reversión en `migraciones-free`. Ninguno de esos trabajos acredita la forma del gateway alojado ni el TLS del segundo tramo. Comprobarlos por separado antes de habilitar servicios.

## Separación obligatoria

| Módulo y ámbito | Consumidor y contrato |
|---|---|
| enrol.mjs · enrol | CERT_ENROL de Admin. ready, deadline, send y complete. CERT_AUTH_PUBLICABLE bajo el pin del proyecto, CERT_AUTH_INVITE_KEY solo en el emisor aislado, CERT_AUTH_POLICY y CERT_AUTH_POLICY_SHA256 externos según el contrato del plazo de Auth. Solo invita y comprueba usuario en el Auth fijado. La credencial del emisor puede tener privilegios adicionales en origen y requiere custodia y aprobación específicas. |
| panel.mjs · panel | CERT_PANEL de Admin. ready, command sobre el cuerpo firmado y contexto privado por petición y render de los campos de ficha con marcador aislado. Sin token de sesión en el SSR. |
| site.mjs · site | INFORMATION de Pages. CERT_MODE editions para el entrypoint por defecto o static para StaticSite, nunca intercambiarlos. CERT_PERMIT y CERT_PERMIT_SHA256 del permiso independiente correspondiente. El modo por ediciones exige el mismo pin CERT_NUEVA_EDICIONES_SHA256 en Pages. No expone el corte privado. |
| approve.mjs · approve | El custodio independiente conserva Origin.approve. Solo el entrypoint por defecto con admit puede vincularse como CERT_APPROVER del ejecutor. |
| flow.mjs · flow | run desde un conductor privado autorizado. Solo manual y con aprobación por orden. Mantener pausado hasta homologación. |

En admin.mjs conservar los ajustes de firma, plazo, sesión, origen, cuota y clave publicable del Worker. Añadir CERT_PANEL_VERSION igual a 20261229032727, CERT_INVITE_TTL y los dos servicios. Si procede enlazar CERT_CUSTODY. El alta exige ambos ready antes de verificar la invitación y el acuse de complete tras MFA. El acuse corresponde al COMMIT de la membresía y la auditoría de 007. Ante cierre incierto conciliar antes de otra actuación. La recuperación con factor existente no consume una reserva. El custodio debe verificar el titular y ejecutar la reserva única por el contrato privado de 007 antes de invocar send. No se añade ruta de administración de Auth.

En site.mjs crear de forma separada el namespace SQLite InquiryQuota como CERT_CONTACT_QUOTA y custodiar CERT_QUOTA_KEY de 32 bytes hexadecimales. Un dueño transaccional permite tres solicitudes por minuto UTC por IP y por correo normalizado en este piloto. Conserva solo contadores por HMAC, descarta las ventanas anteriores en la siguiente consulta. Aprobar el umbral antes de habilitar. Los avisos siguen en el servidor de Pages según operación 007. Se exige registro previo y cada destinatario se reclama por separado. Sin configuración mantener la recepción cerrada.

## Una orden manual

[Procedimiento de estaciones y prueba de DMC](piloto-dmc.md). El módulo manual.mjs se empaqueta por separado. Instanciar Manual solo como Workflow privado y sin rutas públicas.

Tras identificar y activar el par del tipo elegido mediante el [contrato de doble aprobación de 010](operacion-007.md#autorizar-y-operar-una-pareja), fijar CERT_ORIGIN HTTPS sin ruta, CERT_INSTITUTION, CERT_PAIR y CERT_ORDER_SHA256 por separado en los dos servicios. El custodio verifica los bytes antes de fijar su propio pin. El ejecutor no puede elegirlo. No derivar aprobaciones del cuerpo recibido.

La entrada es la cadena JSON compacta exacta con kind, since y until en milisegundos Unix, order según operación 007 y únicamente los identificadores de extracción o comprobación necesarios. Máximo cinco minutos. Para kind run omitir scheduled. FG1 recibe la semilla exacta. Antes de FG2, usar kind origin con el objeto de approve_origin, incluido el segundo actor y su vencimiento. FG2 añade rule según courseReader y usa la URL de la candidatura aprobada. FG3 añade grant de la edición aprobada para monitorFor y exige en order la decisión y massFailure booleano ya cotejado. La autorización se renueva para cada orden. No repetir el mismo job. Un acuse incierto exige lectura independiente.

El único GET de origen consume datos estructurados, sin credenciales, parámetros ni redirección. Aprobar por fuera las exclusiones del perfil, la URL, DNS y el egreso público en cada ventana. El código no realiza resolución DNS independiente ni rastreo general. La admisión y el recibo se validan por 010. No habilitar lectores ni horarios sin esos controles.

El [contrato de Harvester](harvester-010.md) detalla la selección, las dos entradas de custodia, los permisos independientes y la conciliación. El modo inicial usa solo reglas.

## Retorno

Pausar y conciliar órdenes y avisos pendientes. Desactivar el par con su decisión independiente. Revocar la vigencia del permiso público y volver al catálogo cerrado verificado. Retirar bindings, versión y accesos del piloto tras cerrar los flujos pendientes. Mantener la protección de acceso y la historia de 007. No ejecutar SQL de reversión de instalación. Retirar el parche de código solo en copia limpia. La versión anterior permitía consumir invitaciones sin panel, por lo que no se debe restaurar el alta anterior en servicio.
