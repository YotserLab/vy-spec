---
name: vy-spec
description: Spec-first protocol with subcommands (/vy-spec new|adopt|plan|feature|implement|next|done|finish|check|trace|report|status). Forces the agent to write a short, verifiable YAML spec (domains, business rules with IDs, prioritized stories with Given/When/Then acceptance, checklist per app type, technical plan, dependency-ordered tasks) BEFORE coding, gates it with a script, then implements the tasks one by one with rule-to-code-and-test traceability. ALWAYS use when the user asks to create an app, system, platform, SaaS, API or a large/complex feature (even with a short prompt like "make an orders app"), asks for a spec, requirements, business rules, planning or PRD, wants to document an existing project as a spec, or asks to implement/continue the tasks of a project with a spec/ folder. Do not use for small bugfixes or visual tweaks.
---

# vy-spec

Goal: the agent does not fill gaps with assumptions. Everything that matters becomes **short, verifiable data** in `spec/`, and a script blocks coding until the spec is complete, then decides which task is next and when the work is finished.

`CHECK` = `python <skill-folder>/scripts/check.py` (or `uv run <skill-folder>/scripts/check.py`, which installs PyYAML by itself), run from the project root.

## Usage: `/vy-spec <command> [args]`
Read the first word after `/vy-spec` and run that section. Everything after it is the argument (a description, a name, a task ID).

