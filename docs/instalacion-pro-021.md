# C5 · Base limpia pro-021-v1

Candidato de laboratorio para PostgreSQL 17. Desde un checkout limpio con Node 20.20.2 en PATH, Linux, pgcrypto y PostgreSQL en /usr/lib/postgresql/17/bin, ejecutar sin root desde la raíz.

```sh
bash tests/pg17/free-nueva.sh --pro
node --test tests/catalogo/migraciones.test.mjs
```

El banco construye los esquemas gestionados mínimos en un clúster efímero aislado por socket Unix. Crea los roles de plataforma en el banco y ejecuta la instalación como postgres sin superusuario. No requiere ZIP, llavero ni semillas. Una sola fila técnica identifica la instalación. El banco prueba también el reinicio físico y destruye exclusivamente su clúster.

## Contrato de custodia

El módulo db/pro.mjs solo construye texto SQL. El ejecutor histórico de db/ejecutor.mjs y sus recibos siguen separados. Un destino con historial previo, incluido el histórico Pro, requiere otra vía de actualización. No vaciar ni adoptar esa base con este generador.

1. En una futura instalación autorizada, el custodio debe verificar por un canal independiente la pertenencia del proyecto, referencia, URL fijada para main y conexión directa TLS con identidad del servidor comprobada. Obtener y fijar el resultado de witnessSQL en esa conexión de confianza. Es una huella de continuidad del clúster, base y auth.users. Los OID locales por sí solos no prueban la identidad externa. No tomar el testigo del destino sin cotejar. Congelar DDL y altas de Auth hasta confirmar el resultado. El instalador comprueba usuarios al principio y al final sin pedir permisos de bloqueo sobre Auth.
2. Generar con baseline({environment:'PRO',project,witness}) y conservar fingerprint junto al recibo privado. Solo el laboratorio admite PG17-LAB, referencia sintética, socket local y nombre de clúster de prueba. El emisor esperado es issuer. El protocolo 008 usa el dominio studiamatch-pro-v1 para el destino y conserva el nombre histórico de las vistas de versión. No reutilizar firmas ni claves de certificación.
3. Aplicar install como lote completo con parada al primer error y sin transacción externa. Requiere la matriz de roles de 001, historial nativo vacío y pgcrypto en extensions. El bloqueo transaccional serializa instaladores. Ante error revertir la transacción. Ante acuse incierto o reinicio ejecutar exclusivamente verify con los mismos parámetros en una sesión nueva. Si no coincide detener y conciliar. No repetir altas ni eliminar objetos para recuperar.
4. Comprobar la fila privada sm_pro.journal y las vistas 021 y 008. No se escribe en schema_migrations. Después de confirmar no hay desinstalación destructiva automática. Una reversión de datos requiere respaldo y cambio compensatorio autorizado.

## Equivalencia y fronteras

El manifiesto fijado y las 21 huellas protegen los recortes de prólogos de historial y comprobaciones de población piloto. Se reutilizan las definiciones del catálogo y las reglas editoriales. La instalación comprueba el inventario de 021 con identidad parametrizada y guarda además el inventario exacto. El banco compara con la actualización de referencia normalizando exclusivamente proyecto, dominio de destino y el cotejo adicional del proyecto en la RPC Admin. Cambiar archivos fuente, proyección o protocolo exige revisar las anclas y las huellas.

Las tablas privadas nacen vacías con RLS forzada. No hay usuarios, credenciales, proveedores, fuentes, ejecuciones ni permisos públicos de fichas. Las RPC sin identidad válida se rechazan. Quedan fuera la provisión de consumidores, rotación, conexión de entrega Pro y ejecución en una instancia gestionada. El recibo de esta línea base no sustituye las comprobaciones de certificación ni autoriza el despliegue.
