package main

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"gopkg.in/yaml.v3"
)

type Entity struct {
	Name      string     `json:"name"`
	Domain    string     `json:"domain"`
	Fields    []string   `json:"fields"`
	Relations []Relation `json:"relations"`
}

type Relation struct {
	To   string `json:"to"`
	Kind string `json:"kind"`
	Via  string `json:"via,omitempty"`
}

type State struct {
	Entity string      `json:"entity"`
	Domain string      `json:"domain"`
	Edges  [][2]string `json:"edges"`
}

type Contract struct {
	Name        string   `json:"name"`
	Kind        string   `json:"kind"`
	Producer    string   `json:"producer,omitempty"`
	Consumers   []string `json:"consumers,omitempty"`
	Rules       []string `json:"rules,omitempty"`
	Idempotency string   `json:"idempotency,omitempty"`
	OnFailure   string   `json:"on_failure,omitempty"`
}

type Task struct {
	ID        string   `json:"id"`
	Title     string   `json:"title"`
	Story     string   `json:"story,omitempty"`
	Rules     []string `json:"rules,omitempty"`
	DependsOn []string `json:"depends_on,omitempty"`
	Status    string   `json:"status"`
}

// Export is the normalized view of a spec/ folder — the payload the viewer
// (or any diagram generator) consumes. Mirrors `check.py export` plus the
// fields the UI needs (rules, stories, decisions, checklist).
type Export struct {
	SpecVersion   int                    `json:"spec_version"`
	Size          string                 `json:"size"`
	Vision        string                 `json:"vision"`
	Users         interface{}            `json:"users"`
	Scope         interface{}            `json:"scope"`
	OutOfScope    interface{}            `json:"out_of_scope"`
	NonFunctional interface{}            `json:"non_functional"`
	Constraints   interface{}            `json:"constraints"`
	Assumptions   interface{}            `json:"assumptions"`
	Domains       []string               `json:"domains"`
	Prefixes      map[string]string      `json:"prefixes"`
	External      []string               `json:"external"`
	Stack         map[string]interface{} `json:"stack"`
	Decisions     map[string]interface{} `json:"decisions"`
	Rules         map[string]string      `json:"rules"`
	UseCases      map[string]interface{} `json:"use_cases"`
	Checklist     map[string]interface{} `json:"checklist"`
	Entities      []Entity               `json:"entities"`
	States        []State                `json:"states"`
	Contracts     []Contract             `json:"contracts"`
	Tasks         []Task                 `json:"tasks"`
}

var ruleIDRe = regexp.MustCompile(`\b[A-Z]{2,6}-R\d{2,3}\b`)

func loadYAML(path string) (map[string]interface{}, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var m map[string]interface{}
	if err := yaml.Unmarshal(b, &m); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	if m == nil {
		m = map[string]interface{}{}
	}
	return m, nil
}

func strs(v interface{}) []string {
	l, ok := v.([]interface{})
	if !ok {
		return nil
	}
	out := make([]string, 0, len(l))
	for _, x := range l {
		out = append(out, fmt.Sprint(x))
	}
	return out
}

func str(v interface{}) string {
	if v == nil {
		return ""
	}
	return fmt.Sprint(v)
}

func intOf(v interface{}) int {
	switch n := v.(type) {
	case int:
		return n
	case int64:
		return int(n)
	case float64:
		return int(n)
	}
	return 0
}

func parseStates(flow string) [][2]string {
	var edges [][2]string
	for _, chain := range strings.Split(flow, "|") {
		var seq []string
		for _, s := range strings.Split(chain, "->") {
			if s = strings.TrimSpace(s); s != "" {
				seq = append(seq, s)
			}
		}
		for i := 0; i+1 < len(seq); i++ {
			edges = append(edges, [2]string{seq[i], seq[i+1]})
		}
	}
	return edges
}

