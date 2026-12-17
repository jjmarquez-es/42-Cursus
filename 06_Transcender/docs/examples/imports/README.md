# Structured Import Examples

[Español](README.es.md)

Use an active ADMIN or DOCUMENT_MANAGER account with `/api/documents/import`, selecting `format=csv`, `json` or `xml` and `entity_type=invoices` or `delivery_notes`.

| Directory | Scenarios |
| --- | --- |
| [basic/](basic/) | Both entities in three formats, an invalid invoice batch and an absent-company input. |
| [validation/](validation/) | Alternative valid records, invalid batches for both entities and malformed JSON. Its result.json lists file sizes/hashes. |
| [companies/](companies/) | Missing-company creation/reuse, larger invoice batches and duplicate scenarios. Inspect the actual row count in each input. |

Batch provenance: `basic` = 2026-11-30, `validation` = 2026-12-10, `companies` = 2026-12-11.

Valid basic/validation inputs contain two records. Import creates or reuses companies by CIF: a missing issuer/supplier becomes SUPPLIER, and a missing receiver becomes OWN. The initial business name uses the CIF and is encrypted by the service.

| Input | Expected check |
| --- | --- |
| `invoices.*`, `delivery_notes.*` | Valid records, correct amounts and persisted relationships. |
| Repeated accepted input | Duplicate handling without partial writes. |
| `invoices_lote_invalido.json`, `delivery_notes_lote_invalido.json` | Whole-batch rollback; neither reference persists. |
| `invoices_empresa_inexistente.json`, `invoice_empresas_nuevas.json` | Company creation/reuse if all other fields/references are valid. |
| `json_roto.json` | Controlled parse error without writes. |

Unified intake inspects the first 4 KiB for `invoice_number` + `emitter_cif`, or `delivery_reference_number` + `supplier_cif`. A CSV/JSON/XML file without those keys is rejected before AI extraction. Direct API imports validate the full input against the selected entity schema.

The input schema is distinct from an arbitrary exported report; do not assume every export is directly reimportable. Structured imports do not automatically create original files. Use the [document examples](../documents/README.md) for upload/extraction.

Default import limits are 10 MiB and 10,000 records. Check current server configuration and [API contracts](../../api.md).

Spanish demo guidance and evidence context: [README.es.md](README.es.md).
