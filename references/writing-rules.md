# Writing short, testable rules

A rule describes **who**, **when** and **what happens**, in one line (<= 500 characters). If it needs too many "and"s, it is two rules.

| Bad | Good |
|---|---|
| The system must manage orders efficiently. | `ORD-R01` An order can only be canceled before "shipped". |
| Validate the data. | `ORD-R02` Total = sum of items - discount; never negative. |
| Handle payment errors. | `ORD-R03` A repeated payment with the same idempotency key is ignored. |
| User has appropriate permissions. | `ORD-R04` A customer only sees their own orders; admin sees all. |

## Quick check
- Can you write an automated test that fails if the rule is broken? If not, rewrite it.
- Is there an explicit number, limit, state or actor? Avoid "appropriate", "fast", "secure".
- Does the same information appear elsewhere? Keep only one and cite the ID.
- Is it a business rule, not an implementation decision (framework, table name)? Technical decisions go in `plan.yaml` (`D01`).

## Edge cases
Every edge case points to a rule: `"Insufficient stock at payment -> ORD-R07"`. If there is no rule, create one.

## Stories and acceptance
A use case is a user story with a priority. P1 = MVP: implemented alone, it already delivers value.
```yaml
ORD-UC01:
  priority: P1
  story: Customer places an order and pays for it
  rules: [ORD-R02, ORD-R03]
  acceptance:
    - "Given a cart with 2 items, when the customer pays, then the order is paid and stock decreases"
```
Each acceptance scenario becomes at least one test. A scenario without a rule behind it reveals a missing rule.

## States
`"draft -> paid -> shipped -> delivered | canceled"`. Forbidden transitions become rules (`ORD-R01`).

## YAML
Text containing `: ` needs quotes. IDs: rule `ORD-R01`, story `ORD-UC01`, non-functional `NF01`, assumption `A01`, decision `D01`, task `T01`.

## Decisions (spec_version 2)
A `D01` can be a one-line string or an ADR-lite dict: `decision`, `because`, `rejected`, `accepted_loss`, `revisit_when`. Put rejected alternatives in `rejected` — the forbidden/hyped-tech checks do not scan it. `constraints` in `spec.yaml` records the real limits (team, deadline, budget, infra) that decisions must cite.

## Data for diagram generators (spec_version 2)
The spec is the single source for generated diagrams — keep the data structured:
- `data_model` entity as dict: `fields` (strings) + `relations` — `{to: OtherEntity, kind: one-to-many|many-to-one|one-to-one|many-to-many, via: field}`.
- `contracts` entry as dict: `kind` (http|event|queue|job|screen), `producer`, `consumers` (domain or `external` names), `idempotency`, `on_failure` (required for async kinds), `rules`.
- `states` strings (`a -> b | c`) and `tasks.depends_on` already parse into state and dependency graphs.
`check.py export` prints all of it as one normalized JSON.
