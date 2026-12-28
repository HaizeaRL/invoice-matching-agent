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
- **Adjustable difficulty**: controlled from a single YAML configuration. Currently implemented: noise through invoice variants that omit the PO reference, abbreviate product descriptions or change the recipient format. Planned: structural complexity (multi-invoice scenarios) and non-matching cases to test rejection.
- **Measurable by design**: every generated invoice comes with its expected match in the ground truth. Two core metrics are planned — matching accuracy (correct invoice-to-PO pairing) and consolidation accuracy (correct line-level aggregation) — to be evaluated at each difficulty level.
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
    INVOICE
```

#### Agent Output

Two tables — `invoice_decision` and `invoice_match` — where the baseline or the LLM agent will record which invoice belongs to which order and at what line level. These tables remain empty until evaluation runs.

```mermaid
erDiagram
    INVOICE ||--o| INVOICE_DECISION : "decided by agent"
    SUBSIDIARY |o--o{ INVOICE_DECISION : "detected as recipient"
    INVOICE_DECISION ||--o{ INVOICE_MATCH : "has"
    ORDER_LINE ||--o{ INVOICE_MATCH : "matched in"
```

The full schema is defined in [`src/db/schema.sql`](src/db/schema.sql).

### Generator

All input data is created by [`config.yaml`](config.yaml) and the [`samples_generator.py`](src/samples_generator.py) script.

The YAML configuration is organized in three sections:

- **`samples`**: general parameters — dataset name, seed, reference date, number of orders, line range per order and available quantity lots. The fixed seed and reference date guarantee reproducibility across runs.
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

1. Picks a purchase order and its lines
2. If `variants_enabled` is `false` → uses the standard format (PO reference, SKU + description, name + NIF)
3. If `variants_enabled` is `true` → randomly selects a combination of variants based on the weights:
   - Include or omit the PO reference (controlled by `p_po_number`)
   - Show the subsidiary as `name`, `nif` or `both` (controlled by `subsidiary_format` weights)
   - Show products as `sku_desc` or `desc` only (controlled by `product_format` weights)
4. Renders the invoice as a markdown file and stores the chosen variants in the ground truth

Variants use a separate random generator, so enabling them does not change the orders, line order or reception dates: both modes are directly comparable.

Invoice numbers are shuffled with their own random generator, so they do not follow the order numbers. Otherwise, the agent could find the right order by comparing the two numbers instead of reading the invoice (data leakage).

#### `variants_enabled: false` (standard)

All invoices follow the same complete format — PO reference, SKU + description, subsidiary with name and NIF:

```markdown
# INVOICE INV-2026-00035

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

Each invoice gets a different combination. The same invoice, `INV-2026-00035`, might now show only the subsidiary name and the product description without the SKU:

```markdown
# INVOICE INV-2026-00035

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
# INVOICE INV-2026-00025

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

#### Output

Each dataset is written to its own folder, `data/<dataset_name>_<mode>/`, where `dataset_name` comes from the YAML and `mode` is `standard` or `variants` depending on the flag. Both modes can coexist without overwriting each other:

- **`database.db`**: SQLite database with all input tables populated.
- **`invoices/`**: invoice files in markdown.
- **`eval/ground_truth.json`**: expected matches and variant metadata, kept outside the invoices folder so the agent never sees it.

The variant distribution is logged at the end of each run, giving a quick overview of how the generated dataset is balanced.

> **Note:** all data is synthetic, generated with Faker (`es_ES` locale). No real companies, people or documents are used.

## Setup

### Prerequisites

- **Python 3.13** (pinned in `.python-version`).
  > Python 3.12+ is required: the code uses f-strings with nested double quotes (PEP 701), which raise `SyntaxError` on 3.11 and earlier. The project is pinned to 3.13, the version the lock file was validated on.
- **[Ollama](https://ollama.com/download)** installed and running. It is system software, not a Python dependency, so it is not installed with `pip`. By default it listens on `http://localhost:11434` (`agent.base_url` in `config.yaml`).

### Create the environment

**Windows (PowerShell):**

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements-dev.lock.txt
.venv\Scripts\python.exe -m pytest
```

> Do not use the global Python. Call `.venv\Scripts\python.exe` directly to avoid ExecutionPolicy issues with `Activate.ps1`. Without the `py` launcher (e.g. a conda installation), create the venv with the path to a Python 3.13 interpreter: `<path-to-python3.13> -m venv .venv`.

**Linux:**

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.lock.txt
.venv/bin/python -m pytest
```

### LLM model

The model (`agent.model` in `config.yaml`, currently `qwen3.5:4b`) does not need to be downloaded by hand. `ensure_model()` in [`src/llm/model_setup.py`](src/llm/model_setup.py) is meant to run before any evaluation and:

1. Checks that Ollama is reachable, and stops with a clear message if it is not (no retries).
2. Pulls the model if it is not available locally (~3.3 GB, first run only), logging the progress.
3. Verifies the model digest against the one pinned in `config.yaml` (`agent.model_digest`), and stops if it does not match.

> A model tag can point to new weights over time. Pinning and checking the digest guarantees that every run, on any machine, evaluates exactly the same model. The model name and digest are returned so they can be recorded with the results.

> The evaluation harness that calls `ensure_model()` automatically is in progress (see [Roadmap](#roadmap)).

### Dependency files

| File | Contents | Edited by hand |
|---|---|---|
| `requirements.txt` | Runtime dependencies (unpinned) | Yes |
| `requirements-dev.txt` | Runtime + development tools (`pytest`) | Yes |
| `requirements-dev.lock.txt` | Exact versions of the validated development environment | No, generated |

To reproduce the exact environment, always install from the `.lock.txt` file.

### Adding or updating a dependency

1. Add it to `requirements.txt` or `requirements-dev.txt`.
2. Create a clean venv and install from `requirements-dev.txt`.
3. Run the tests: all must pass.
4. Regenerate the lock:
   ```powershell
   .venv\Scripts\python.exe -m pip freeze > requirements-dev.lock.txt
   ```
5. Commit the `.txt` and `.lock.txt` files together.

> The lock file was generated on Windows and validated on a second Windows machine. Packages with platform-specific binaries may resolve differently on Linux: run the tests there before deploying.

> Faker is pinned in the lock file because different versions can generate different data from the same seed. The reproducibility test guards any upgrade: if a new version changes the dataset, the test fails.

## Reproduce the Dataset

With the environment created (see [Setup](#setup)):

```powershell
.venv\Scripts\python.exe src/samples_generator.py
.venv\Scripts\python.exe -m pytest
```

The dataset is covered by reproducibility, invoice numbering and schema constraint tests.

## Project Structure

- **src/**: Main Python scripts.
  - `config.py`: Project paths and logging setup.
  - `samples_generator.py`: Generates the synthetic dataset (database, invoice files and ground truth).
  - **db/**:
    - `schema.sql`: Database schema (tables and constraints).
    - `init_db.py`: Creates the database from the schema; a partially created database is removed if the schema fails.
  - **agent/**:
    - `tools.py`: Tools the agent can call.
    - `tool_call.py`: Agent loop. Runs the model and its tools for each invoice and writes a JSONL trace.
  - **llm/**:
    - `model_setup.py`: Checks that Ollama is reachable, pulls the model if missing and verifies its pinned digest.
    - `smoke_tool_call.py`: Smoke test of Ollama tool calling.
- **tests/**: Automated tests (pytest).
  - `conftest.py`: Shared fixtures (temporary database, configuration).
  - `test_schema.py`: Database constraint tests.
  - `test_generator.py`: Dataset tests (reproducibility, output location, variants flag and invoice numbering).
- **docs/adr/**: Architecture Decision Records.
  - [`0001-llm-runtime-and-model.md`](docs/adr/0001-llm-runtime-and-model.md): Choice of local LLM runtime and model.
  - [`0002-agent-loop-and-tools.md`](docs/adr/0002-agent-loop-and-tools.md): Agent loop design and tool set.
- **data/**: Generated datasets, one folder per dataset (not versioned).
- **logs/**: Execution logs (not versioned).
- **config.yaml**: Generator and agent configuration.
- **pyproject.toml**: pytest configuration.
- **.python-version**: Pinned Python version.
- **requirements.txt**, **requirements-dev.txt**, **requirements-dev.lock.txt**: Dependencies (see [Dependency files](#dependency-files)).


## Test tool calling 

With the environment created (see [Setup](#setup)):

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe -m llm.smoke_tool_call
```

## Run the agent

With the environment created (see [Setup](#setup)), Ollama running and the dataset generated (see [Reproduce the Dataset](#reproduce-the-dataset)):

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe -m agent.tool_call
```

It currently processes the first 3 invoices of the dataset selected in `config.yaml`. Each run works on a copy of the database (`run.db`), so the original is never modified, and writes a trace to `logs/trace_<date>_<time>.jsonl` with the run configuration, every model call and every tool call.


## Roadmap

- [x] Database schema and initialization
- [x] Synthetic data generator with ground truth
- [x] Schema and reproducibility tests
- [x] Pinned, reproducible environment (Python version + lock file)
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
- Parallelize harness with vLLM + GPU