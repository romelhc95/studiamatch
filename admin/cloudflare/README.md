# Admin · Acceso directo

El Worker cerrado `worker.mjs` devuelve 503 sin cookies ni redirecciones. `certification.mjs` mantiene la referencia del cierre inicial de certificación. Los dos módulos de acceso de la tabla fijan su destino al importarse. Una petición solo puede coincidir con el origen HTTPS de su módulo.

| Entorno | Origen | Módulo | Descriptor | Proyecto |
| --- | --- | --- | --- | --- |
| Certificación | `https://admin-certificacion.studiamatch.com` | `certification-free.mjs` | `certification-free-quota.metadata.json` | Free |
| Producción | `https://admin.studiamatch.com` | `production-pro.mjs` | `production-pro.metadata.json` | Pro |

El descriptor de certificación conserva su namespace existente. El de producción describe la creación inicial de su propio namespace SQLite en un Worker independiente. No reutilizar la migración inicial en actualizaciones. Cada contador privado debe estar vinculado exclusivamente al Worker previsto. Verificar el nombre y destino de cada binding por separado antes de habilitar. No incluir secretos en los descriptores.

## Configuración de servidor

| Control | Certificación | Producción |
| --- | --- | --- |
| Activación explícita con `true` | `ADMIN_CERTIFICATION_ENABLED` | `ADMIN_PRO_ENABLED` |
| Origen HTTPS exacto | `ADMIN_CERTIFICATION_ORIGIN` | `ADMIN_PRO_ORIGIN` |
| URL de Supabase sin barra final | `SUPABASE_FREE_URL` | `SUPABASE_PRO_URL` |
| Clave publicable y huella SHA-256 | `SUPABASE_FREE_PUBLISHABLE_KEY`, `SUPABASE_FREE_PUBLISHABLE_KEY_SHA256` | `SUPABASE_PRO_PUBLISHABLE_KEY`, `SUPABASE_PRO_PUBLISHABLE_KEY_SHA256` |
| Prefijo de materiales y vínculos | `ADMIN_` | `ADMIN_PRO_` |

Para cada prefijo se requieren `SESSIONS`, `QUOTA`, `RPC_SIGNING_KEY_ID`, `RPC_SIGNING_VALID_UNTIL`, `RPC_SIGNING_SECRET`, `SESSION_SECRET`, `QUOTA_SECRET` y `MATERIAL_SHA256`. El plazo es una fecha UTC finita. Los tres secretos son valores hexadecimales distintos de 64 caracteres. El custodio proporciona por separado la huella SHA-256 en hexadecimal de los bytes UTF-8 de `JSON.stringify([project, keyId, signing, session, quota])` para el proyecto previsto. No registrar los valores. La referencia y la huella de la clave publicable están fijadas en `targets.mjs`. La mezcla de entornos, ausencia, discordancia o caducidad bloquean el acceso.

El verificador de materiales comprueba la coherencia de cada conjunto. La independencia de la custodia y los vínculos efectivamente instalados requieren comprobación externa. Mantener la activación deshabilitada hasta acreditar el gateway firmado del proyecto, el contrato de rol activo, el dominio, los bindings y la cuota. Una política de acceso anterior al Worker puede impedir el ingreso directo.

## Acceso y cierre

GET /admin/login sirve directamente el formulario de correo y contraseña. La cuota por IP y cuenta precede a Auth. El siguiente formulario pide seis dígitos de la aplicación TOTP. El servidor verifica la cuota por sujeto, la identidad, el factor TOTP registrado, AAL2 y el rol `admin` mediante `admin_signed_rpc` en el mismo proyecto. La consulta firmada consume cuota `rpc-read` en cada verificación. Solo entonces se emite la sesión. La lectura del panel vuelve a verificar el rol, muestra identidad activa y permite cerrar la sesión. La interfaz de cuentas de prueba queda fuera del Worker.

Sin sesión, GET `/`, `/admin/login/`, `/admin` y `/admin/` devuelven 303 a `/admin/login` sin conservar parámetros ni abrir sesión. Una navegación pública de nivel superior sin credenciales puede llegar desde otro sitio. Las solicitudes privadas y POST conservan la comprobación de origen. El formulario de acceso responde 200 y nunca devuelve a la raíz. Si hay sesión, visitar el formulario no la cierra. Un nuevo POST de acceso desde ese formulario exige CSRF y cierre local del propietario anterior antes de abrir un flujo en otro objeto.

