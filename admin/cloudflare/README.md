# Admin · Certificación aislada

El módulo `worker.mjs` responde 503 en cada ruta y método. La página informa del cierre y usa una política CSP que permite exclusivamente su estilo local. HEAD devuelve las mismas cabeceras sin cuerpo. El módulo requiere cero bindings y cero dependencias.

## Almacenamiento exclusivo de certificación

Para `studiamatch-admin-certificacion`, `certification.mjs` reexporta el Worker cerrado y la clase privada `AdminSession`. El paquete contiene solo `certification.mjs`, `worker.mjs` y `admin-session.mjs`. La propuesta `certification.metadata.json` define el único binding `ADMIN_SESSIONS` y la migración inicial SQLite. Mantener las vistas previas desactivadas en la configuración del subdominio. El Worker carece de rutas hacia la clase.

Cada objeto corresponde a una huella aleatoria de sesión. `issue(binding, expires)` acepta únicamente una huella SHA-256 y un vencimiento absoluto en milisegundos de hasta 30 minutos. `begin(binding)` entrega una revisión para la verificación privada y `confirm(binding, revision)` la consume una sola vez. El futuro servidor debe autenticar la identidad y revisar MFA, firma y cuota por separado.

La alarma elimina la huella, el plazo y la revisión al vencer. Cada operación comprueba también la hora. `revoke()` persiste el cierre antes de cancelar la alarma. La marca terminal impide reutilizar el objeto tras reinicio, revocación o caducidad. La base guarda únicamente metadatos de sesión. El transporte y la custodia de Auth requieren una integración posterior.

## Contrato de servidor para una posible activación

Los nombres siguientes describen la configuración futura, limitada a Supabase Free. Esta versión carece de un interruptor de activación. Cualquier apertura requiere una revisión del código y autorización independiente.

| Nombre propuesto | Requisito |
| --- | --- |
| `SUPABASE_FREE_URL` | Origen HTTPS del proyecto Free autorizado, validado en servidor. |
| `SUPABASE_FREE_PUBLISHABLE_KEY` | Clave publicable del mismo proyecto para el cliente de sesión. |
| `ADMIN_RPC_SIGNING_SECRET` | Secreto exclusivo del servidor para el puerto firmado de Free. |

El futuro servidor debe rechazar la configuración incompleta o de otro proyecto. Cada sesión necesita un cliente aislado y un puerto que consulte solo `admin_current_user_role` para el usuario verificado con TOTP y AAL2. La cuota por usuario debe confirmarse en el gateway. Ante rechazo o indisponibilidad, el acceso permanece cerrado.

Antes de conectar, verificar en certificación la firma, la cuota, los roles, la revocación y el cierre. Las pruebas actuales simulan las respuestas del puerto. El catálogo conserva su propio origen y el laboratorio de cuentas ficticias queda fuera del Worker.

## Estado privado local

`session.mjs` recibe una transacción inyectada. `sqliteSessions(storage)` usa `storage.sql.exec` y `storage.transactionSync` de un Durable Object con SQLite. Las instancias deben resolver la misma sesión al mismo almacenamiento. La fila contiene dos huellas, vencimiento fijo de 30 minutos y revisión. El identificador de usuario, el rol, la cookie original y los datos de Auth quedan fuera de SQLite.

Cada lectura requiere una nueva identidad verificada por el adaptador. Un reinicio sin proveedor de identidad válido deniega y revoca la sesión. Un resultado tardío se descarta si cambió la revisión o desapareció la fila. La salida elimina la fila antes de iniciar el cierre remoto. El servidor debe enviar de inmediato la respuesta local y tratar `settled` por separado. El cierre tardío solo informa del resultado remoto.

El componente permanece aislado. Una integración futura debe verificar origen y CSRF en las mutaciones, asociar la identidad a la sesión y comprobar la recuperación del proveedor. El almacenamiento por sí solo no recupera una sesión Auth.

## Comprobación

Desde la raíz, `node admin/cloudflare/worker.test.mjs` comprueba la página, las cabeceras, el aislamiento y el ciclo de sesión. Node 20 usa un almacén simulado y Node 22.24 permite repetir los casos con SQLite en memoria. `catalogo-ci` ejecuta también las pruebas del adaptador y la continuidad entre pestañas. Si cambia el estilo, actualizar su huella en la CSP.
