# Ejemplos de importación estructurada

[English](README.md)

Usar una cuenta ADMIN o DOCUMENT_MANAGER con `POST /api/documents/import`, archivo multipart y parámetros `format=csv|json|xml`, `entity_type=invoices|delivery_notes`.

| Carpeta | Contenido |
| --- | --- |
| [basic/](basic/) | Facturas/albaranes en los tres formatos, lote de facturas inválido y empresa ausente. |
| [validation/](validation/) | Otros registros válidos, lotes inválidos de ambas entidades y JSON roto. result.json contiene tamaños/hashes de sus entradas. |
| [companies/](companies/) | Creación/reutilización de empresas, lotes ampliados y duplicados. Revisar el número real de filas de cada archivo. |

## Uso

1. Arrancar la aplicación con `make` desde `src/`. Ese comando no carga muestras. Usar el administrador de bootstrap configurado; `make seed` añade datos/cuentas de ejemplo solo cuando se solicita explícitamente.
2. Seleccionar registros y referencias no utilizados en ese entorno. Reenviar un lote ya aceptado prueba duplicados, no una importación nueva.
3. En ingesta unificada, el navegador inspecciona los primeros 4 KiB: `invoice_number` + `emitter_cif` identifican facturas; `delivery_reference_number` + `supplier_cif`, albaranes. CSV/JSON/XML sin esas claves se rechazan antes de enviarse a extracción IA.
4. La importación directa por API sigue validando el esquema completo de la entidad seleccionada. Consultar después facturas/albaranes para verificar persistencia; no tiene por qué crearse un original en Mis Documentos.
5. Las empresas ausentes se crean/reutilizan por CIF: SUPPLIER para emisor/proveedor y OWN para receptor. El nombre inicial usa el CIF y se cifra por el servicio. Las empresas nuevas y los registros forman parte de la misma transacción.

| Caso | Entrada | Resultado esperado |
| --- | --- | --- |
| Formatos admitidos | `invoices.*`, `delivery_notes.*` de basic/validation | Dos registros por archivo válido y relaciones/importes correctos. |
| Duplicados | Reenvío exacto de un lote aceptado | Sin nuevas copias ni escrituras parciales. |
| Lote inválido | `invoices_lote_invalido.json`, `delivery_notes_lote_invalido.json` | Rollback completo, incluidas las empresas creadas en la transacción. |
| Empresa ausente | `invoices_empresa_inexistente.json`, `invoice_empresas_nuevas.json` | Crear/reutilizar la empresa si el resto del lote es válido y no hay duplicados previos. |
| JSON roto | `validation/json_roto.json` | Error de lectura controlado sin escrituras. |

La plantilla permite 10 MiB y 10.000 registros por importación. No confundirlos con el límite de originales. PDF/imágenes pertenecen al [flujo documental](../documents/README.es.md).

Contrato completo: [API](../../api.md). Recorridos: [pruebas manuales](../../testing/workflows.md).