// LoadSpec reads spec/ and returns the normalized model.
func LoadSpec(dir string) (*Export, error) {
	spec, err := loadYAML(filepath.Join(dir, "spec.yaml"))
	if err != nil {
		return nil, err
	}
	ex := &Export{
		SpecVersion:   intOf(spec["spec_version"]),
		Size:          str(spec["size"]),
		Vision:        str(spec["vision"]),
		Users:         spec["users"],
		Scope:         spec["scope"],
		OutOfScope:    spec["out_of_scope"],
		NonFunctional: spec["non_functional"],
		Constraints:   spec["constraints"],
		Assumptions:   spec["assumptions"],
		Domains:       nn(strs(spec["domains"])),
		External:      []string{},
		Entities:      []Entity{},
		States:        []State{},
		Contracts:     []Contract{},
		Tasks:         []Task{},
		Rules:         map[string]string{},
		UseCases:      map[string]interface{}{},
		Prefixes:      map[string]string{},
	}
	if ex.SpecVersion == 0 {
		ex.SpecVersion = 1
	}

	doms := map[string]map[string]interface{}{}
	entDom := map[string]string{}
	entFields := map[string][]string{}
	for _, name := range ex.Domains {
		dom, err := loadYAML(filepath.Join(dir, "domains", name+".yaml"))
		if err != nil {
			continue
		}
		doms[name] = dom
		ex.Prefixes[name] = str(dom["prefix"])
		if ents, ok := dom["entities"].(map[string]interface{}); ok {
			for en, fields := range ents {
				entDom[en] = name
				entFields[en] = strs(fields)
			}
		}
		for rid, txt := range asMap(dom["rules"]) {
			ex.Rules[rid] = str(txt)
		}
		for uc, v := range asMapI(dom["use_cases"]) {
			ex.UseCases[uc] = v
		}
		if st, ok := dom["states"].(map[string]interface{}); ok {
			for en, flow := range st {
				ex.States = append(ex.States, State{
					Entity: en, Domain: name, Edges: parseStates(str(flow))})
				if ex.States[len(ex.States)-1].Edges == nil {
					ex.States[len(ex.States)-1].Edges = [][2]string{}
				}
			}
		}
	}

	plan := map[string]interface{}{}
	if p, err := loadYAML(filepath.Join(dir, "plan.yaml")); err == nil {
		plan = p
	}
	ex.Stack = asMapI(plan["stack"])
	ex.Decisions = asMapI(plan["decisions"])
	ex.External = nn(strs(plan["external"]))

	if dm, ok := plan["data_model"].(map[string]interface{}); ok {
		for en, v := range dm {
			e := Entity{Name: en, Domain: entDom[en], Fields: []string{}, Relations: []Relation{}}
			delete(entFields, en)
			fields, rels := v, interface{}(nil)
			if d, ok := v.(map[string]interface{}); ok {
				fields, rels = d["fields"], d["relations"]
			}
			e.Fields = nn(strs(fields))
			for _, r := range asList(rels) {
				if rm, ok := r.(map[string]interface{}); ok {
					e.Relations = append(e.Relations, Relation{
						To: str(rm["to"]), Kind: str(rm["kind"]), Via: str(rm["via"])})
				}
			}
			ex.Entities = append(ex.Entities, e)
		}
	}
	// entities declared only in domains/ (no data_model yet) still show up
	for en, fields := range entFields {
		ex.Entities = append(ex.Entities, Entity{
			Name: en, Domain: entDom[en], Fields: nn(fields), Relations: []Relation{}})
	}
	sortByName(ex.Entities)

	if ct, ok := plan["contracts"].(map[string]interface{}); ok {
		for name, v := range ct {
			c := Contract{Name: name, Kind: "http", Consumers: []string{}, Rules: []string{}}
			if d, ok := v.(map[string]interface{}); ok {
				c.Kind = str(d["kind"])
				c.Producer = str(d["producer"])
				c.Consumers = nn(strs(d["consumers"]))
				c.Rules = nn(strs(d["rules"]))
				c.Idempotency = str(d["idempotency"])
				c.OnFailure = str(d["on_failure"])
			} else {
				c.Rules = ruleIDRe.FindAllString(str(v), -1)
			}
			ex.Contracts = append(ex.Contracts, c)
		}
		sortContracts(ex.Contracts)
	}

	if tasks, err := loadYAML(filepath.Join(dir, "tasks.yaml")); err == nil {
		for tid, v := range tasks {
			d, ok := v.(map[string]interface{})
			if !ok {
				continue
			}
			st := str(d["status"])
			if st == "" {
				st = "todo"
			}
			ex.Tasks = append(ex.Tasks, Task{
				ID: tid, Title: str(d["title"]), Story: str(d["story"]),
				Rules: nn(strs(d["rules"])), DependsOn: nn(strs(d["depends_on"])), Status: st})
		}
		sortTasks(ex.Tasks)
	}

	if cl, err := loadYAML(filepath.Join(dir, "checklist.yaml")); err == nil {
		ex.Checklist = asMapI(cl)
	}
	return ex, nil
}

func asMap(v interface{}) map[string]interface{} {
	m, _ := v.(map[string]interface{})
	out := map[string]interface{}{}
	for k, x := range m {
		out[fmt.Sprint(k)] = x
	}
	return out
}

func asMapI(v interface{}) map[string]interface{} { return asMap(v) }

func asList(v interface{}) []interface{} {
	l, _ := v.([]interface{})
	return l
}

func nn(v []string) []string {
	if v == nil {
		return []string{}
	}
	return v
}
