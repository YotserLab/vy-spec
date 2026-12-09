"""Tests for scripts/check.py.

Covers the example spec (must always pass) and every gate added by
spec_version 2: constraints, ADR-lite decisions, infra_forbidden, the
hype/complexity budget, structured contracts, data_model relations and
the export command.
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "scripts" / "check.py"
EXAMPLE = ROOT / "references" / "example" / "spec"

spec = importlib.util.spec_from_file_location("vy_check", CHECK)
vy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vy)


@pytest.fixture
def spec_dir(tmp_path):
    d = tmp_path / "spec"
    shutil.copytree(EXAMPLE, d)
    return d


def load(d, name):
    return yaml.safe_load((d / name).read_text(encoding="utf-8"))


def save(d, name, obj):
    (d / name).write_text(yaml.safe_dump(obj, sort_keys=False), encoding="utf-8")


def errors(d, plan=True):
    e, w, _ = vy.run_check(d, plan)
    return e, w


def has(lines, frag):
    return any(frag in x for x in lines)


def run(*args, cwd=None):
    return subprocess.run([sys.executable, str(CHECK), *args],
                          capture_output=True, text=True, cwd=cwd or ROOT)


# ---------- baseline ----------

def test_example_passes_check(spec_dir):
    e, _ = errors(spec_dir, plan=False)
    assert e == []


def test_example_passes_plan(spec_dir):
    e, w = errors(spec_dir)
    assert e == []


def test_v1_legacy_spec_still_passes(spec_dir):
    s = load(spec_dir, "spec.yaml")
    s.pop("spec_version")
    s.pop("constraints")
    save(spec_dir, "spec.yaml", s)
    p = load(spec_dir, "plan.yaml")
    p["decisions"]["D01"] = "SQLite file in ./data: single local user, no server (A01)."
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert e == []


# ---------- spec_version / constraints ----------

def test_spec_version_newer_than_script_fails(spec_dir):
    s = load(spec_dir, "spec.yaml")
    s["spec_version"] = 9
    save(spec_dir, "spec.yaml", s)
    e, _ = errors(spec_dir, plan=False)
    assert has(e, "newer than this check.py")


def test_size_m_requires_constraints(spec_dir):
    s = load(spec_dir, "spec.yaml")
    s["size"] = "M"
    s.pop("constraints")
    save(spec_dir, "spec.yaml", s)
    e, _ = errors(spec_dir, plan=False)
    assert has(e, "size M needs 'constraints'")


def test_size_l_rejects_na_constraints(spec_dir):
    s = load(spec_dir, "spec.yaml")
    s["size"] = "L"
    s["constraints"] = "na: nothing"
    save(spec_dir, "spec.yaml", s)
    e, _ = errors(spec_dir, plan=False)
    assert has(e, "size L needs 'constraints' with real values")


# ---------- ADR-lite decisions ----------

def test_dict_decision_requires_v2(spec_dir):
    s = load(spec_dir, "spec.yaml")
    s["spec_version"] = 1
    save(spec_dir, "spec.yaml", s)
    e, _ = errors(spec_dir)
    assert has(e, "D01 uses the dict form, which needs spec_version: 2")


def test_infra_forbidden_blocks_stack(spec_dir):
    p = load(spec_dir, "plan.yaml")
    p["stack"]["orchestration"] = "kubernetes"
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert has(e, "forbidden by constraints.infra_forbidden")


def test_infra_forbidden_blocks_decision(spec_dir):
    p = load(spec_dir, "plan.yaml")
    p["decisions"]["D09"] = "Kubernetes for orchestration."
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert has(e, "D09 chooses 'kubernetes', forbidden")


def test_hype_tech_needs_justification(spec_dir):
    p = load(spec_dir, "plan.yaml")
    p["stack"]["messaging"] = "kafka"
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert has(e, "justify it in a decision citing an NF or a constraint")


def test_hype_tech_justified_passes(spec_dir):
    p = load(spec_dir, "plan.yaml")
    p["stack"]["messaging"] = "kafka"
    p["decisions"]["D04"] = "Kafka for events (NF01 throughput; constraints allow it)."
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert not has(e, "justify it in a decision")


# ---------- structured contracts ----------

def dict_contract(spec_dir, drop=(), **over):
    c = {"kind": "event", "producer": "tasks", "consumers": ["notify-svc"],
         "on_failure": "retry -> DLQ", "rules": ["TSK-R04"]}
    c.update(over)
    for k in drop:
        c.pop(k, None)
    p = load(spec_dir, "plan.yaml")
    p["contracts"]["task.archived"] = c
    p.setdefault("external", ["notify-svc"])
    save(spec_dir, "plan.yaml", p)


def test_structured_contract_passes(spec_dir):
    dict_contract(spec_dir)
    e, _ = errors(spec_dir)
    assert e == []


def test_async_contract_needs_on_failure(spec_dir):
    dict_contract(spec_dir, drop=["on_failure"])
    e, _ = errors(spec_dir)
    assert has(e, "is async: needs 'on_failure'")


def test_contract_unknown_consumer(spec_dir):
    dict_contract(spec_dir, consumers=["ghost"])
    e, _ = errors(spec_dir)
    assert has(e, "consumers 'ghost' is not a domain or an entry in 'external'")


def test_contract_needs_kind(spec_dir):
    dict_contract(spec_dir, kind=None)
    e, _ = errors(spec_dir)
    assert has(e, "needs 'kind'")


def test_contract_cycle_is_a_warning(spec_dir):
    dict_contract(spec_dir, consumers=["tasks"])
    e, w = errors(spec_dir)
    assert e == []
    assert has(w, "contract cycle")


# ---------- data_model relations ----------

def test_relation_to_unknown_entity(spec_dir):
    p = load(spec_dir, "plan.yaml")
    p["data_model"]["Task"] = {"fields": p["data_model"]["Task"],
                               "relations": [{"to": "Ghost", "kind": "many-to-one"}]}
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert has(e, "relations items need 'to' = a known entity")


def test_relation_bad_kind(spec_dir):
    p = load(spec_dir, "plan.yaml")
    p["data_model"]["Task"] = {"fields": p["data_model"]["Task"],
                               "relations": [{"to": "Task", "kind": "linked"}]}
    save(spec_dir, "plan.yaml", p)
    e, _ = errors(spec_dir)
    assert has(e, "kind must be one of")


# ---------- export ----------

def test_export_emits_normalized_json(spec_dir):
    r = run("export", "--dir", str(spec_dir))
    assert r.returncode == 0
    d = json.loads(r.stdout)
    assert set(d) >= {"entities", "states", "contracts", "tasks"}
    task = next(e for e in d["entities"] if e["name"] == "Task")
    assert task["domain"] == "tasks" and "title" in str(task["fields"])
    assert d["states"][0]["edges"] == [["pending", "in_progress"], ["in_progress", "done"]]
    get = next(c for c in d["contracts"] if c["name"] == "GET /tasks")
    assert get["kind"] == "http" and "TSK-R04" in get["rules"]


# ---------- LOGWORK hints ----------

def test_done_hints_logwork(spec_dir, tmp_path):
    (tmp_path / "LOGWORK.md").write_text("# log\n", encoding="utf-8")
    r = run("done", "T01", "--dir", str(spec_dir), cwd=tmp_path)
    assert r.returncode == 0
    assert "LOGWORK.md" in r.stdout


def test_done_silent_without_logwork(spec_dir, tmp_path):
    r = run("done", "T01", "--dir", str(spec_dir), cwd=tmp_path)
    assert r.returncode == 0
    assert "LOGWORK.md" not in r.stdout
