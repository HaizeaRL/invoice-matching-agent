# ADR 0002 — Agent loop and tools

- **Status:** Proposed. 
- **Date:** 2026-12-15

## Context

The agent must decide, for each received invoice, whether it matches one of the group's purchase orders, and record that decision.

The dataset has two difficulty levels. In L1 (standard), every invoice carries the same fields: purchase order number, subsidiary name and tax ID, and product SKU with description. In L2 (variants), some of these fields are missing or appear in a different form, which makes the problem closer to real invoices.

As a result, the information available changes from one invoice to another, and so does the path to the right order. To decide, the agent must be able to:

1. Identify the subsidiary the invoice is addressed to, using its tax ID, its name, or both, and recognise when the invoice does not belong to any group subsidiary.
2. Find the candidate purchase orders and read their lines, starting from whatever the invoice provides: the order number if present, otherwise the subsidiary.
3. Decide whether the invoice matches an order (`matched`) or not (`no_match`), and record that decision in the database in a valid form.


## Decision

**Agent loop.** The loop ends when the agent records a valid decision, or when it reaches the iteration limit (configurable in the YAML, 10 by default). Until then, the model chooses at each step which tool to call, based on the invoice and on the results of previous calls. The path therefore depends on the invoice: e.g. with a PO number the agent can go straight to the order; without it, it can identify the subsidiary first and then look at its orders.

**Tools.** Read tools return data, never conclusions. The write tool validates its input before saving.

| Tool | Input | Returns |
|---|---|---|
| `find_subsidiary` | tax ID and/or name (at least one) | Matching group subsidiaries (`subsidiary_id`, name, tax ID); empty list if none |
| `get_orders` | PO number and/or `subsidiary_id` (at least one) | Matching order headers (`order_id`, `po_number`, `subsidiary_id`, supplier, date) |
| `get_order_lines` | `order_id` | Lines of that order (`line_no`, SKU, description, quantity, unit price) |
| `register_decision` | status, `subsidiary_id`, `order_id` and matched lines when applicable, reason | Confirmation, or the validation errors so the model can correct the call |

`find_subsidiary` is a tool rather than a list in the prompt, so the agent works the same with 3 subsidiaries or with 25.

**Validation.** `register_decision` checks that the status is one of the allowed values, that the order exists and that the lines belong to it. On failure it returns the error to the model instead of raising, so one bad call does not stop the evaluation run. The `invoice_id` is set by the harness, not by the model.

**Statuses.** The schema allows three values, with different owners:

- `matched`: set by the model. The invoice corresponds to an order of a group subsidiary; the matched lines are recorded.
- `no_match`: set by the model. The invoice does not correspond to any order, e.g. it is addressed to a company outside the group. This is a correct abstention, not a failure. In L1 every invoice has its order, so it should not appear; it becomes relevant when out-of-scope invoices are added (see [Possible Extensions](../../README.md#possible-extensions)).
- `error`: set by the harness, never by the model. The agent reached the iteration limit without recording a valid decision.

`register_decision` only accepts `matched` and `no_match`. Keeping abstention and failure apart lets the evaluation tell "correctly rejected" from "got stuck".

**Reasoning.** Comparing the invoice with the order lines is the model's job, guided by the system prompt (how to compare, which statuses exist and when to use each). No tool returns a match/no-match conclusion.

## Alternatives considered

## Consequences

