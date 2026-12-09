#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml"]
# ///
"""vy-spec: spec gate for coding agents.

Usage (from inside the project):
  check.py init <S|M|L>             creates spec/ and installs the protocol in AGENTS.md
  check.py domain <name> <PREF>     creates spec/domains/<name>.yaml
  check.py packs list|add|new ...   lists packs / adds items to the checklist / creates a project pack
  check.py plan                     creates spec/plan.yaml and spec/tasks.yaml
  check.py feature <name>           creates spec/features/NNN-<name>.yaml (change to an existing spec)
  check.py check [--plan]           validates the spec (exit 1 if there are problems)
  check.py report                   generates spec/SPEC.md (readable view)
  check.py export                   prints the spec as normalized JSON (entities, states, contracts, tasks) for diagram generators
  check.py trace [--strict] [--to-tasks]
                                    cross-checks rule IDs against code and tests
  check.py next [--start]           shows the next ready task (MVP first); --start marks it doing
  check.py done <T01>               marks a task done (its rules need code and a test)
  check.py finish                   final gate: plan OK, every task done, full trace coverage
  check.py status                   where the project is in the flow and the next step
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is missing: pip install pyyaml (or run with: uv run check.py ...)")

SKILL = Path(__file__).resolve().parent.parent
RULE = r"[A-Z]{2,6}-R\d{2,3}"
RULE_RE = re.compile(rf"\b{RULE}\b")
CODE_REF_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,6})[-_](R\d{2,3})(?![0-9])")  # ORD-R01 or test_ORD_R01
REF_RE = re.compile(rf"\b(?:{RULE}|NF\d{{2,3}}|A\d{{2,3}}|D\d{{2,3}})\b")
GWT_RE = re.compile(r"\bgiven\b.*\bwhen\b.*\bthen\b", re.I | re.S)
MAX_LEN, MAX_RULES = 500, 15
MAX_DOMS = {"S": 2, "M": 6}
MAX_SHOWN = 40
PRIORITIES = ("P1", "P2", "P3")
TASK_STATUS = ("todo", "doing", "done")
FEATURE_STATUS = ("draft", "approved", "done")
SIZES = ("S", "M", "L")
SPEC_VERSION = 2
HYPE_RE = re.compile(r"\b(kubernetes|k8s|kafka|event[- ]sourcing|microservices?|service[- ]mesh)\b", re.I)
JUSTIFY_RE = re.compile(r"\bNF\d{2,3}\b|\bconstraints?\b", re.I)
DEC_KEYS = ("decision", "because", "rejected", "accepted_loss", "revisit_when")
CONTRACT_KINDS = ("http", "event", "queue", "job", "screen")
ASYNC_KINDS = ("event", "queue", "job")
REL_KINDS = ("one-to-one", "one-to-many", "many-to-one", "many-to-many")


# ---------- util ----------
def safe_load(path, errs):
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        errs.append(f"{path}: invalid YAML (text containing ': ' needs quotes): {e}")
        return None
    return {} if data is None else data


def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from walk(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from walk(v)
    elif o is not None:
        yield str(o)


def is_str(v):
    return isinstance(v, str) and v.strip() != ""


def is_na(v):
    return isinstance(v, str) and v.strip().lower().startswith("na:") and len(v.strip()) >= 8


def str_list(v):
    return isinstance(v, list) and all(is_str(x) for x in v)


def decision_text(v):
    return str(v.get("decision") or "") if isinstance(v, dict) else str(v)


def decision_full(v):
    return " ".join(str(x) for x in v.values() if x) if isinstance(v, dict) else str(v)


def struct_or_na(dom, key, tag, E):
    v = dom.get(key)
    if isinstance(v, str):
        if not is_na(v):
            E.append(f"{tag}: '{key}' must be a structure or 'na: reason'")
    elif not v:
        E.append(f"{tag}: '{key}' is empty (fill it in or use 'na: reason')")


def pack_errors(p, tag):
    errs = []
    if not isinstance(p, dict):
        return [f"{tag}: must be a mapping"]
    name = p.get("pack")
    if not (isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9-]*", name)):
        return [f"{tag}: 'pack' must be lowercase letters, digits and hyphens"]
    if not is_str(p.get("when")):
        errs.append(f"{tag}: missing 'when'")
    rf = p.get("required_for")
    if not isinstance(rf, list) or not set(rf) <= set(SIZES):
        errs.append(f"{tag}: 'required_for' must be a list with S, M and/or L")
    items = p.get("items")
    if not isinstance(items, dict) or not items:
        errs.append(f"{tag}: 'items' is empty")
    else:
        for k, v in items.items():
            if not re.fullmatch(rf"{re.escape(name)}\.\d{{2}}", str(k)):
                errs.append(f"{tag}: item '{k}' must follow {name}.01")
            if not is_str(v):
                errs.append(f"{tag}: item '{k}' has no question")
    return errs


def packs_available(d=None, errs=None):
    """Skill packs, overridden/extended by project packs in <spec>/packs/."""
    out = {}
    dirs = [(SKILL / "packs", "skill")]
    if d is not None:
        dirs.append((Path(d) / "packs", "project"))
    for folder, origin in dirs:
        for f in sorted(folder.glob("*.yaml")):
            e = []
            p = safe_load(f, e)
            e += pack_errors(p, f"packs/{f.name} ({origin})") if p is not None else []
            if e:
                if errs is not None:
                    errs.extend(e)
                continue
            p["origin"] = origin
            out[p["pack"]] = p
    return out


def load_domains(d, spec):
    rules, ucs, prefixes = {}, {}, set()
    for name in spec.get("domains") or []:
        f = d / "domains" / f"{name}.yaml"
        if not f.exists():
            continue
        dom = safe_load(f, []) or {}
        prefixes.add(dom.get("prefix"))
        for rid in (dom.get("rules") or {}):
            rules[str(rid)] = name
        if isinstance(dom.get("use_cases"), dict):
            for k, v in dom["use_cases"].items():
                if isinstance(v, dict):
                    ucs[str(k)] = v
    return rules, ucs, prefixes


def load_features(d):
    out = []
    for f in sorted((d / "features").glob("*.yaml")):
        out.append((f, safe_load(f, []) or {}))
    return out


def next_task_id(tasks):
    nums = [int(m.group(1)) for k in tasks for m in [re.fullmatch(r"T(\d{2,3})", str(k))] if m]
    return f"T{(max(nums) if nums else 0) + 1:02d}"


def topo_order(tasks):
    deps = {t: [x for x in (v.get("depends_on") or []) if x in tasks] for t, v in tasks.items()}
    order, done, visiting, cycles = [], set(), set(), []

    def visit(t, path):
        if t in done:
            return
        if t in visiting:
            cycles.append(path[path.index(t):] + [t])
            return
        visiting.add(t)
        for x in sorted(deps[t]):
            visit(x, path + [x])
        visiting.discard(t)
        done.add(t)
        order.append(t)

    for t in sorted(tasks):
        visit(t, [t])
    return order, cycles


# ---------- check ----------
def check_spec(spec, E, W):
    dict_keys = ["users", "non_functional", "assumptions", "discarded_packs"]
    list_keys = ["scope", "out_of_scope", "domains", "open_questions"]
    need = ["size", "vision"] + dict_keys + list_keys
    missing = [k for k in need if k not in spec]
    if missing:
        E.append(f"spec.yaml: missing keys: {', '.join(missing)}")
        return False
    for k in dict_keys:
        spec[k] = spec[k] or {}
    for k in list_keys:
        spec[k] = spec[k] or []
    if spec["size"] not in SIZES:
        E.append("spec.yaml: size must be S, M or L")
    if not is_str(spec["vision"]) or len(spec["vision"]) > 200:
        E.append("spec.yaml: 'vision' must be 1 sentence (<= 200 characters)")
    if not spec["users"]:
        E.append("spec.yaml: 'users' is empty")
    for k in ("scope", "out_of_scope", "domains"):
        if not spec[k]:
            E.append(f"spec.yaml: '{k}' is empty")
    lim = MAX_DOMS.get(spec["size"])
    if lim and len(spec["domains"]) > lim:
        E.append(f"spec.yaml: size {spec['size']} allows up to {lim} domains "
                 f"(has {len(spec['domains'])}); raise the size or merge domains")
    for q in spec["open_questions"]:
        E.append(f"open question: {q}")
    for k in spec["non_functional"]:
        if not re.fullmatch(r"NF\d{2,3}", str(k)):
            E.append(f"spec.yaml: invalid id in non_functional: {k} (use NF01)")
    for k in spec["assumptions"]:
        if not re.fullmatch(r"A\d{2,3}", str(k)):
            E.append(f"spec.yaml: invalid id in assumptions: {k} (use A01)")
    for k, v in spec["discarded_packs"].items():
        if k == "base":
            E.append("spec.yaml: the 'base' pack cannot be discarded")
        if not is_str(v) or len(v.strip()) < 5:
            E.append(f"spec.yaml: discarded_packs.{k} needs a reason (>= 5 characters)")
    if len(spec["scope"]) > 12:
        W.append("scope has more than 12 items: consider splitting into phases")
    ver = spec.get("spec_version") or 1
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        E.append("spec.yaml: 'spec_version' must be a positive integer")
    elif ver > SPEC_VERSION:
        E.append(f"spec.yaml: spec_version {ver} is newer than this check.py "
                 f"(max {SPEC_VERSION}); upgrade the skill")
    if ver >= 2:
        cs = spec.get("constraints")
        if isinstance(cs, dict):
            if not cs and spec["size"] == "L":
                E.append("spec.yaml: size L needs non-empty 'constraints'")
            for k in ("infra_allowed", "infra_forbidden"):
                if k in cs and not str_list(cs[k]):
                    E.append(f"spec.yaml: constraints.{k} must be a list of names")
        elif is_str(cs):
            if spec["size"] == "L":
                E.append("spec.yaml: size L needs 'constraints' with real values, not 'na:'")
            elif not is_na(cs):
                E.append("spec.yaml: 'constraints' must be a structure or 'na: reason'")
        elif cs is not None:
            E.append("spec.yaml: 'constraints' must be a structure or 'na: reason'")
        elif spec["size"] == "M":
            E.append("spec.yaml: size M needs 'constraints' (dict) or 'na: reason'")
        elif spec["size"] == "L":
            E.append("spec.yaml: size L needs 'constraints' (team, deadline, budget, infra)")
    return True


def check_domain(d, name, spec, E, prefixes):
    f = d / "domains" / f"{name}.yaml"
    tag = f"domains/{name}.yaml"
    empty = ({}, [], {}, set())
    if not f.exists():
        E.append(f"{tag}: does not exist (listed in spec.yaml)")
        return empty
    dom = safe_load(f, E)
    if dom is None:
        return empty
    if dom.get("domain") != name:
        E.append(f"{tag}: 'domain' must be '{name}'")
    pref = dom.get("prefix")
    if not (isinstance(pref, str) and re.fullmatch(r"[A-Z]{2,6}", pref)):
        E.append(f"{tag}: 'prefix' must be 2-6 uppercase letters")
        pref = None
    elif pref in prefixes:
        E.append(f"{tag}: prefix '{pref}' already used in '{prefixes[pref]}'")
    else:
        prefixes[pref] = name
    if not is_str(dom.get("summary")):
        E.append(f"{tag}: missing 'summary'")

    ents = dom.get("entities")
    if not isinstance(ents, dict) or not ents:
        E.append(f"{tag}: 'entities' is empty")
        ents = {}
    for en, fields in ents.items():
        if not isinstance(fields, list) or not fields:
            E.append(f"{tag}: entity '{en}' needs a list of fields")

    struct_or_na(dom, "states", tag, E)
    if isinstance(dom.get("states"), dict):
        for en, fl in dom["states"].items():
            if en not in ents:
                E.append(f"{tag}: states refers to unknown entity '{en}'")
            if not is_str(fl) or "->" not in fl:
                E.append(f"{tag}: states.{en} must use the format 'a -> b | c'")

    struct_or_na(dom, "permissions", tag, E)
    if isinstance(dom.get("permissions"), dict):
        for actor, actions in dom["permissions"].items():
            if actor not in spec["users"]:
                E.append(f"{tag}: actor '{actor}' is not in spec.users")
            if not isinstance(actions, list) or not actions:
                E.append(f"{tag}: permissions.{actor} needs a list of actions")

    rules = dom.get("rules")
    out = {}
    if not isinstance(rules, dict) or not rules:
        E.append(f"{tag}: 'rules' is empty")
    else:
        if len(rules) > MAX_RULES:
            E.append(f"{tag}: {len(rules)} rules (max. {MAX_RULES}); split the domain")
        for rid, txt in rules.items():
            if pref and not re.fullmatch(rf"{pref}-R\d{{2,3}}", str(rid)):
                E.append(f"{tag}: id '{rid}' must follow {pref}-R01")
            if not is_str(txt):
                E.append(f"{tag}: {rid} has no text")
            elif len(txt) > MAX_LEN:
                E.append(f"{tag}: {rid} has {len(txt)} characters (max. {MAX_LEN}); "
                         "shorten it or split into 2 rules")
            out[str(rid)] = txt

    refs, ucs = [], {}
    uc = dom.get("use_cases")
    if not isinstance(uc, dict) or not uc:
        E.append(f"{tag}: 'use_cases' is empty")
    else:
        for k, v in uc.items():
            k = str(k)
            if pref and not re.fullmatch(rf"{pref}-UC\d{{2,3}}", k):
                E.append(f"{tag}: use case id '{k}' must follow {pref}-UC01")
            if not isinstance(v, dict):
                E.append(f"{tag}: use case {k} needs priority, story, rules and acceptance")
                continue
            if v.get("priority") not in PRIORITIES:
                E.append(f"{tag}: {k} priority must be P1, P2 or P3")
            if not is_str(v.get("story")):
                E.append(f"{tag}: {k} needs a 'story' (actor does X)")
            ids = [str(x) for x in (v.get("rules") or [])] if isinstance(v.get("rules"), list) else []
            if not ids:
                E.append(f"{tag}: use case {k} does not cite any rule")
            refs.append((f"{tag} {k}", ids))
            acc = v.get("acceptance")
            if not str_list(acc) or not acc:
                E.append(f"{tag}: {k} needs at least one acceptance scenario")
            else:
                for a in acc:
                    if not GWT_RE.search(a):
                        E.append(f"{tag}: {k} acceptance must be 'Given ..., when ..., then ...': {a[:60]}")
            ucs[k] = v
    edges = dom.get("edge_cases")
    if edges is None or not isinstance(edges, list):
        E.append(f"{tag}: 'edge_cases' must be a list (can be [])")
    else:
        for b in edges:
            ids = RULE_RE.findall(str(b))
            if not ids:
                E.append(f"{tag}: edge case without an associated rule: {str(b)[:60]}")
            refs.append((f"{tag} edge case", ids))
    return out, refs, ucs, set(map(str, ents))


def check_checklist(d, spec, known, E, W, stats):
    f = d / "checklist.yaml"
    if not f.exists():
        E.append("checklist.yaml does not exist")
        return
    ck = safe_load(f, E)
    if ck is None:
        return
    avail = packs_available(d, E)
    items = {i: p["pack"] for p in avail.values() for i in p["items"]}
    disc = spec["discarded_packs"]
    for k in disc:
        if k != "base" and k not in avail:
            E.append(f"spec.yaml: discarded_packs refers to unknown pack '{k}'")
    for k in ck:
        if k not in items:
            E.append(f"checklist.yaml: unknown item '{k}'")
    used = {items[k] for k in ck if k in items}
    stats["packs"] = sorted(used)
    for name, p in avail.items():
        required = name == "base" or spec["size"] in p.get("required_for", list(SIZES))
        if name in used and name in disc:
            E.append(f"pack '{name}' is in the checklist and in discarded_packs")
        if name not in used and name not in disc and required:
            E.append(f"pack '{name}' has no decision ({p['when']}): "
                     f"`packs add {name}` or discard it with a reason in discarded_packs")
    pend = defaultdict(list)
    for name in used:
        for iid in avail[name]["items"]:
            if iid not in ck:
                E.append(f"checklist.yaml: item {iid} is missing")
                continue
            v = str(ck[iid]).strip()
            stats["items"] += 1
            if v == "?" or v == "":
                pend[name].append(iid)
            elif v.lower().startswith("na:"):
                if len(v) < 8:
                    E.append(f"checklist.yaml: {iid} 'na' needs a reason")
            elif v.lower().startswith("yes"):
                refs = REF_RE.findall(v)
                if not refs:
                    E.append(f"checklist.yaml: {iid} 'yes' must cite a rule/NF/assumption/decision")
                for r in refs:
                    if r not in known:
                        E.append(f"checklist.yaml: {iid} cites '{r}', which does not exist")
            else:
                E.append(f"checklist.yaml: {iid} invalid format (use 'yes ID', 'na: reason' or '?')")
    for name, ids in pend.items():
        E.append(f"pack '{name}': {len(ids)} pending items ({', '.join(ids)})")


def check_tech_plan(d, ctx, require, E, W, spec=None):
    f = d / "plan.yaml"
    if not f.exists():
        if require:
            E.append("plan.yaml does not exist (run: check.py plan)")
        return {}
    p = safe_load(f, E)
    if p is None:
        return {}
    stack = p.get("stack")
    if not isinstance(stack, dict) or not stack or not all(is_str(v) for v in stack.values()):
        E.append("plan.yaml: 'stack' must map layer -> choice (e.g. backend: FastAPI)")
    decisions = p.get("decisions") or {}
    if not isinstance(decisions, dict):
        E.append("plan.yaml: 'decisions' must map D01 -> 'decision (why)'")
        decisions = {}
    ver = spec.get("spec_version") or 1 if spec else 1
    ver = ver if isinstance(ver, int) and not isinstance(ver, bool) else 1
    for k, v in decisions.items():
        if not re.fullmatch(r"D\d{2,3}", str(k)):
            E.append(f"plan.yaml: invalid decision id {k} (use D01)")
        if isinstance(v, dict):
            if ver < 2:
                E.append(f"plan.yaml: {k} uses the dict form, which needs spec_version: 2")
            if not is_str(v.get("decision")):
                E.append(f"plan.yaml: {k} dict needs a 'decision' text")
            for dk, dv in v.items():
                if dk not in DEC_KEYS:
                    W.append(f"plan.yaml: {k} has unknown key '{dk}'")
                elif not is_str(dv):
                    E.append(f"plan.yaml: {k}.{dk} needs text")
                elif len(dv) > MAX_LEN:
                    E.append(f"plan.yaml: {k}.{dk} has {len(dv)} characters (max. {MAX_LEN})")
        elif not is_str(v):
            E.append(f"plan.yaml: {k} has no text")
        elif len(v) > MAX_LEN:
            E.append(f"plan.yaml: {k} has {len(v)} characters (max. {MAX_LEN})")
    if ver >= 2:
        cs = spec.get("constraints") if spec else None
        forbidden = cs.get("infra_forbidden") or [] if isinstance(cs, dict) else []
        for layer, choice in (stack or {}).items():
            for bad in forbidden:
                if re.search(rf"\b{re.escape(str(bad))}\b", str(choice), re.I):
                    E.append(f"plan.yaml: stack.{layer} uses '{bad}', forbidden by constraints.infra_forbidden")
            m = HYPE_RE.search(str(choice))
            if m and not any(HYPE_RE.search(decision_text(dv)) and JUSTIFY_RE.search(decision_full(dv))
                             for dv in decisions.values()):
                E.append(f"plan.yaml: stack.{layer} uses '{m.group(0)}': "
                         "justify it in a decision citing an NF or a constraint")
        for k, v in decisions.items():
            chosen = decision_text(v)
            for bad in forbidden:
                if re.search(rf"\b{re.escape(str(bad))}\b", chosen, re.I):
                    E.append(f"plan.yaml: {k} chooses '{bad}', forbidden by constraints.infra_forbidden")
            m = HYPE_RE.search(chosen)
            if m and not JUSTIFY_RE.search(decision_full(v)):
                E.append(f"plan.yaml: {k} uses '{m.group(0)}': cite the NF or constraint that justifies it "
                         "(the 'rejected' field is not scanned)")
    ext = p.get("external")
    if ext is not None and not str_list(ext):
        E.append("plan.yaml: 'external' must be a list of external system names")
    actors = set(map(str, (spec or {}).get("domains") or [])) | set(map(str, ext or []))
    dm = p.get("data_model")
    if isinstance(dm, dict) and dm:
        for en, fields in dm.items():
            if str(en) not in ctx["entities"]:
                E.append(f"plan.yaml: data_model entity '{en}' is not in any domain")
            rels = []
            if isinstance(fields, dict):
                if ver < 2:
                    E.append(f"plan.yaml: data_model.{en} uses the dict form, which needs spec_version: 2")
                rels = fields.get("relations")
                fields = fields.get("fields")
                if rels is not None and not isinstance(rels, list):
                    E.append(f"plan.yaml: data_model.{en}.relations must be a list")
                    rels = []
            if not str_list(fields) or not fields:
                E.append(f"plan.yaml: data_model.{en} needs a list of 'field: type constraints'")
            for rel in rels or []:
                if not isinstance(rel, dict) or str(rel.get("to")) not in ctx["entities"]:
                    E.append(f"plan.yaml: data_model.{en}.relations items need 'to' = a known entity")
                elif str(rel.get("kind")) not in REL_KINDS:
                    E.append(f"plan.yaml: data_model.{en} -> {rel.get('to')}: "
                             f"kind must be one of {', '.join(REL_KINDS)}")
        for en in sorted(ctx["entities"] - set(map(str, dm))):
            E.append(f"plan.yaml: entity '{en}' is missing from data_model")
    elif not is_na(dm):
        E.append("plan.yaml: 'data_model' must be a structure or 'na: reason'")
    ct = p.get("contracts")
    if isinstance(ct, dict) and ct:
        edges = {}
        for k, v in ct.items():
            if isinstance(v, dict):
                if ver < 2:
                    E.append(f"plan.yaml: contract '{k}' uses the dict form, which needs spec_version: 2")
                if str(v.get("kind")) not in CONTRACT_KINDS:
                    E.append(f"plan.yaml: contract '{k}' needs 'kind': {' | '.join(CONTRACT_KINDS)}")
                for side in ("producer", "consumers"):
                    vv = v.get(side)
                    names = vv if isinstance(vv, list) else [vv] if vv else []
                    for n in names:
                        if str(n) not in actors:
                            E.append(f"plan.yaml: contract '{k}' {side} '{n}' is not a domain "
                                     "or an entry in 'external'")
                if str(v.get("kind")) in ASYNC_KINDS \
                        and not (is_na(v.get("on_failure")) or is_str(v.get("on_failure"))):
                    E.append(f"plan.yaml: contract '{k}' is async: needs 'on_failure' (or 'na: reason')")
                cons = v.get("consumers")
                cons = cons if isinstance(cons, list) else [cons] if cons else []
                for c in cons:
                    edges.setdefault(str(c), []).append(str(v.get("producer") or k))
            ids = RULE_RE.findall(str(v))
            if not ids:
                E.append(f"plan.yaml: contract '{k}' does not cite any rule")
            for i in ids:
                if i not in ctx["rules"]:
                    E.append(f"plan.yaml: contract '{k}' cites unknown rule '{i}'")
        _, cycles = topo_order({c: {"depends_on": ps} for c, ps in edges.items()})
        for cyc in cycles:
            W.append("plan.yaml: contract cycle between domains: " + " -> ".join(cyc))
    elif not is_na(ct):
        E.append("plan.yaml: 'contracts' must be a structure or 'na: reason'")
    return {str(k): v for k, v in decisions.items()}


def check_tasks(d, ctx, require, E, W):
    f = d / "tasks.yaml"
    if not f.exists():
        if require:
            E.append("tasks.yaml does not exist (format: T01: {title: ..., story: ORD-UC01, rules: [ORD-R01]})")
        return {}
    t = safe_load(f, E)
    if t is None:
        return {}
    if not isinstance(t, dict):
        E.append("tasks.yaml: must map T01 -> {title, rules, ...}")
        return {}
    tasks = {str(k): v for k, v in t.items() if isinstance(v, dict)}
    for tid in t:
        if str(tid) not in tasks:
            E.append(f"tasks.yaml: {tid} must be a mapping")
    covered, stories = set(), set()
    for tid, v in tasks.items():
        if not re.fullmatch(r"T\d{2,3}", tid):
            E.append(f"tasks.yaml: invalid task id {tid} (use T01)")
        if not is_str(v.get("title")):
            E.append(f"tasks.yaml: {tid} needs a 'title'")
        rules, decs = v.get("rules") or [], v.get("decisions") or []
        if not rules and not decs:
            E.append(f"tasks.yaml: {tid} must cite 'rules' or 'decisions'")
        for r in rules:
            if r not in ctx["rules"]:
                E.append(f"tasks.yaml: {tid} cites unknown rule '{r}'")
            covered.add(r)
        for x in decs:
            if x not in ctx["decisions"]:
                E.append(f"tasks.yaml: {tid} cites unknown decision '{x}'")
        st = v.get("story")
        if st is not None:
            if st not in ctx["ucs"]:
                E.append(f"tasks.yaml: {tid} cites unknown story '{st}'")
            stories.add(st)
        for dep in v.get("depends_on") or []:
            if dep == tid:
                E.append(f"tasks.yaml: {tid} depends on itself")
            elif dep not in tasks:
                E.append(f"tasks.yaml: {tid} depends on unknown task '{dep}'")
        if v.get("status", "todo") not in TASK_STATUS:
            E.append(f"tasks.yaml: {tid} status must be todo, doing or done")
        if "parallel" in v and not isinstance(v["parallel"], bool):
            E.append(f"tasks.yaml: {tid} 'parallel' must be true or false")
        if "files" in v and not str_list(v["files"]):
            E.append(f"tasks.yaml: {tid} 'files' must be a list of paths")
    _, cycles = topo_order(tasks)
    for c in cycles:
        E.append(f"tasks.yaml: dependency cycle {' -> '.join(c)}")
    prio = lambda tid: (ctx["ucs"].get(tasks[tid].get("story")) or {}).get("priority")
    for tid in tasks:
        if prio(tid) != "P1":
            continue
        seen, stack = set(), list(tasks[tid].get("depends_on") or [])
        while stack:
            x = stack.pop()
            if x in seen or x not in tasks:
                continue
            seen.add(x)
            if prio(x) in ("P2", "P3"):
                E.append(f"tasks.yaml: {tid} (P1/MVP) depends on {x} ({prio(x)}); the MVP must not "
                         "depend on lower-priority stories")
            stack += tasks[x].get("depends_on") or []
    par = [(tid, set(v.get("files") or [])) for tid, v in tasks.items() if v.get("parallel")]
    for i, (a, fa) in enumerate(par):
        for b, fb in par[i + 1:]:
            if fa & fb:
                W.append(f"tasks.yaml: parallel tasks {a} and {b} touch the same files "
                         f"({', '.join(sorted(fa & fb))})")
    if require:
        for r in sorted(set(ctx["rules"]) - covered):
            E.append(f"tasks.yaml: rule {r} is not in any task")
        for u in sorted(set(ctx["ucs"]) - stories):
            E.append(f"tasks.yaml: story {u} is not in any task")
    return tasks


def check_features(d, ctx, tasks, E):
    removed = {}
    nums = {}
    for f, ft in load_features(d):
        tag = f"features/{f.name}"
        m = re.fullmatch(r"(\d{3})-[a-z0-9][a-z0-9-]*", f.stem)
        if not m:
            E.append(f"{tag}: file name must be NNN-name.yaml")
        elif m.group(1) in nums:
            E.append(f"{tag}: number {m.group(1)} already used by {nums[m.group(1)]}")
        else:
            nums[m.group(1)] = f.name
        if ft.get("feature") != f.stem:
            E.append(f"{tag}: 'feature' must be '{f.stem}'")
        if not is_str(ft.get("summary")):
            E.append(f"{tag}: missing 'summary'")
        if ft.get("status") not in FEATURE_STATUS:
            E.append(f"{tag}: status must be draft, approved or done")
        adds, chg, rem = (ft.get(k) or [] for k in ("adds", "changes", "removes"))
        if not (adds or chg or rem):
            E.append(f"{tag}: needs at least one rule in adds, changes or removes")
        for r in list(adds) + list(chg):
            if r not in ctx["rules"]:
                E.append(f"{tag}: rule '{r}' is not in any domain (adds/changes must exist)")
            if r in removed:
                E.append(f"{tag}: rule '{r}' was removed in {removed[r]}; IDs are never reused")
        for r in rem:
            if r in ctx["rules"]:
                E.append(f"{tag}: removed rule '{r}' still exists in a domain (delete it; never reuse the ID)")
            removed[r] = f.stem
        for u in ft.get("use_cases") or []:
            if u not in ctx["ucs"]:
                E.append(f"{tag}: unknown use case '{u}'")
        for tid in ft.get("tasks") or []:
            if tid not in tasks:
                E.append(f"{tag}: unknown task '{tid}'")
            elif ft.get("status") == "done" and tasks[tid].get("status", "todo") != "done":
                E.append(f"{tag}: status is done but task {tid} is not")
    return removed


def run_check(d, plan=False):
    E, W = [], []
    stats = {"domains": 0, "rules": 0, "items": 0, "packs": [], "tasks": 0, "features": 0}
    s = d / "spec.yaml"
    if not s.exists():
        return [f"{s} does not exist. Run: check.py init <S|M|L>"], W, stats
    spec = safe_load(s, E)
    if spec is None or not check_spec(spec, E, W):
        return E, W, stats
    rules, refs, prefixes, ucs, entities = {}, [], {}, {}, set()
    for name in spec["domains"]:
        r, rf, u, en = check_domain(d, name, spec, E, prefixes)
        for rid, txt in r.items():
            if rid in rules:
                E.append(f"duplicate rule: {rid}")
            rules[rid] = txt
        for k, v in u.items():
            if k in ucs:
                E.append(f"duplicate use case: {k}")
            ucs[k] = v
        refs += rf
        entities |= en
    listed = set(spec["domains"])
    for f in sorted((d / "domains").glob("*.yaml")):
        if f.stem not in listed:
            W.append(f"domains/{f.name} is not in spec.domains")
    for where, ids in refs:
        for i in ids:
            if i not in rules:
                E.append(f"{where}: cites unknown rule '{i}'")
    if ucs and not any(v.get("priority") == "P1" for v in ucs.values()):
        E.append("no P1 use case: the MVP needs at least one P1 story")
    ctx = {"rules": rules, "ucs": ucs, "entities": entities}
    ctx["decisions"] = check_tech_plan(d, ctx, plan, E, W, spec)
    known = (set(rules) | set(map(str, spec["assumptions"])) | set(map(str, spec["non_functional"]))
             | set(ctx["decisions"]))
    check_checklist(d, spec, known, E, W, stats)
    tasks = check_tasks(d, ctx, plan, E, W)
    check_features(d, ctx, tasks, E)
    stats.update(domains=len(listed), rules=len(rules), tasks=len(tasks),
                 features=len(list((d / "features").glob("*.yaml"))))
    files = ([s, d / "checklist.yaml", d / "plan.yaml", d / "tasks.yaml"]
             + sorted((d / "domains").glob("*.yaml")) + sorted((d / "features").glob("*.yaml"))
             + sorted((d / "packs").glob("*.yaml")))
    for f in files:
        if f.exists():
            data = safe_load(f, [])
            if data is not None and any("TODO" in x for x in walk(data)):
                E.append(f"{f.relative_to(d)}: still contains TODO")
    return E, W, stats


def cmd_check(a):
    E, W, st = run_check(Path(a.dir), a.plan)
    for w in W:
        print(f"warning: {w}")
    if E:
        print(f"FAILED: {len(E)} problem(s). Fix the spec and run again.")
        for e in E[:MAX_SHOWN]:
            print(f" - {e}")
        if len(E) > MAX_SHOWN:
            print(f" ... +{len(E) - MAX_SHOWN} (fix these first)")
        sys.exit(1)
    extra = f", {st['tasks']} tasks" if st["tasks"] else ""
    extra += f", {st['features']} features" if st["features"] else ""
    print(f"OK: {st['domains']} domains, {st['rules']} rules, "
          f"{st['items']} checklist items ({', '.join(st['packs'])}){extra}.")


# ---------- init / domain / packs / plan / feature ----------
def template(name):
    return (SKILL / "templates" / name).read_text(encoding="utf-8")


def add_packs(d, names):
    avail = packs_available(d)
    f = d / "checklist.yaml"
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    for n in names:
        if n not in avail:
            sys.exit(f"unknown pack: {n}. See: check.py packs list")
        p = avail[n]
        if re.search(rf"^{re.escape(n)}\.\d{{2}}:", text, re.M):
            print(f"pack {n} is already in the checklist")
            continue
        text += f"\n# --- pack {n}: {p['when']}\n"
        for iid, q in p["items"].items():
            text += f'{iid}: "?"   # {q}\n'
        print(f"added: {n} ({len(p['items'])} items)")
    f.write_text(text, encoding="utf-8")


def cmd_init(a):
    d = Path(a.dir)
    if (d / "spec.yaml").exists():
        sys.exit(f"{d}/spec.yaml already exists")
    (d / "domains").mkdir(parents=True, exist_ok=True)
    (d / "spec.yaml").write_text(template("spec.yaml").replace("{{size}}", a.size), encoding="utf-8")
    (d / "checklist.yaml").write_text(
        '# Answers: "yes ID[, ID]" (cite rule ORD-R01, NF01, A01 or D01) | "na: reason" | "?" (pending)\n',
        encoding="utf-8")
    add_packs(d, ["base"])
    rel = lambda p: os.path.relpath(p, Path.cwd()).replace("\\", "/")
    snip = template("AGENTS.snippet.md").replace("{{skill}}", rel(SKILL)) \
        .replace("{{script}}", rel(Path(__file__).resolve()))
    ag = Path("AGENTS.md")
    cur = ag.read_text(encoding="utf-8") if ag.exists() else ""
    if "vy-spec protocol" not in cur:
        ag.write_text((cur.rstrip() + "\n\n" if cur else "") + snip, encoding="utf-8")
        print("protocol added to AGENTS.md")
        print("if you use Gemini/Antigravity/another agent: create GEMINI.md (or the agent's file) with "
              "'Follow the vy-spec protocol in AGENTS.md.'")
    print(f"created {d}/ (size {a.size}). Next: packs list, packs add <...>, domain <name> <PREF>")


def cmd_domain(a):
    d = Path(a.dir)
    if not re.fullmatch(r"[a-z][a-z0-9-]*", a.name):
        sys.exit("name: lowercase letters, digits and hyphens")
    if not re.fullmatch(r"[A-Z]{2,6}", a.prefix):
        sys.exit("prefix: 2-6 uppercase letters")
    f = d / "domains" / f"{a.name}.yaml"
    if f.exists():
        sys.exit(f"{f} already exists")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(template("domain.yaml").replace("{{name}}", a.name).replace("{{PREFIX}}", a.prefix),
                 encoding="utf-8")
    sp = d / "spec.yaml"
    txt = sp.read_text(encoding="utf-8")
    m = re.search(r"^domains:\s*\[(.*?)\]", txt, re.M)
    if m:
        cur = [x.strip() for x in m.group(1).split(",") if x.strip()]
        if a.name not in cur:
            cur.append(a.name)
        txt = txt[:m.start()] + f"domains: [{', '.join(cur)}]" + txt[m.end():]
        sp.write_text(txt, encoding="utf-8")
    else:
        print(f"add '{a.name}' to domains: in spec.yaml")
    print(f"created {f}")


def cmd_packs(a):
    d = Path(a.dir)
    if a.action == "add":
        if not a.names:
            sys.exit("specify the packs: packs add auth lgpd")
        return add_packs(d, a.names)
    if a.action == "new":
        if len(a.names) != 1 or not re.fullmatch(r"[a-z][a-z0-9-]*", a.names[0]):
            sys.exit("usage: packs new <name> (lowercase letters, digits and hyphens)")
        f = d / "packs" / f"{a.names[0]}.yaml"
        if f.exists():
            sys.exit(f"{f} already exists")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(template("pack.yaml").replace("{{name}}", a.names[0]), encoding="utf-8")
        return print(f"created {f} (project pack; same name as a skill pack replaces it)")
    ck = d / "checklist.yaml"
    ctext = ck.read_text(encoding="utf-8") if ck.exists() else ""
    for n, p in packs_available(d).items():
        st = "in checklist" if re.search(rf"^{re.escape(n)}\.\d{{2}}:", ctext, re.M) else "-"
        origin = " [project]" if p["origin"] == "project" else ""
        print(f"{n:13} [{''.join(p['required_for'])}] {p['when']}{origin}  ({st})")


def cmd_plan(a):
    d = Path(a.dir)
    for name in ("plan.yaml", "tasks.yaml"):
        f = d / name
        if f.exists():
            print(f"{f} already exists")
        else:
            f.write_text(template(name), encoding="utf-8")
            print(f"created {f}")


def cmd_feature(a):
    d = Path(a.dir)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.name):
        sys.exit("name: lowercase letters, digits and hyphens")
    fd = d / "features"
    fd.mkdir(parents=True, exist_ok=True)
    nums = [int(f.name[:3]) for f in fd.glob("*.yaml") if f.name[:3].isdigit()]
    stem = f"{(max(nums) if nums else 0) + 1:03d}-{a.name}"
    f = fd / f"{stem}.yaml"
    f.write_text(template("feature.yaml").replace("{{feature}}", stem), encoding="utf-8")
    print(f"created {f}. Edit the domains first, then list the rule IDs in adds/changes/removes")


# ---------- report ----------
def cmd_report(a):
    d = Path(a.dir)
    E, W, st = run_check(d)
    spec = yaml.safe_load((d / "spec.yaml").read_text(encoding="utf-8"))
    L = [f"# Spec (generated; do not edit)\n", f"**{spec.get('vision')}**  (size {spec.get('size')})\n"]
    L.append("**Users:** " + "; ".join(f"{k}: {v}" for k, v in (spec.get("users") or {}).items()))
    def _item(i):
        return "; ".join(f"{k}: {v}" for k, v in i.items()) if isinstance(i, dict) else str(i)
    L.append("\n**Scope:** " + "; ".join(_item(i) for i in (spec.get("scope") or [])))
    L.append("\n**Out of scope:** " + "; ".join(_item(i) for i in (spec.get("out_of_scope") or [])))
    ucs = {}
    for name in spec.get("domains") or []:
        f = d / "domains" / f"{name}.yaml"
        if not f.exists():
            continue
        dom = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        L.append(f"\n## {name} ({dom.get('prefix')}) - {dom.get('summary')}")
        for en, c in (dom.get("entities") or {}).items():
            L.append(f"- **{en}**: {', '.join(map(str, c))}")
        if isinstance(dom.get("states"), dict):
            for en, fl in dom["states"].items():
                L.append(f"- States {en}: {fl}")
        for rid, t in (dom.get("rules") or {}).items():
            L.append(f"- `{rid}` {t}")
        if isinstance(dom.get("use_cases"), dict):
            L.append("\n**Stories:**")
            for k, v in sorted(dom["use_cases"].items(), key=lambda kv: str((kv[1] or {}).get("priority"))):
                if not isinstance(v, dict):
                    continue
                ucs[k] = v
                L.append(f"- `{k}` [{v.get('priority')}] {v.get('story')} ({', '.join(v.get('rules') or [])})")
                L += [f"  - {x}" for x in v.get("acceptance") or []]
    if spec.get("non_functional"):
        L.append("\n## Non-functional")
        L += [f"- `{k}` {v}" for k, v in spec["non_functional"].items()]
    if spec.get("assumptions"):
        L.append("\n## Assumptions (assumed, not confirmed)")
        L += [f"- `{k}` {v}" for k, v in spec["assumptions"].items()]
    cs = spec.get("constraints")
    if isinstance(cs, dict) and cs:
        L.append("\n## Constraints")
        L += [f"- **{k}**: {v}" for k, v in cs.items()]
    elif is_str(cs):
        L.append(f"\n## Constraints\n- {cs}")
    pf = d / "plan.yaml"
    if pf.exists():
        p = yaml.safe_load(pf.read_text(encoding="utf-8")) or {}
        L.append("\n## Technical plan")
        L += [f"- **{k}**: {v}" for k, v in (p.get("stack") or {}).items()]
        for k, v in (p.get("decisions") or {}).items():
            if isinstance(v, dict):
                L.append(f"- `{k}` {v.get('decision')}")
                L += [f"  - {dk}: {v[dk]}" for dk in DEC_KEYS[1:] if v.get(dk)]
            else:
                L.append(f"- `{k}` {v}")
        dm = p.get("data_model")
        if isinstance(dm, dict):
            L.append("\n## Data model")
            for en, v in dm.items():
                flds = v.get("fields") if isinstance(v, dict) else v
                L.append(f"- **{en}**: {', '.join(map(str, flds or []))}")
                for rel in (v.get("relations") or []) if isinstance(v, dict) else []:
                    L.append(f"  - {rel.get('via') or en} -> {rel.get('to')} ({rel.get('kind')})")
        if isinstance(p.get("contracts"), dict):
            L.append("\n## Contracts")
            for k, v in p["contracts"].items():
                if isinstance(v, dict):
                    cons = v.get("consumers")
                    cons = cons if isinstance(cons, list) else [cons] if cons else []
                    flow = " -> ".join([str(v.get("producer") or "?")] + [str(c) for c in cons])
                    L.append(f"- Contract `{k}` [{v.get('kind')}] {flow} "
                             f"({', '.join(map(str, v.get('rules') or []))})")
                    for extra in ("idempotency", "on_failure"):
                        if v.get(extra):
                            L.append(f"  - {extra}: {v[extra]}")
                else:
                    L.append(f"- Contract `{k}`: {v}")
    tf = d / "tasks.yaml"
    if tf.exists():
        tasks = {str(k): v for k, v in (yaml.safe_load(tf.read_text(encoding="utf-8")) or {}).items()
                 if isinstance(v, dict)}
        order, _ = topo_order(tasks)
        L.append("\n## Tasks (dependency order; MVP = P1)")
        for tid in order:
            v = tasks[tid]
            pr = (ucs.get(v.get("story")) or {}).get("priority", "-")
            mvp = " **MVP**" if pr == "P1" else ""
            dep = f" after {', '.join(v['depends_on'])}" if v.get("depends_on") else ""
            par = " [parallel]" if v.get("parallel") else ""
            L.append(f"- [{'x' if v.get('status') == 'done' else ' '}] `{tid}` {v.get('title')} "
                     f"({v.get('story') or 'setup'}, {pr}){mvp}{par}{dep}")
    feats = load_features(d)
    if feats:
        L.append("\n## Changelog (features)")
        for f, ft in feats:
            parts = [f"{k}: {', '.join(ft.get(k))}" for k in ("adds", "changes", "removes") if ft.get(k)]
            L.append(f"- `{f.stem}` [{ft.get('status')}] {ft.get('summary')} ({'; '.join(parts)})")
    L.append(f"\n---\nGate status: {'OK' if not E else f'{len(E)} open problem(s)'}")
    (d / "SPEC.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"generated {d}/SPEC.md")


# ---------- trace ----------
IGNORE = {".git", "node_modules", "spec", ".venv", "venv", "__pycache__", "dist", "build",
          ".next", "target", ".idea", ".vscode", "coverage"}
TEST_DIRS = {"test", "tests", "__tests__", "e2e", "spec_tests"}
TEST_NAME = re.compile(r"(^test_|_test\.|\.test\.|\.spec\.|_spec\.|Tests?\.(java|cs|kt)$)")


def is_test(p):
    return bool(TEST_DIRS & set(p.parts)) or bool(TEST_NAME.search(p.name))


def scan_refs(d, rules, prefixes, removed, src=None):
    skip = {d.resolve(), SKILL}
    code, tests, orphans = defaultdict(set), defaultdict(set), defaultdict(set)
    for root in src or ["."]:
        for dp, dns, fns in os.walk(root):
            dns[:] = [x for x in dns if x not in IGNORE and (Path(dp) / x).resolve() not in skip]
            for fn in fns:
                p = Path(dp) / fn
                try:
                    if p.stat().st_size > 1_000_000:
                        continue
                    raw = p.read_bytes()
                except OSError:
                    continue
                if b"\0" in raw[:1024]:
                    continue
                for rid in {f"{p_}-{n}" for p_, n in CODE_REF_RE.findall(raw.decode("utf-8", "ignore"))}:
                    if rid in rules:
                        (tests if is_test(p) else code)[rid].add(str(p))
                    elif rid.split("-")[0] in prefixes or rid in removed:
                        orphans[rid].add(str(p))
    return code, tests, orphans


def append_gap_tasks(d, gaps, ucs):
    f = d / "tasks.yaml"
    tasks = (safe_load(f, []) or {}) if f.exists() else {}
    open_rules = {r for v in tasks.values() if isinstance(v, dict) and v.get("status", "todo") != "done"
                  for r in (v.get("rules") or [])}
    story_of = {}
    for k, v in sorted(ucs.items()):
        for r in v.get("rules") or []:
            story_of.setdefault(r, k)
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    added = []
    for rid, miss in gaps:
        if rid in open_rules:
            continue
        tid = next_task_id(tasks)
        tasks[tid] = {}
        item = {"title": f"Converge {rid}: {' and '.join(miss)}", "rules": [rid], "status": "todo"}
        if rid in story_of:
            item["story"] = story_of[rid]
        body = ", ".join(f"{k}: {json.dumps(v)}" for k, v in item.items())
        text += f"{tid}: {{{body}}}\n"
        added.append(tid)
    if added:
        f.write_text(text, encoding="utf-8")
        print(f"tasks.yaml: added {', '.join(added)}")
    else:
        print("tasks.yaml: no new tasks (gaps already covered by open tasks)")


def cmd_trace(a):
    d = Path(a.dir)
    spec = safe_load(d / "spec.yaml", []) if (d / "spec.yaml").exists() else None
    if not spec:
        sys.exit("spec/spec.yaml missing or invalid")
    rules, ucs, prefixes = load_domains(d, spec)
    removed = {r: f.stem for f, ft in load_features(d) for r in (ft.get("removes") or [])}
    code, tests, orphans = scan_refs(d, rules, prefixes, removed, a.src)
    gaps = []
    print(f"{len(rules)} rules in the spec")
    for rid in sorted(rules):
        miss = []
        if rid not in code:
            miss.append("no code")
        if rid not in tests:
            miss.append("no test")
        if miss:
            gaps.append((rid, miss))
            print(f"  {rid:10} {' | '.join(miss)}   ({rules[rid]})")
    for rid, fs in sorted(orphans.items()):
        why = f"removed in {removed[rid]}" if rid in removed else "not in the spec"
        print(f"  {rid:10} orphan: cited in code but {why} ({sorted(fs)[0]})")
    total = len(gaps) + len(orphans)
    if total == 0:
        print("full coverage: every rule has code and a test")
    else:
        print(f"{total} gap(s)")
    if a.to_tasks and gaps:
        append_gap_tasks(d, gaps, ucs)
    if total and a.strict:
        sys.exit(1)


# ---------- next / done / finish ----------
def load_impl(d):
    spec = safe_load(d / "spec.yaml", []) if (d / "spec.yaml").exists() else None
    if not spec:
        sys.exit("spec/spec.yaml missing or invalid")
    rules, ucs, prefixes = load_domains(d, spec)
    for name in spec.get("domains") or []:
        f = d / "domains" / f"{name}.yaml"
        dom = (safe_load(f, []) or {}) if f.exists() else {}
        rules.update({str(k): str(v) for k, v in (dom.get("rules") or {}).items()})
    plan = (safe_load(d / "plan.yaml", []) or {}) if (d / "plan.yaml").exists() else {}
    decisions = plan.get("decisions") if isinstance(plan.get("decisions"), dict) else {}
    tasks = (safe_load(d / "tasks.yaml", []) or {}) if (d / "tasks.yaml").exists() else {}
    tasks = {str(k): v for k, v in tasks.items() if isinstance(v, dict)}
    removed = {r: f.stem for f, ft in load_features(d) for r in (ft.get("removes") or [])}
    return rules, ucs, prefixes, decisions, tasks, removed


def gate_or_exit(d):
    E, _, _ = run_check(d, plan=True)
    if E:
        print(f"BLOCKED: the spec does not pass check --plan ({len(E)} problem(s)):")
        for e in E[:MAX_SHOWN]:
            print(f" - {e}")
        sys.exit(1)


def status(t):
    return t.get("status", "todo")


def priority_rank(t, ucs):
    s = t.get("story")
    return PRIORITIES.index(ucs[s]["priority"]) + 1 if s in ucs and ucs[s].get("priority") in PRIORITIES else 0


def pick_next(tasks, ucs):
    order, _ = topo_order(tasks)
    doing = [t for t in order if status(tasks[t]) == "doing"]
    if doing:
        return doing[0]
    ready = [t for t in order if status(tasks[t]) == "todo"
             and all(status(tasks.get(x, {})) == "done" for x in tasks[t].get("depends_on") or [])]
    return min(ready, key=lambda t: (priority_rank(tasks[t], ucs), order.index(t))) if ready else None


def set_status(d, tid, new):
    f = d / "tasks.yaml"
    lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
    head = re.compile(rf"^{re.escape(tid)}\s*:")
    i = next((n for n, ln in enumerate(lines) if head.match(ln)), None)
    if i is not None and lines[i].rstrip().endswith("}"):
        ln = lines[i]
        if re.search(r"\bstatus\s*:", ln):
            ln = re.sub(r"\bstatus\s*:\s*\"?\w*\"?", f"status: {new}", ln, count=1)
        else:
            ln = re.sub(r"\}\s*$", f", status: {new}}}\n", ln.rstrip("\n"))
        lines[i] = ln
    elif i is not None:
        j = i + 1
        while j < len(lines) and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
            if re.match(r"^\s+status\s*:", lines[j]):
                lines[j] = re.sub(r"status\s*:.*", f"status: {new}", lines[j])
                break
            j += 1
        else:
            indent = re.match(r"^(\s+)", lines[i + 1]).group(1) if i + 1 < len(lines) and lines[i + 1].startswith(" ") else "  "
            lines.insert(i + 1, f"{indent}status: {new}\n")
    text = "".join(lines)
    data = yaml.safe_load(text) if i is not None else None
    if not (isinstance(data, dict) and isinstance(data.get(tid), dict) and data[tid].get("status") == new):
        data = safe_load(f, []) or {}
        data[tid]["status"] = new
        text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=200)
    f.write_text(text, encoding="utf-8")


def print_task(tid, t, rules, ucs, decisions, tasks):
    print(f"{tid} {t.get('title', '')}  [{status(t)}]")
    s = t.get("story")
    if s in ucs:
        u = ucs[s]
        print(f"story: {s} [{u.get('priority')}] {u.get('story', '')}" + ("  (MVP)" if u.get("priority") == "P1" else ""))
        for ac in u.get("acceptance") or []:
            print(f"  - {ac}")
    if t.get("rules"):
        print("rules:")
        for r in t["rules"]:
            print(f"  {r} {rules.get(r, '?')}")
    if t.get("decisions"):
        print("decisions:")
        for x in t["decisions"]:
            print(f"  {x} {decisions.get(x, '?')}")
    if t.get("files"):
        print(f"files: {', '.join(map(str, t['files']))}")
    if t.get("depends_on"):
        print("depends on: " + ", ".join(f"{x} ({status(tasks.get(x, {}))})" for x in t["depends_on"]))


def cmd_next(a):
    d = Path(a.dir)
    gate_or_exit(d)
    rules, ucs, _, decisions, tasks, _ = load_impl(d)
    if not tasks:
        sys.exit("tasks.yaml has no tasks. Run: check.py plan")
    tid = pick_next(tasks, ucs)
    if tid is None:
        left = [t for t in tasks if status(tasks[t]) != "done"]
        if not left:
            print("all tasks done. Run: check.py finish")
            return
        sys.exit(f"no ready task; waiting on dependencies: {', '.join(left)}")
    if a.start and status(tasks[tid]) == "todo":
        set_status(d, tid, "doing")
        tasks[tid]["status"] = "doing"
    print_task(tid, tasks[tid], rules, ucs, decisions, tasks)
    print(f"then: implement it, cite the rule IDs in code and test names, run: check.py done {tid}")


def cmd_done(a):
    d = Path(a.dir)
    rules, ucs, prefixes, _, tasks, removed = load_impl(d)
    tid = a.task
    if tid not in tasks:
        sys.exit(f"unknown task '{tid}'")
    t = tasks[tid]
    if status(t) == "done":
        print(f"{tid} is already done")
        return
    E = [f"depends on {x}, which is not done" for x in t.get("depends_on") or []
         if status(tasks.get(x, {})) != "done"]
    if t.get("rules"):
        code, tests, _ = scan_refs(d, rules, prefixes, removed, a.src)
        for r in t["rules"]:
            miss = [m for m, ok in (("no code", r in code), ("no test", r in tests)) if not ok]
            if miss:
                E.append(f"{r}: {' | '.join(miss)} (cite the ID in the code and in the test name)")
    if E:
        print(f"NOT DONE: {tid} has {len(E)} problem(s):")
        for e in E:
            print(f" - {e}")
        sys.exit(1)
    set_status(d, tid, "done")
    tasks[tid]["status"] = "done"
    nxt = pick_next(tasks, ucs)
    print(f"{tid} done." + (f" Next: {nxt} {tasks[nxt].get('title', '')}" if nxt
                            else " All tasks done. Run: check.py finish" if all(status(v) == "done" for v in tasks.values())
                            else ""))
    if (d.parent / "LOGWORK.md").exists():
        st = t.get("story")
        if st and all(status(v) == "done" for v in tasks.values() if isinstance(v, dict) and v.get("story") == st):
            print(f"LOGWORK.md: story {st} complete — log the group entry (tasks, decisions, deviations)")
        else:
            print("LOGWORK.md: log durable findings if any (deviations, spec fixes)")


def cmd_finish(a):
    d = Path(a.dir)
    E, W, _ = run_check(d, plan=True)
    E = [f"check --plan: {e}" for e in E]
    if (d / "spec.yaml").exists() and safe_load(d / "spec.yaml", []):
        rules, ucs, prefixes, _, tasks, removed = load_impl(d)
        E += [f"task {k} is {status(v)}, not done" for k, v in tasks.items() if status(v) != "done"]
        code, tests, orphans = scan_refs(d, rules, prefixes, removed, a.src)
        for r in sorted(rules):
            miss = [m for m, ok in (("no code", r in code), ("no test", r in tests)) if not ok]
            if miss:
                E.append(f"trace: {r} {' | '.join(miss)}")
        E += [f"trace: {r} orphan, cited in {sorted(fs)[0]}" for r, fs in sorted(orphans.items())]
        for f, ft in load_features(d):
            ts = ft.get("tasks") or []
            if ft.get("status") != "done" and ts and all(status(tasks.get(x, {})) == "done" for x in ts):
                W.append(f"features/{f.name}: every task is done; set status: done")
    for w in W:
        print(f"warning: {w}")
    if E:
        print(f"NOT FINISHED: {len(E)} problem(s).")
        for e in E[:MAX_SHOWN]:
            print(f" - {e}")
        if len(E) > MAX_SHOWN:
            print(f" ... +{len(E) - MAX_SHOWN}")
        sys.exit(1)
    print(f"FINISHED: {len(tasks)} tasks done, {len(rules)} rules with code and tests. Run: check.py report")
    if (d.parent / "LOGWORK.md").exists():
        print("LOGWORK.md: record the final entry (tasks done, deviations, leftovers); update HANDOFF.md if present")


def cmd_export(a):
    d = Path(a.dir)
    spec = yaml.safe_load((d / "spec.yaml").read_text(encoding="utf-8")) or {}
    doms = {}
    for name in spec.get("domains") or []:
        f = d / "domains" / f"{name}.yaml"
        if f.exists():
            doms[name] = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    pf = d / "plan.yaml"
    p = yaml.safe_load(pf.read_text(encoding="utf-8")) or {} if pf.exists() else {}
    ent_dom = {str(en): dn for dn, dom in doms.items() for en in (dom.get("entities") or {})}
    entities = []
    for en, v in ((p.get("data_model") or {}).items() if isinstance(p.get("data_model"), dict) else []):
        rels, flds = [], v
        if isinstance(v, dict):
            rels, flds = v.get("relations") or [], v.get("fields") or []
        entities.append({"name": str(en), "domain": ent_dom.get(str(en)),
                         "fields": [str(x) for x in flds],
                         "relations": [{"to": str(r.get("to")), "kind": r.get("kind"), "via": r.get("via")}
                                       for r in rels if isinstance(r, dict)]})
    states = []
    for dn, dom in doms.items():
        st = dom.get("states")
        if not isinstance(st, dict):
            continue
        for en, flow in st.items():
            edges = []
            for chain in str(flow).split("|"):
                seq = [s.strip() for s in chain.split("->") if s.strip()]
                edges += [[a, b] for a, b in zip(seq, seq[1:])]
            states.append({"entity": str(en), "domain": dn, "edges": edges})
    contracts = []
    ct = p.get("contracts")
    for k, v in (ct.items() if isinstance(ct, dict) else []):
        if isinstance(v, dict):
            contracts.append({"name": str(k), "kind": v.get("kind"), "producer": v.get("producer"),
                              "consumers": v.get("consumers") or [], "rules": v.get("rules") or [],
                              "idempotency": v.get("idempotency"), "on_failure": v.get("on_failure")})
        else:
            contracts.append({"name": str(k), "kind": "http", "rules": RULE_RE.findall(str(v))})
    tasks = []
    tf = d / "tasks.yaml"
    if tf.exists():
        for tid, v in (yaml.safe_load(tf.read_text(encoding="utf-8")) or {}).items():
            if isinstance(v, dict):
                tasks.append({"id": str(tid), "title": v.get("title"), "story": v.get("story"),
                              "rules": v.get("rules") or [], "depends_on": v.get("depends_on") or [],
                              "status": v.get("status", "todo")})
    print(json.dumps({"spec_version": spec.get("spec_version") or 1, "size": spec.get("size"),
                      "domains": spec.get("domains") or [], "external": p.get("external") or [],
                      "entities": entities, "states": states, "contracts": contracts, "tasks": tasks},
                     indent=2, ensure_ascii=False))


def cmd_status(a):
    d = Path(a.dir)

    def step(msg, nxt):
        print(msg)
        print(f"next: /vy-spec {nxt}")

    if not (d / "spec.yaml").exists():
        return step(f"no {d}/spec.yaml.", "new <description> (new app) | adopt (existing code)")
    E, _, st = run_check(d)
    if E:
        return step(f"spec: {len(E)} problem(s) in check (first: {E[0]}).", "check")
    print(f"spec: OK, {st['domains']} domains, {st['rules']} rules.")
    if not (d / "plan.yaml").exists() or not (d / "tasks.yaml").exists():
        return step("plan: missing.", "plan")
    E, _, _ = run_check(d, plan=True)
    if E:
        return step(f"plan: {len(E)} problem(s) in check --plan (first: {E[0]}).", "plan")
    _, ucs, _, _, tasks, _ = load_impl(d)
    done = sum(status(t) == "done" for t in tasks.values())
    print(f"tasks: {done}/{len(tasks)} done.")
    if done < len(tasks):
        tid = pick_next(tasks, ucs)
        return step(f"next task: {tid} {tasks[tid].get('title', '')}" if tid else "no ready task.", "implement")
    step("every task is done.", "finish")


def main():
    ap = argparse.ArgumentParser(prog="check.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="spec", help="spec folder (default: spec)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dir", default=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", parents=[common])
    i.add_argument("size", choices=list(SIZES))
    dm = sub.add_parser("domain", parents=[common])
    dm.add_argument("name")
    dm.add_argument("prefix")
    pk = sub.add_parser("packs", parents=[common])
    pk.add_argument("action", choices=["list", "add", "new"])
    pk.add_argument("names", nargs="*")
    sub.add_parser("plan", parents=[common])
    ft = sub.add_parser("feature", parents=[common])
    ft.add_argument("name")
    c = sub.add_parser("check", parents=[common])
    c.add_argument("--plan", action="store_true",
                   help="requires plan.yaml and tasks.yaml covering every rule and story")
    sub.add_parser("report", parents=[common])
    t = sub.add_parser("trace", parents=[common])
    t.add_argument("--src", nargs="*")
    t.add_argument("--strict", action="store_true")
    t.add_argument("--to-tasks", action="store_true", help="append a task to tasks.yaml for each gap")
    nx = sub.add_parser("next", parents=[common])
    nx.add_argument("--start", action="store_true", help="mark the task as doing")
    dn = sub.add_parser("done", parents=[common])
    dn.add_argument("task")
    dn.add_argument("--src", nargs="*")
    fi = sub.add_parser("finish", parents=[common])
    fi.add_argument("--src", nargs="*")
    sub.add_parser("status", parents=[common])
    sub.add_parser("export", parents=[common])
    a = ap.parse_args()
    {"init": cmd_init, "domain": cmd_domain, "packs": cmd_packs, "plan": cmd_plan,
     "feature": cmd_feature, "check": cmd_check, "report": cmd_report, "trace": cmd_trace,
     "next": cmd_next, "done": cmd_done, "finish": cmd_finish, "status": cmd_status,
     "export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    main()
