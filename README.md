# INVOICE-MATCHING-AGENT

-   **Author**: Haizea Rumayor Lazkano
-   **Last update**: December 2026

------------------------------------------------------------------------

This GitHub project explores when a small local language model is worth using, and when simple rules are enough, using invoice-to-purchase-order matching as a case study.

> **Status:** work in progress. The dataset is ready; the rules baseline and the agent come next (see [Roadmap](#roadmap)).

## Overview

Matching received documents against internal purchase orders is a recurring task in finance, procurement and logistics — invoices against orders, delivery notes against shipments. The underlying data is structurally simple (suppliers, products, quantities, prices), which makes it straightforward to simulate, but the matching itself is not trivial: documents may omit the PO reference, abbreviate descriptions or split an order across several invoices.

This gap between simple data and non-trivial matching is what makes this use case a good fit for exploring when a local LLM is worth using and when simple rules are enough. Designed to be evolutionary — from 1-to-1 matches to multi-invoice scenarios — the project allows measuring under controlled conditions how each approach behaves as difficulty increases.

## Key Features

- **Reproducible**: the synthetic dataset is generated with a fixed seed and a fixed reference date; the same configuration always produces the same invoices, database and ground truth.
- **Adjustable difficulty**: controlled from a single YAML configuration along two dimensions — structural complexity (from 1-to-1 invoice-per-order to multi-invoice scenarios) and noise level (invoice variants that omit the PO reference, abbreviate product descriptions or change the recipient format, plus orders and invoices designed to not match, to test rejection).
- **Measurable**: two core metrics — matching accuracy (correct invoice-to-PO pairing) and consolidation accuracy (correct line-level aggregation) — evaluated at each difficulty level, with the harness designed to identify which tools contribute and which adjustments are needed.
- **Testable**: schema constraints validated individually (each failing test breaks exactly one constraint), dataset reproducibility verified automatically, and a ground truth generated alongside the data so results can be checked end to end.

## Synthetic Data

### Data Model

To simulate this problem, the data model is split into two groups:

#### Input

Everything the agent needs to produce its answers — purchase orders (subsidiaries, products, order headers and lines) and received invoices (registered in the `invoice` table, with their content stored as markdown files).

```mermaid
erDiagram
    SUBSIDIARY ||--o{ PURCHASE_ORDER : places
    PURCHASE_ORDER ||--|{ ORDER_LINE : contains
    PRODUCT ||--o{ ORDER_LINE : "ordered in"

    SUBSIDIARY {
        integer id PK
        text nif UK
        text name
    }
    PRODUCT {
        text sku PK
        text description
        text ref_price
    }
    PURCHASE_ORDER {
        integer id PK
        text po_number UK
        integer subsidiary_id FK
        text provider
        text order_date
    }
    ORDER_LINE {
        integer order_id PK, FK
        integer line_no PK
        text product_id FK
        integer quantity
        text unit_price
    }
    INVOICE {
        integer id PK
        text file_path UK
        text file_hash
        text reception_date
    }
```

#### Agent Output

Two tables — `invoice_decision` and `invoice_match` — where the baseline or the LLM agent will record which invoice belongs to which order and at what line level. These tables remain empty until evaluation runs.

```mermaid
erDiagram
    INVOICE ||--o| INVOICE_DECISION : "decided by agent"
    SUBSIDIARY |o--o{ INVOICE_DECISION : "detected as recipient"
    INVOICE_DECISION ||--o{ INVOICE_MATCH : "has"
    ORDER_LINE ||--o{ INVOICE_MATCH : "matched in"

    INVOICE_DECISION {
        integer invoice_id PK, FK
        integer subsidiary_id FK "nullable"
        text status "matched | no_match | error"
        text reason
    }
    INVOICE_MATCH {
        integer invoice_id PK, FK
        integer order_id PK, FK
        integer line_no PK, FK
        integer quantity "> 0"
        text unit_price
    }
```

The full schema is defined in [`src/db/schema.sql`](src/db/schema.sql).

### Generator

All input data is created by [`config.yaml`](config.yaml) and the [`samples_generator.py`](src/samples_generator.py) script.

The YAML configuration is organized in three sections:

- **`samples`**: general parameters — seed, reference date, number of orders, line range per order and available quantity lots. The fixed seed and reference date guarantee reproducibility across runs.
- **`products`**: product catalogue — two product families (`SCR-L` and `SCR-D`), each with a description reference (length, diameter) and a size-to-price mapping.
- **`invoices`**: controls how each invoice is generated, explained below.

#### Invoice generation

The `invoices` section of the YAML defines how invoices are built:

```yaml
invoices:
  variants_enabled: false          # false = standard mode | true = variants
  p_po_number: 0.5                 # probability of including PO reference
  subsidiary_format:               # weights (equal = uniform distribution)
    name: 1
    nif: 1
    both: 1
  product_format:
    sku_desc: 1
    desc: 1
  max_reception_delay_days: 7
```

The `variants_enabled` flag controls the generation mode. For each invoice, the generator:

1. Picks a purchase order and its lines from the database
2. If `variants_enabled` is `false` → uses the standard format (PO reference, SKU + description, name + NIF)
3. If `variants_enabled` is `true` → randomly selects a combination of variants based on the weights:
   - Include or omit the PO reference (controlled by `p_po_number`)
   - Show the subsidiary as `name`, `nif` or `both` (controlled by `subsidiary_format` weights)
   - Show products as `sku_desc` or `desc` only (controlled by `product_format` weights)
4. Renders the invoice as a markdown file and stores the chosen variants in the ground truth

#### `variants_enabled: false` (standard)

All invoices follow the same complete format — PO reference, SKU + description, subsidiary with name and NIF:

```markdown
# INVOICE INV-2026-00001

---

**ISSUER:** Bonilla y Pina S.A.
**BILL TO:** Hermanos Bonet S.L. (North) (J1806910D)

**DATE:** 2026-10-13
**ORDER REF.:** PO-2026-00001

---

| PRODUCT | QUANTITY | UNIT PRICE | AMOUNT |
|---|---:|---:|---:|
| SCR-L-600 - 600mm length product | 500 | 18.00 | 9000.00 |
| SCR-D-200 - 200mm diameter product | 500 | 220.00 | 110000.00 |
| SCR-D-20 - 20mm diameter product | 50 | 15.00 | 750.00 |
| SCR-D-10 - 10mm diameter product | 50 | 6.00 | 300.00 |
| **TOTAL** | | | **120050.00** |
```

#### `variants_enabled: true` (variants)

Each invoice gets a different combination. The same order `INV-2026-00001` might now show only the subsidiary name and description without SKU:

```markdown
# INVOICE INV-2026-00001

---

**ISSUER:** Bonilla y Pina S.A.
**BILL TO:** Hermanos Bonet S.L. (North)

**DATE:** 2026-10-13
**ORDER REF.:** PO-2026-00001

---

| PRODUCT | QUANTITY | UNIT PRICE | AMOUNT |
|---|---:|---:|---:|
| 600mm length product | 500 | 18.00 | 9000.00 |
| 200mm diameter product | 500 | 220.00 | 110000.00 |
| 20mm diameter product | 50 | 15.00 | 750.00 |
| 10mm diameter product | 50 | 6.00 | 300.00 |
| **TOTAL** | | | **120050.00** |
```

While another invoice might omit the PO reference entirely and show only the NIF, keeping the SKU:

```markdown
# INVOICE INV-2026-00003

---

**ISSUER:** Grupo Cepeda S.Com.
**BILL TO:** B63606503

**DATE:** 2026-06-23

---

| PRODUCT | QUANTITY | UNIT PRICE | AMOUNT |
|---|---:|---:|---:|
| SCR-D-8_8 - 8.8mm diameter product | 50 | 5.00 | 250.00 |
| SCR-D-200 - 200mm diameter product | 500 | 220.00 | 110000.00 |
| SCR-D-6 - 6mm diameter product | 50 | 3.50 | 175.00 |
| **TOTAL** | | | **110425.00** |
```

Since the project is evolutionary, evaluation starts with the standard dataset, then moves to variants, and later to multi-invoice scenarios (1-N) as complexity grows.

Each execution generates:

- **`data/invoices/`**: invoice files in markdown.
- **`data/database.db`**: SQLite database with all input tables populated.
- **`data/eval/ground_truth.json`**: expected matches and variant metadata, kept outside the invoices folder so the agent never sees it.

The variant distribution is logged at the end of each run, giving a quick overview of how the generated dataset is balanced.

> **Note:** all data is synthetic, generated with Faker (`es_ES` locale). No real companies, people or documents are used.

### Reproduce the Dataset

```bash
pip install -r requirements-dev.txt
python src/samples_generator.py
python -m pytest
```

The dataset is covered by reproducibility and schema constraint tests.

## Project Structure

The project is organized into the following main directories and files:

- **src/**: Contains the main Python scripts.
  - `config.py`: Project paths and logging setup.
  - `samples_generator.py`: Generates the synthetic dataset (database, invoice files and ground truth).
  - **db/**:
    - `schema.sql`: Database schema (tables and constraints).
    - `init_db.py`: Creates the database from the schema; a partially created database is removed if the schema fails.

- **tests/**: Automated tests (pytest).
  - `conftest.py`: Shared fixtures (temporary database, configuration).
  - `test_schema.py`: Database constraint tests.
  - `test_generator.py`: Dataset reproducibility tests.

- **config.yaml**: Generator configuration (seed, reference date, dataset size, catalogue and invoice variants).
- **data/**: Local data generated by the project (not versioned).
  - `database.db`: SQLite database.
  - **invoices/**: Generated invoices in markdown.
  - **eval/**: `ground_truth.json` with the expected results.
- **logs/**: Execution logs (not versioned).
- **pyproject.toml**: pytest configuration.
- **requirements-dev.txt**: List of Python dependencies for the project.

## Roadmap

- [x] Database schema and initialization
- [x] Synthetic data generator with ground truth
- [x] Schema and reproducibility tests
- [ ] Generator mode with several invoices per order (1-N)
- [ ] Evaluation harness and metrics (matching and consolidation)
- [ ] Baseline (non-LLM)
- [ ] Agent with tool calling
- [ ] Results and error analysis

## Possible Extensions

As the project evolves, some ideas worth exploring:

- 1-N invoice splits by quantity, not only by whole lines
- Orders and invoices designed to not match, to test rejection
- Abstention scenarios (invoices addressed to other subsidiaries)
- Multiple invoice templates with different layouts and date formats
- Cost and latency comparison against a cloud API