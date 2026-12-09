// vyspec: viewer for vy-spec projects.
//
// Usage:
//
//	vyspec view  <spec-dir> [--out file]   write a self-contained spec/viewer.html
//	vyspec serve <spec-dir> [--addr :8484] serve the viewer on localhost (re-reads YAML per request)
//	vyspec export <spec-dir>               print the normalized JSON to stdout
package main

import (
	"flag"
	"fmt"
	"os"
	"strings"
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: vyspec <view|serve|export> <spec-dir> [flags]")
		os.Exit(2)
	}
	cmd, args := os.Args[1], os.Args[2:]
	// flags may appear before or after the spec dir; values use --flag=value
	var pos, fargs []string
	for _, a := range args {
		if strings.HasPrefix(a, "-") {
			fargs = append(fargs, a)
		} else {
			pos = append(pos, a)
		}
	}
	one := func(fs *flag.FlagSet) string {
		fs.Parse(fargs)
		if len(pos) != 1 {
			fs.Usage()
			os.Exit(2)
		}
		return pos[0]
	}
	var err error
	switch cmd {
	case "view":
		fs := flag.NewFlagSet("view", flag.ExitOnError)
		out := fs.String("out", "", "output file (default <spec>/viewer.html)")
		err = cmdView(one(fs), *out)
	case "serve":
		fs := flag.NewFlagSet("serve", flag.ExitOnError)
		addr := fs.String("addr", ":8484", "listen address")
		err = cmdServe(one(fs), *addr)
	case "export":
		fs := flag.NewFlagSet("export", flag.ExitOnError)
		err = cmdExport(one(fs))
	default:
		fmt.Fprintf(os.Stderr, "unknown command %q (view|serve|export)\n", cmd)
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "vyspec:", err)
		os.Exit(1)
	}
}
