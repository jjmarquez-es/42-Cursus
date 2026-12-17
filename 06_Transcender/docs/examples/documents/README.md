# Original Document Examples

[Español](README.es.md)

Use these synthetic files with upload, extraction, preview/download and deletion operations. Structured CSV/JSON/XML records belong to the [import workflow](../imports/README.md).

| File | Scenario |
| --- | --- |
| `factura.pdf` | Text-PDF extraction and review. |
| `pdf_corrupto.pdf` | PDF header with an intentionally truncated, unreadable structure; tests controlled handling of a corrupt PDF. |
| `pdf_protegido.pdf` | Invoice PDF requiring the test password `prueba123` to open; tests controlled handling and a clear message when extraction cannot access encrypted content. |
| `pdf_escaneado.pdf` | Invoice PDF containing only a raster image, with no text layer; tests OCR or a clear indication that no text could be extracted. |
| `factura.png`, `factura.jpg` | Actual image OCR and review. |
| `imagen_en_blanco.jpg` | Valid, entirely white JPEG with no text or invoice data; tests handling of empty OCR results and validation of required fields. |
| `factura.JpG` | Identical copy of `factura.jpg` with a mixed-case extension; tests case-insensitive extension handling. |
| `factura_pdf.jpg` | PDF content renamed with a `.jpg` extension; tests validation of a mismatch between the extension and the actual file type. |
| `factura_jpg.pdf` | JPEG image renamed with a `.pdf` extension; tests validation of a mismatch between the extension and the actual file type. |
| `vacio.pdf` | Empty-file rejection. |
| `factura_noadmit.ai` | Unsupported-extension rejection (`.ai`). |
| `texto_disfrazado.pdf` | Content validation for text disguised as PDF. |
| `demasiado_grande.pdf` | More than 6 MiB; rejected with the template's 5 MiB original-upload limit. |
| `factura_prueba_io_moon.xlsx` | Spreadsheet input for document text extraction and review. |
| `factura_prueba_io_moon.xml` | Free-form invoice XML, distinct from the structured import schema; unified intake rejects it without the supported detection keys. |
| `result.json` | Sizes/SHA-256 of the PDF/image/invalid-upload payloads it lists; it does not cover every additional example or contain application test results. |

Visible values: issuer CIF B12345678, receiver B87654321, base EUR 100, VAT EUR 21 and total EUR 121. The valid formats depict the same invoice; use distinct business references when saving multiple versions.

From the repository root:

```bash
sha256sum docs/examples/documents/factura.pdf
```

Compare the input with its downloaded original and the manifest. Follow upload → review → save → consult → download → delete, reserving only test records for deletion. See [application workflows](../../testing/workflows.md).

Spanish demo guidance and evidence context: [README.es.md](README.es.md).