| Command | Section |
|---|---|
| `new <description>` | [new](#new-spec-for-a-new-app-or-large-feature): interview, YAML spec, gate, review |
| `adopt [focus]` | [adopt](#adopt-spec-from-an-existing-project): reverse-engineer the spec from existing code |
| `plan` | [plan](#plan): `plan.yaml` + `tasks.yaml` until `check --plan` passes |
| `feature <name> <description>` | [feature](#feature-change-an-existing-spec): delta on an existing spec |
| `implement [T03\|mvp]` | [implement](#implement): task loop until `finish` |
| `next`, `done <T01>`, `finish` | One step of the loop: run `CHECK next --start`, `CHECK done T01` or `CHECK finish` and act on the output |
| `check`, `trace`, `report`, `export` | Run `CHECK check --plan` (or `check` if there is no plan yet), `CHECK trace --strict`, `CHECK report`; fix what they report. `CHECK export` prints the spec as JSON for diagram generators |
| *(nothing)* or `status` | Run `CHECK status`, tell the user where the project is and offer the suggested next command |

No known command but a description (`/vy-spec an orders app`)? Treat it as `new <description>`.

## Principles (non-negotiable)
1. **Data, not prose.** Rule = one line, up to 500 characters, testable, a single fact.
2. **Single source.** Each fact lives in one place; plan, tasks, code and tests only cite IDs (`ORD-R01`).
3. **Nothing implicit.** What was not confirmed becomes an assumption (`A01`) or an open question; what does not apply becomes `na: reason`.
4. **Proportional.** The size (S/M/L) sets the rigor. Do not inflate the spec of a small app.
5. **The spec comes before the code** and is updated before any behavior change.

## new: spec for a new app or large feature
1. **Triage.** Small bugfix or visual tweak: skip the skill. Otherwise pick the size: **S** (1 to 2 domains, few screens), **M** (up to 6 domains), **L** (more).
2. **Interview (one round, at most 8 questions).** Read the request and what already exists in the repository. Ask **only** what changes rules or architecture (roles, money, personal data, integrations, multi-user, out of scope). Offer a default with each question ("I'll assume X, ok?"). Unanswered: record it as an assumption (`A01`) and move on.
3. **Skeleton.**
```
CHECK init <S|M|L>            # creates spec/, base checklist, protocol in AGENTS.md
CHECK packs list              # see the packs and when they apply
CHECK packs add auth lgpd     # include the ones that apply
CHECK packs new team          # optional: project pack in spec/packs/ (team checklist)
CHECK domain orders ORD       # one per business domain (prefix of 2-6 letters)
```
Packs that must be decided: `base` and `security` (any size); the others in M/L. A pack that does not apply goes in `discarded_packs` with a reason. Project packs (`spec/packs/*.yaml`) are listed as `[project]`; one with the same name as a skill pack replaces it.
4. **Fill in the spec.** Formats: `references/writing-rules.md`. Valid example: `references/example/spec/`.
   - `spec/spec.yaml`: `spec_version`, vision, users, scope and **out of scope**, domains, non-functional (`NF01`), `constraints` (team, deadline, budget, `infra_allowed`/`infra_forbidden` — optional in S, dict or `na:` in M, non-empty dict in L), assumptions (`A01`), open questions, discarded packs.
   - `spec/domains/<name>.yaml`: entities, states, permissions, rules, use cases, edge cases. Use cases are **prioritized stories** (`ORD-UC01`): `priority` P1/P2/P3, `story`, the `rules` it uses and at least one `acceptance` scenario `"Given ..., when ..., then ..."`. P1 stories are the MVP; at least one is required. More than 15 rules: split the domain.
   - `spec/checklist.yaml`: answer each item `"yes ORD-R03"` (cite what covers it), `"na: reason"` or `"?"`. A `yes` without a matching rule is a gap: write the rule.
5. **Gate.** `CHECK check` until `OK`. Do not add content just to silence the script: if an item does not apply, use `na:` with a real reason.
6. **Adversarial review.** Reread the spec as a skeptical reviewer with `references/review.md`, fix it, run `CHECK check` again. Generate `spec/SPEC.md` with `CHECK report` and give the user a short summary: domains, assumptions and open questions. Move on to `plan` only when the user approves or said to go straight ahead.

## adopt: spec from an existing project
Follow `references/adopt.md`: read the code, write the spec of what the system **already does**, link the code to the rule IDs, and turn missing tests into tasks.

## plan
```
CHECK plan                    # creates spec/plan.yaml and spec/tasks.yaml
```
- `spec/plan.yaml`: `stack` per layer, technical `decisions` (`D01` — one line with the reason, or an ADR-lite dict: `decision`, `because`, `rejected`, `accepted_loss`, `revisit_when`), `data_model` (every domain entity; an entity may be a dict with `fields` + `relations` — `{to, kind, via}` — feeding ER diagram generators), `contracts` (string citing rules, or a dict: `kind` http|event|queue|job|screen, `producer`, `consumers`, `idempotency`, `on_failure` — required for async kinds — `rules`), optional `external` systems and `structure`. Business rules stay in the domains; the plan only cites IDs. In `spec_version: 2` the gate also blocks tech in `constraints.infra_forbidden` and requires hyped tech (kubernetes, kafka, event-sourcing, microservices, service-mesh) to be justified by a decision citing an NF or a constraint.
- `spec/tasks.yaml`: small vertical slices in dependency order:
```yaml
T01: {title: "Project setup", decisions: [D01], files: [pyproject.toml]}
T02: {title: "Create task", story: TSK-UC01, rules: [TSK-R01], depends_on: [T01], files: [app/tasks.py]}
T03: {title: "Archive task", story: TSK-UC03, rules: [TSK-R04], depends_on: [T02], parallel: true}
```
Fields: `title`, `rules` and/or `decisions` (at least one), `story`, `depends_on`, `parallel`, `files`, `status` (`todo|doing|done`).
`CHECK check --plan` requires the plan, **every rule and every story in some task**, no unknown references, no dependency cycles, and no P1 (MVP) task depending on a P2/P3 task. Parallel tasks touching the same files raise a warning.

## feature: change an existing spec
```
CHECK feature export-csv      # creates spec/features/NNN-export-csv.yaml
```
1. Edit the domains first: they always hold the **current** state. Use the description as the input of a short interview (step 2 of `new`) limited to the affected domains.
2. Record the delta in the feature file: `adds`, `changes`, `removes` (rule IDs), `use_cases`, `tasks`, `status` (`draft|approved|done`).
3. `CHECK check` verifies that added/changed IDs exist, removed IDs are gone and never reused, and a `done` feature only references `done` tasks. `CHECK report` adds a changelog.
Then add the tasks (`plan`) and run `implement` for them.

## implement
Follow `references/implement.md`: `CHECK next --start` -> code + tests citing the rule IDs -> `CHECK done T02` -> repeat -> `CHECK finish`. Arguments: none (whole loop), a task ID (only that task) or `mvp` (stop when no P1 task is left).

## If the agent cannot run commands
Follow the same flow manually: create the files from `templates/`, answer the packs from `packs/*.yaml` directly in `checklist.yaml`, check the limits by hand (rule <= 500 characters, no TODO, no open questions, every rule with code and a test).

## References
- `references/writing-rules.md`: how to write good, short rules.
- `references/review.md`: adversarial review questions.
- `references/implement.md`: task loop and final gate.
- `references/adopt.md`: spec from existing code.
- `references/example/spec/`: minimal spec that passes the gate.
- `packs/*.yaml`: checklists per app type (read only the ones that apply).
- `templates/`: files created by the commands.
