package main

import (
	_ "embed"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

//go:embed assets/viewer.html
var viewerHTML string

const jsonMarker = "/*__SPEC_JSON__*/"

func renderViewer(dir string) (string, error) {
	ex, err := LoadSpec(dir)
	if err != nil {
		return "", err
	}
	data, err := json.Marshal(ex)
	if err != nil {
		return "", err
	}
	// escape for safe embedding inside a <script> block
	safe := strings.ReplaceAll(string(data), "</", "<\\/")
	return strings.Replace(viewerHTML, jsonMarker, "window.__SPEC__ = "+safe+";", 1), nil
}

func cmdView(dir, out string) error {
	html, err := renderViewer(dir)
	if err != nil {
		return err
	}
	if out == "" {
		out = filepath.Join(dir, "viewer.html")
	}
	if err := os.WriteFile(out, []byte(html), 0o644); err != nil {
		return err
	}
	fmt.Println("wrote", out)
	return nil
}

func cmdServe(dir, addr string) error {
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		html, err := renderViewer(dir)
		if err != nil {
			http.Error(w, err.Error(), http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprint(w, html)
	})
	fmt.Printf("serving %s on http://localhost%s\n", dir, addr)
	return http.ListenAndServe(addr, nil)
}

func cmdExport(dir string) error {
	ex, err := LoadSpec(dir)
	if err != nil {
		return err
	}
	data, err := json.MarshalIndent(ex, "", "  ")
	if err != nil {
		return err
	}
	fmt.Println(string(data))
	return nil
}

func sortByName(v []Entity) { sort.Slice(v, func(i, j int) bool { return v[i].Name < v[j].Name }) }
func sortContracts(v []Contract) {
	sort.Slice(v, func(i, j int) bool { return v[i].Name < v[j].Name })
}
func sortTasks(v []Task) { sort.Slice(v, func(i, j int) bool { return v[i].ID < v[j].ID }) }
