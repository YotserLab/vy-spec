# implement: task loop

Goal: turn `spec/tasks.yaml` into working code **without leaving the spec**. The script decides which task is next, when a task is done and when the work is finished.

## Arguments
- None: run the loop until `CHECK finish` passes.
- A task ID (`T03`): do only that task.
- `mvp`: stop when no P1 task is left (tasks shown with `(MVP)`).

## Loop
1. **Pick:** `CHECK next --start`. It refuses (BLOCKED) if the spec does not pass `check --plan`: fix it first (`/vy-spec plan`). It shows the task, its story with the Given/When/Then scenarios, the rules, the decisions, the files and the dependencies.
2. **Implement only that task.** Follow the cited decisions (`D01`) and touch the listed files. Do not add behavior that no rule describes.
3. **Test:** at least one test per rule and per acceptance scenario. Cite the rule ID in a comment near the code (`# TSK-R01`) and in the test name (`test_TSK_R01_empty_title`). Run the project's test suite: it must pass.
4. **Close:** `CHECK done T02`. If it prints NOT DONE, fix what it lists and run it again. Never set `status: done` by hand.
5. **Log (only if the project keeps a `LOGWORK.md`):** append a short entry when something durable happened — a deviation from a `D01`, a spec fix mid-loop, a non-obvious fix. When a task group ends (all tasks of a story done, an `mvp` stop), always write the consolidated entry: task IDs done, decisions applied, deviations, leftovers. Cite IDs only — `tasks.yaml` already holds status, and the spec holds the rules. Trivial tasks need no entry.
6. Repeat from step 1 until `CHECK next` prints "all tasks done".

## Finish
```
CHECK finish
```
It must print FINISHED: `check --plan` OK, every task `done`, every rule with code and a test, no orphan IDs. For each gap it lists:
- Missing code or test: write it, or run `CHECK trace --to-tasks` to turn the gaps into tasks and go back to the loop.
- Orphan ID (cited in code but not in the spec, or removed by a feature): remove the citation or add the rule to the spec.
Then run `CHECK report` and give the user a short summary: tasks done, assumptions (`A01`) still unconfirmed and anything left out. If the project keeps a `LOGWORK.md`, append the final entry (tasks done, deviations, leftovers) and refresh `HANDOFF.md` if it exists.

## When the spec is wrong
If the code needs behavior the spec does not have, or contradicts a rule: **stop the loop**. Update the spec first (`/vy-spec feature <name>`), run `CHECK check --plan`, and only then continue. Ask the user when the change is a business decision.

## Without commands
Pick the first `todo` task whose `depends_on` are all `done` (P1 first), implement it with tests citing the rule IDs, set its `status: done` and repeat. At the end, check by hand that every rule ID appears in the code and in a test.