El formulario anónimo vence a los cinco minutos. En el mismo objeto, SQLite conserva únicamente la huella de la referencia y el vencimiento absoluto en la fila única de `login_form`. Si se pierde la instancia, la coincidencia de la cookie permite continuar únicamente ese primer paso, sin renovar su plazo. Tras validar origen, campos y CSRF, el servidor consume la fila en una transacción y confirma la persistencia antes de consultar cuota y Auth. Una alarma limpia la fila abandonada. Si el POST nativo llega sin referencia vigente (también sin JavaScript), se mantiene el 403 HTML con enlace manual a `/admin/login`, sin redirección ni reenvío. Una sesión previa, el cambio de cuenta y Authenticator no se recuperan desde esa fila. El formulario de cambio de cuenta vincula su plazo al CSRF.

Solo el primer formulario anónimo incorpora un script fijo autorizado por huella CSP. Al continuar con datos válidos hace un GET de comprobación al mismo `/admin/login`, con la referencia CSRF en `X-SM-Login-Form`. El servidor reutiliza la referencia si le quedan más de 15 segundos. Con menos margen o sin cookie emite otra de 300 segundos en un propietario nuevo. La cookie auxiliar `__Host-sm-renew` se limita al inicio de sesión y nunca sustituye por sí misma las cookies de Authenticator o del panel. El servidor exige que el flujo original aún coincida o ya no esté presente. Una sesión u otro flujo bloquean la comprobación.

El script solo actualiza el campo CSRF antes de un único envío nativo. No lee correo ni contraseña. Si se interrumpe el GET, se oculta la pestaña durante la espera o se agotan los 10 segundos, los campos se conservan y se puede volver a pulsar Continuar o Enter cuando termine esa comprobación. Un nuevo intento manual descarta el aviso y exige otra comprobación. Una respuesta contradictoria o un retroceso del reloj bloquean el envío. Al iniciar el POST, el botón queda bloqueado incluso si se desconoce el resultado. No hay sondeo ni reintento automático.

Tras TOTP, el servidor redirige a `/admin/` y revalida la sesión. Un 401 por reinicio o caducidad en la lectura HTML del panel caduca la cookie y redirige a `/admin/login`. La API conserva 401. Un flujo perdido en el propio formulario puede sustituirse una vez sin repetir el envío de credenciales. Un formulario rechazado con respuesta HTML conserva el estado y `Retry-After` cuando corresponde, caduca el flujo y ofrece volver al inicio. Los rechazos tardíos se descartan si el flujo cambió.

El cierre invalida primero la sesión local. El formulario vuelve a `/admin/login` mediante 303 y el cliente API mantiene 204. Un acuse remoto incierto no restituye la sesión. Las cookies son opacas, Secure, HttpOnly y SameSite Strict. La custodia del cliente Auth es efímera. Sin ella el objeto revoca y exige nuevo acceso.

## Estado privado local

`session.mjs` recibe una transacción inyectada. `sqliteSessions(storage)` usa `storage.sql.exec` y `storage.transactionSync` de un Durable Object con SQLite. Las instancias deben resolver la misma sesión al mismo almacenamiento. La fila contiene dos huellas, vencimiento fijo de 30 minutos y revisión. El identificador de usuario, el rol, la cookie original y los datos de Auth quedan fuera de SQLite.

Cada lectura requiere una nueva identidad verificada por el adaptador. Un reinicio sin proveedor de identidad válido deniega y revoca la sesión. Un resultado tardío se descarta si cambió la revisión o desapareció la fila. La salida elimina la fila antes de iniciar el cierre remoto. El servidor debe enviar de inmediato la respuesta local y tratar `settled` por separado. El cierre tardío solo informa del resultado remoto.

Las mutaciones requieren origen y CSRF. El almacenamiento por sí solo no recupera una sesión Auth.

## Comprobación

Desde la raíz, `node admin/cloudflare/worker.test.mjs` comprueba la página, las cabeceras, el aislamiento y el ciclo de sesión. Node 20 usa un almacén simulado y Node 22.24 permite repetir los casos con SQLite en memoria. `catalogo-ci` ejecuta también las pruebas del adaptador y la continuidad entre pestañas. Las pruebas de ambos destinos se ejecutan en el paso de Admin de catalogo-ci mediante free.test.mjs. Si cambia el estilo, actualizar su huella en la CSP.
