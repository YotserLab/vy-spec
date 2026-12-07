# adopt: spec from an existing project

Goal: describe what the system **already does** as a normal vy-spec spec, link the existing code to the rule IDs, and turn what is missing (tests, unclear behavior) into tasks and questions. The code is the source; do not invent behavior it does not have. Optional argument: a focus (a folder, module or domain) to adopt only part of a large project.

## 1. Read
Read, in this order, and take notes per business area:
- README, docs, existing ADRs or specs;
- dependency files and config (stack, integrations, env vars);
- data: migrations, ORM models, schemas -> entities, fields, states;
- entry points: routes/controllers, CLI commands, jobs, events, screens -> contracts and use cases;
- validations, permission checks, status transitions, error handling -> rules;
- tests: what behavior they already pin down.
Large project: list the areas first, confirm the scope with the user, and adopt one area at a time.

## 2. Skeleton
```
CHECK init <S|M|L>            # size from the number of business areas found
CHECK domain <name> <PREFIX>  # one per business area
CHECK packs list / packs add ...
```

## 3. Write the spec from the code
- **Rules:** one per behavior found in the code (validation, limit, transition, permission, side effect). Same format as `references/writing-rules.md`: one line, testable, no file paths in the text.
- **Stories:** one per entry point or user flow, with priority (P1 = what the product cannot live without) and Given/When/Then taken from the real behavior or from existing tests.
- **Doubts:** behavior that looks like a bug, dead code or contradicting paths become `open_questions` or assumptions (`A01: "Assumed refunds are manual (no code found)"`). Never turn a suspected bug into a rule silently.
- **Checklist:** answer each item from what the code does; `"?"` where the code says nothing, then ask.
- **Plan:** `CHECK plan` and fill `plan.yaml` with the stack and decisions **already taken** (`D01: "PostgreSQL, used by every service"`), the data model and the existing contracts.

## 4. Link code to rules
Add the rule ID as a short comment where each rule is implemented (`# ORD-R03`) and, when an existing test covers it, in the test name or a comment. Only comments: do not change behavior. Tell the user which files received comments.

## 5. Tasks and gaps
- In `tasks.yaml`, create one task per area for what already exists, citing its rules, with `status: done` (baseline).
- `CHECK trace` shows rules without code or tests. `CHECK trace --to-tasks` appends a task for each gap (usually missing tests).
- `CHECK check --plan` until OK, then `CHECK report`.

## 6. Hand off
Give the user a short summary: domains and rule count, assumptions and open questions to confirm, files that received ID comments, and the gap tasks. From here the project follows the normal flow: `/vy-spec feature` for changes and `/vy-spec implement` for the gap tasks.
