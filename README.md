# vy-spec

A lean spec-first skill for coding agents (Antigravity, Devin, OpenCode, Claude Code), with one command and subcommands:

```
/vy-spec new an orders app with PIX payment   # interview -> YAML spec -> gate -> review
/vy-spec adopt                                # spec from an existing project's code
/vy-spec plan                                 # technical plan + dependency-ordered tasks
/vy-spec implement                            # task loop, MVP first, until finish
/vy-spec feature export-csv Export orders     # change an existing spec (delta)
/vy-spec                                      # where am I? shows the next step
```

The agent writes **short, verifiable YAML** (domains, rules with IDs, prioritized stories, checklist, technical plan, tasks), and one deterministic script (`scripts/check.py`) blocks coding until the spec passes, then decides which task is next and when the work is finished. Every gate is a yes/no Python check, not an LLM opinion. Inspired by [GitHub Spec Kit](https://github.com/github/spec-kit), but smaller. The `vy-` prefix avoids clashing with other spec skills or `/speckit.*` commands.

## Subcommands
| Command | What it does |
|---|---|
| `/vy-spec new <description>` | Triage S/M/L, one interview round (max 8 questions), YAML spec, `check`, adversarial review, `report` |
| `/vy-spec adopt [focus]` | Reads code, models, routes and tests; writes the spec of what already exists; adds `# ORD-R01` comments; turns missing tests into tasks |
| `/vy-spec plan` | `plan.yaml` (stack, decisions, data model, contracts) and `tasks.yaml` until `check --plan` passes |
| `/vy-spec feature <name> <description>` | Updates the domains and records the delta in `spec/features/NNN-name.yaml` |
| `/vy-spec implement [T03\|mvp]` | `next --start` -> code + tests citing rule IDs -> `done` -> repeat -> `finish`; logs durable findings to `LOGWORK.md` when present |
| `/vy-spec next` / `done T02` / `finish` | One step of the loop |
| `/vy-spec check` / `trace` / `report` | Validate, cross-check rules against code and tests, generate `spec/SPEC.md` |
| `/vy-spec` or `/vy-spec status` | Shows where the project is in the flow and the next command |

## CLI viewer (Go)
A standalone binary renders a `spec/` folder as an interactive page (search, linked ID
chips opening a detail modal, an Obsidian-style force graph, DER/contracts/states/task
diagrams generated from the YAML data):
```sh
cd cli && go build -o vyspec .
./vyspec view  <path>/spec              # writes <path>/spec/viewer.html (single file, file://)
./vyspec serve <path>/spec --addr=:8484 # localhost; re-reads the YAML on every refresh
./vyspec export <path>/spec             # normalized JSON to stdout
```
Diagrams render in the browser via mermaid.js from the structured data (relations,
contract producer/consumers, states, depends_on) — nothing mermaid is stored in the spec.

## Workflow
```mermaid
flowchart TD
  REQ["Request"] --> SMALL{"Small bugfix or visual tweak?"}
  SMALL -- yes --> CODE["Just code it"]
  SMALL -- "no, new app" --> TRI
  SMALL -- "no, existing code without spec" --> ADOPT

  subgraph NEW ["/vy-spec new"]
    TRI["Triage S / M / L + interview (max 8 questions)"] --> INIT["init, packs add, domain"]
    INIT --> FILL["Fill spec.yaml, domains/, checklist.yaml"]
    FILL --> CHECK{"check"}
    CHECK -- FAILED --> FILL
    CHECK -- OK --> REV["Adversarial review + report"]
    REV --> OK{"User approves?"}
    OK -- no --> FILL
  end

  subgraph ADP ["/vy-spec adopt"]
    ADOPT["Read code, models, routes, tests"] --> AFILL["Rules and stories from real behavior;<br/>doubts become A01 / open questions"]
    AFILL --> LINK["# ORD-R01 comments in existing code"]
  end

  subgraph PLN ["/vy-spec plan"]
    PLAN["plan.yaml + tasks.yaml"] --> CPLAN{"check --plan"}
    CPLAN -- FAILED --> PLAN
  end

  OK -- yes --> PLAN
  LINK --> PLAN

  subgraph IMPL ["/vy-spec implement"]
    NEXT["next --start (MVP first)"] --> WORK["Code + tests citing rule IDs"]
    WORK --> DONE{"done T01"}
    DONE -- NOT DONE --> WORK
    DONE -- ok --> MORE{"More tasks?"}
    DONE -- "story group complete" --> LW["LOGWORK.md group entry (if present)"] --> MORE
    MORE -- yes --> NEXT
    MORE -- no --> FIN{"finish"}
    FIN -- gaps --> GAPS["trace --to-tasks"] --> NEXT
  end

  CPLAN -- OK --> NEXT
  FIN -- FINISHED --> REP["report + summary to the user"]
  REP --> LW2["LOGWORK.md final entry +<br/>HANDOFF.md refresh (if present)"]
  REP -. "/vy-spec feature" .-> FEAT["feature NNN-name:<br/>update domains + delta"] --> CHECK
```

Every artifact points to the rule IDs, so the script can follow a rule from the spec to the code:
```mermaid
flowchart LR
  RULE["Rule ORD-R01<br/>domains/orders.yaml"] --> STORY["Story ORD-UC01 P1<br/>Given / When / Then"]
  RULE --> CL["checklist.yaml<br/>yes ORD-R01"]
  RULE --> CONTRACT["Contract POST /orders<br/>plan.yaml"]
  DEC["Decision D01<br/>plan.yaml"] --> TASK
  STORY --> TASK["Task T02<br/>tasks.yaml"]
  RULE --> TASK
  TASK --> SRC["Code: # ORD-R01"]
  TASK --> TEST["Test: test_ORD_R01_..."]
```

## Why
- **No invented gaps:** what was not confirmed becomes an assumption (`A01`) or an open question; what does not apply becomes `na: reason`.
- **One source per fact:** plan, tasks, code and tests only cite IDs (`ORD-R01`).
- **Proportional:** size `S`/`M`/`L` sets how many domains and packs are required.
- **Traceable:** `trace` cross-checks rule IDs against code and tests.

## Memory files (optional)
If the project keeps a `LOGWORK.md` (append-only technical history) next to `spec/`, the implement loop writes to it:

- `done T<n>` prints a hint: log durable findings only (deviations from a `D01`, spec fixes mid-loop, non-obvious fixes) — trivial tasks need no entry.
- When a task closes all tasks of a story, the hint asks for the consolidated group entry (task IDs, decisions applied, deviations, leftovers).
- `finish` asks for the final entry and a `HANDOFF.md` refresh when that file exists.

Entries cite IDs only (`ORD-R04`, `D02`, `T05`): `tasks.yaml` already holds status and the spec holds the rules — the log records what the spec did not predict.

## Install
Requires Python 3.9+ and PyYAML (`pip install pyyaml`), or [uv](https://docs.astral.sh/uv/) (`uv run scripts/check.py` installs PyYAML by itself). Clone once, then link the skill into each tool:
```sh
git clone git@github.com:YotserLab/vy-spec.git ~/.local/share/vy-spec
cd ~/.local/share/vy-spec
```

| Tool | Global (all projects) | Per project (run from the project root) |
|---|---|---|
| Antigravity (AGY) | `./install.sh agy` -> `~/.gemini/config/skills/vy-spec` | `<clone>/install.sh agy --project` -> `.agents/skills/vy-spec` |
| Devin (IDE and CLI) | `./install.sh devin` -> `~/.config/devin/skills/vy-spec` | `<clone>/install.sh devin --project` -> `.devin/skills/vy-spec` |
| OpenCode | `./install.sh opencode` -> `~/.config/opencode/skills/vy-spec` | `<clone>/install.sh opencode --project` -> `.opencode/skills/vy-spec` |
| Claude Code | `./install.sh claude` -> `~/.claude/skills/vy-spec` | `<clone>/install.sh claude --project` -> `.claude/skills/vy-spec` |
| All of them | `./install.sh all` | `<clone>/install.sh all --project` |

Global installs are symlinks (update with `git pull`). Project installs are copies you can commit. Manual install: clone or copy this repository as a folder named `vy-spec` inside the tool's skills folder.

## Script commands
The subcommands run `scripts/check.py`. You can also run it yourself from the project root: `CHECK` = `python <install>/vy-spec/scripts/check.py`.

| Command | What it does |
|---|---|
| `CHECK init S\|M\|L` | Creates `spec/` and installs the protocol in `AGENTS.md` |
| `CHECK domain <name> <PREFIX>` | Creates `spec/domains/<name>.yaml` |
| `CHECK packs list` | Lists checklist packs (skill and `[project]`) |
| `CHECK packs add <names...>` | Adds pack items to `spec/checklist.yaml` |
| `CHECK packs new <name>` | Creates a project pack in `spec/packs/<name>.yaml` |
| `CHECK plan` | Creates `spec/plan.yaml` and `spec/tasks.yaml` |
| `CHECK feature <name>` | Creates `spec/features/NNN-<name>.yaml` (delta for an existing spec) |
| `CHECK check [--plan]` | Validates the spec; exit 1 on any problem |
| `CHECK report` | Generates `spec/SPEC.md`, a readable view |
| `CHECK trace [--strict] [--to-tasks]` | Rules without code/tests, orphan IDs; optionally appends gap tasks |
| `CHECK next [--start]` | Next ready task (dependencies done, P1 first) with its rules, acceptance and files; `--start` marks it `doing` |
| `CHECK done <T01>` | Marks the task `done`; refuses while a dependency is open or a rule of the task has no code or no test; prints a `LOGWORK.md` hint when the file exists |
| `CHECK finish` | Final gate: `check --plan` OK, every task `done`, every rule with code and a test, no orphan IDs; asks for the `LOGWORK.md` final entry when the file exists |
| `CHECK status` | Where the project is in the flow and the next `/vy-spec` command |

All commands accept `--dir <folder>` (default `spec`).

## Spec layout
```
spec/
  spec.yaml          spec_version, vision, users, scope, out_of_scope, domains, NF01, constraints, A01, open questions
  domains/*.yaml     entities, states, permissions, rules (ORD-R01), use cases (ORD-UC01), edge cases
  checklist.yaml     pack items answered "yes ORD-R01" | "na: reason" | "?"
  plan.yaml          stack, decisions (D01), data_model, contracts, structure
  tasks.yaml         T01: title, rules/decisions, story, depends_on, parallel, files, status
  features/*.yaml    NNN-name: adds / changes / removes rule IDs, use_cases, tasks, status
  packs/*.yaml       project checklist packs (override skill packs with the same name)
  SPEC.md            generated by report
```

A use case is a prioritized story with Given/When/Then acceptance:
```yaml
ORD-UC01:
  priority: P1                     # P1 = MVP
  story: Customer places and pays an order
  rules: [ORD-R02, ORD-R03]
  acceptance:
    - "Given a cart with 2 items, when the customer pays, then the order is paid"
```

A complete spec that passes `check --plan` is in `references/example/spec/`.

## What `check` validates
- No `TODO`, no open questions, every required section filled or `na: reason`.
- Rules: `PREFIX-R01` IDs, one line, at most 500 characters, at most 15 per domain.
- Domain count fits the size (`S` up to 2, `M` up to 6).
- Stories: `PREFIX-UC01` IDs, `P1`/`P2`/`P3`, known rules, Given/When/Then acceptance, at least one P1.
- Edge cases and checklist answers cite existing rules, NFs, assumptions or decisions.
- Required packs (`base`, `security`, and others for M/L) are decided or discarded with a reason.
- Project packs: valid name, `when`, `required_for` and `<pack>.01` item IDs.
- Tasks: known rules, decisions, stories and dependencies; no cycles; no P1 task depending on P2/P3; warning when parallel tasks touch the same files.
- `--plan`: `plan.yaml` exists, every domain entity is in `data_model`, contracts cite rules, every rule and story is in a task.
- Features: added/changed IDs exist, removed IDs are gone and never reused, a `done` feature only references `done` tasks.
- `spec_version: 2` adds: `constraints` required for M (dict or `na:`) and L (non-empty dict); decisions may be an ADR-lite dict (`decision`, `because`, `rejected`, `accepted_loss`, `revisit_when`); tech listed in `constraints.infra_forbidden` is blocked in `stack`/decisions; hyped tech (kubernetes, kafka, event-sourcing, microservices, service-mesh) requires a decision citing an NF or a constraint. Specs without `spec_version` keep the v1 rules.

## Repository layout
```
SKILL.md            the skill: subcommand table and the new / plan / feature flows
scripts/check.py    the gate (single file)
references/         implement loop, adopt guide, writing rules, review questions, example spec
templates/          files created by the commands
packs/              checklists per app type (auth, api, payments, lgpd, ...)
tests/              pytest suite for check.py
cli/                Go binary: vyspec view/serve/export renders a spec/ as a page
install.sh          links or copies the skill into a tool's skills folder
```

## Development
```sh
pip install pyyaml pytest
python -m pytest -q tests
# or, with uv:
uv run --with pytest --with pyyaml python -m pytest -q tests
```
