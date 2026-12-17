# Ejemplos de documentos originales

[English](README.md)

Archivos sintéticos para subida, extracción, revisión y gestión de originales. Los registros CSV/JSON/XML con esquema de importación se describen [por separado](../imports/README.es.md).

| Archivo | Escenario |
| --- | --- |
| `factura.pdf` | Extracción desde PDF de texto y revisión. |
| `pdf_corrupto.pdf` | Cabecera PDF con estructura intencionadamente truncada e ilegible; prueba la gestión controlada de un PDF corrupto. |
| `pdf_protegido.pdf` | PDF de la factura que requiere la contraseña de prueba `prueba123` para abrirse; prueba la gestión controlada y un mensaje claro cuando la extracción no puede acceder al contenido cifrado. |
| `pdf_escaneado.pdf` | PDF de la factura que contiene solo una imagen rasterizada, sin capa de texto; prueba el OCR o una indicación clara de que no se pudo extraer texto. |
| `factura.png`, `factura.jpg` | Extracción OCR real desde imagen. |
| `imagen_en_blanco.jpg` | JPEG válido completamente blanco, sin texto ni datos de factura; prueba la gestión de resultados OCR vacíos y la validación de campos obligatorios. |
| `factura.JpG` | Copia idéntica de `factura.jpg` con extensión que mezcla mayúsculas y minúsculas; prueba que la extensión se gestione sin distinguirlas. |
| `factura_pdf.jpg` | Contenido PDF renombrado con extensión `.jpg`; prueba la validación de discrepancias entre la extensión y el tipo real del archivo. |
| `factura_jpg.pdf` | Imagen JPEG renombrada con extensión `.pdf`; prueba la validación de discrepancias entre la extensión y el tipo real del archivo. |
| `vacio.pdf` | Rechazo de archivo vacío. |
| `factura_noadmit.ai` | Rechazo de extensión no admitida (`.ai`). |
| `texto_disfrazado.pdf` | Validación de contenido frente a una extensión falsa. |
| `demasiado_grande.pdf` | Más de 6 MiB; supera el límite de originales de 5 MiB de la plantilla. |
| `factura_prueba_io_moon.xlsx` | Lectura de hoja de cálculo para extracción/revisión. |
| `factura_prueba_io_moon.xml` | XML libre distinto del esquema estructurado admitido; ingesta unificada lo rechaza si faltan las claves de detección. |
| `result.json` | Manifiesto de tamaños/SHA-256 de los PDF/imágenes/entradas inválidas que enumera; no incluye necesariamente los ejemplos adicionales ni resultados funcionales. |

Los formatos PDF/PNG/JPEG representan la misma factura: emisor B12345678, receptor B87654321, base 100 €, IVA 21 € y total 121 €. Darles referencias distintas al guardar varias versiones para separar un duplicado de negocio de un problema de formato.

`make` arranca sin cargar estas muestras. Usar una cuenta creada en la aplicación o ejecutar `make seed` explícitamente para las cuentas/datos de ejemplo del script; seleccionar una muestra no la importa ni la sube por sí solo.

Desde la raíz del repositorio:

```bash
sha256sum docs/examples/documents/factura.pdf
```

Comparar con el original descargado y con la entrada del manifiesto. Seguir subir → revisar → guardar → consultar → descargar → eliminar solo los registros reservados para la prueba.

Guía de [recorridos](../../testing/workflows.md) y [contratos API](../../api.md).
