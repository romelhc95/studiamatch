# Integración local del panel y el catálogo

Los entrypoints de los dos Workers mantienen el alta y el acceso de su perfil. Solo certificación tiene la página de invitación. Solo la entrada de certificación admite el [servicio privado de 007](operacion-007.md). Sin el servicio se conserva el cierre editorial.

Para probar el panel, el servidor del ensayo pasa a directAccess el transporte de pruebas, el destino de certificación y el puerto con decisions, privateDetail y la lectura opcional pendingContacts. El propietario verifica sesión, cuota, AAL2, rol y revisión antes de servir datos. Consulta los contactos únicamente en el GET de la cola. La navegación usa la referencia de la vista vigente, se descarta tras una mutación y ante acuse incierto se exige consultar el estado. La decisión requiere una referencia privada de edición y revisión. La RPC 002 solo admite la lectura de rol. El ensayo heredado conserva su adaptador local. El recorrido de 007 usa la RPC de rol y operaciones independientes del contrato privado.

El perfil local-ediciones de Next lee únicamente /catalog/editions en el mismo origen de bucle local. El lector verifica integridad, vigencia y generación. Queda excluido de Pages y de los catálogos estáticos. Para componer la previa privada en el servidor Node de pruebas, tras compilar Next y Admin, ejecutar con ese mismo perfil y los módulos web en el entorno de prueba:

```sh
node tests/catalogo/previa.cjs sitio compilado/cloudflare
```

La compilación produce el módulo de detalle y los estilos en un subdirectorio nuevo del árbol compilado del servidor privado. El adaptador private-detail.mjs usa esos recursos, sin exponer borradores en el export público. El control de la edición y la solicitud de contacto permanecen separados. El perfil de certificación estática continúa validando la evidencia y la aprobación sobre los 28 campos. La proyección de la ficha excluye ROI.

El conjunto de pruebas de free.test.mjs incluye cuota, pérdida de acuse, validación, conflicto, retirada y separación de destinos. Los transportes y datos sintéticos se limitan a las pruebas. No se crean usuarios, nuevas autorizaciones ni servicios remotos mediante esta integración.
