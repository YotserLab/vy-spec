#!/usr/bin/env sh
# Installs the vy-spec skill (this folder) into each tool's skills folder.
#   ./install.sh devin agy opencode claude    global: symlink, update with git pull
#   ./install.sh all                          global, every tool
#   ./install.sh devin --project              copy into ./.devin/skills (run from the project root)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
project=0
tools=""
for a in "$@"; do
  case "$a" in
    --project) project=1 ;;
    all) tools="$tools agy devin opencode claude" ;;
    agy|devin|opencode|claude) tools="$tools $a" ;;
    *) echo "unknown option: $a (use agy, devin, opencode, claude, all, --project)" >&2; exit 2 ;;
  esac
done
[ -n "$tools" ] || { sed -n '2,5p' "$0"; exit 2; }
for t in $tools; do
  if [ "$project" = 1 ]; then
    case "$t" in
      agy) dir=.agents/skills ;; devin) dir=.devin/skills ;;
      opencode) dir=.opencode/skills ;; claude) dir=.claude/skills ;;
    esac
  else
    case "$t" in
      agy) dir="$HOME/.gemini/config/skills" ;; devin) dir="${XDG_CONFIG_HOME:-$HOME/.config}/devin/skills" ;;
      opencode) dir="${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills" ;; claude) dir="$HOME/.claude/skills" ;;
    esac
  fi
  mkdir -p "$dir"
  rm -rf "${dir:?}/vy-spec"
  if [ "$project" = 1 ]; then
    mkdir "$dir/vy-spec"
    (cd "$here" && tar cf - --exclude=.git --exclude=tests --exclude=.pytest_cache --exclude=__pycache__ .) \
      | (cd "$dir/vy-spec" && tar xf -)
  else
    ln -s "$here" "$dir/vy-spec"
  fi
  echo "$t: $dir/vy-spec"
done
