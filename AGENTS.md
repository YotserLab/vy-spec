# Working on vy-spec

`SKILL.md` is the entry point (subcommand table + flows). `scripts/check.py` is the
single-file gate; `templates/` holds what the commands create, `packs/` the
checklists per app type, `references/` the guides and the example spec.

## Invariants

- `references/example/spec/` must always pass `check` and `check --plan`. Change the
  example and the schema together.
- New gated fields require bumping `SPEC_VERSION` in `scripts/check.py`, so specs
  written for older versions keep passing. `spec_version` absent in `spec.yaml` = v1.
- Dual-form fields (string | dict) must keep the string form working — a spec that
  passes today may never start failing because the schema grew.
- The gate checks **presence and consistency only** — never correctness, never LLM
  opinion. New checks are yes/no string or structure tests.
- Docs travel with code: schema changes update `SKILL.md`, `README.md`,
  `references/writing-rules.md` and `templates/` in the same commit.

## Verify

```sh
uv run --with pytest --with pyyaml python -m pytest -q tests
python3 scripts/check.py check --plan --dir references/example/spec
cd cli && go vet . && go build -o vyspec .   # when touching cli/
```

Every new gate gets a test in `tests/test_check.py` (copy the example to
`tmp_path`, mutate the YAML, assert on `run_check` errors/warnings or CLI output).

## Commits

- Conventional Commits, English, imperative summary <= 72 chars.
- No AI attribution: no `Co-Authored-By`, no `Generated with` trailers.
