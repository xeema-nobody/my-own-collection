#!/usr/bin/env bash
# Which web test files must the pre-commit hook run for the staged web files? (Step 20A, tests/system/test_hook_web_tests.py)
#   scripts/hook-web-tests.sh            reads the git index, prints test files (repo relative, one per line)
#   sourced: moc_type_only OLD NEW       exit 0 when OLD and NEW differ only in `type` / `interface` declarations and comments
#            moc_changed_types OLD NEW   names of the type declarations that were added, removed or changed
# Rule (unchanged for everything but the api layer):
#   staged test file                         -> itself
#   other staged file                        -> the tests importing it directly or through one of its direct importers (two levels:
#                                               the whole transitive closure pulled 332 tests for lib/colors.ts)
#   lib/api.ts or lib/api/*.ts, TYPE-ONLY diff -> only the tests that mention a changed type name (word match); `tsc` (always run by
#                                               the hook) covers the rest. ~59 files import lib/api, so a type edit used to run ~70 files.
#   lib/api/<domain>.ts, runtime diff        -> tests that mention an exported name of that file or an /api/<segment> it calls, plus lib/api.test.ts
# Any doubt (unterminated type declaration, new file) means "not type-only", i.e. the wider rule. tsc is never skipped.

# One line per code line: "R <trimmed line>" for runtime code, "T <Name><TAB><normalised declaration>" for a type / interface
# declaration (it ends at depth 0 on a line ending in `;` or `}`), comments and blank lines are dropped.
moc_web_sig() {
  awk '
    function delta(s,   o, c) { gsub(/"[^"]*"|\047[^\047]*\047|`[^`]*`/, "", s); o = gsub(/[{(\[]/, "", s); c = gsub(/[})\]]/, "", s); return o - c }
    { t = $0; gsub(/^[ \t]+|[ \t]+$/, "", t) }
    incomment { if (t ~ /\*\//) incomment = 0; next }
    !intype {
      if (t == "" || t ~ /^\/\//) next
      if (t ~ /^\/\*/) { if (t !~ /\*\//) incomment = 1; next }
      if (t ~ /^(export )?(declare )?(type|interface) [A-Za-z_]/) {
        name = t; sub(/^(export )?(declare )?(type|interface) /, "", name); sub(/[^A-Za-z0-9_].*$/, "", name)
        intype = 1; depth = 0; text = ""; first = 1
      } else { print "R " t; next }
    }
    {
      if (!first && depth <= 0 && t ~ /^(export|const|function|import|let|var|class|async|declare) /) {   # a new statement: the declaration had no end
        print "R !unterminated-type-declaration"; print "R " t; intype = 0; next
      }
      first = 0; text = text " " t; depth += delta(t)
      if (depth <= 0 && (t ~ /;$/ || t ~ /\}$/)) { gsub(/[ \t]+/, " ", text); print "T " name "\t" text; intype = 0 }
    }
    END { if (intype) print "R !unterminated-type-declaration" }
  ' "$1"
}

moc_type_only() {   # 0 = only types / comments differ
  local o n
  o="$(moc_web_sig "$1")"; n="$(moc_web_sig "$2")"
  case "$o$n" in *'R !unterminated'*) return 1 ;; esac
  [ "$(printf '%s\n' "$o" | grep '^R ' || true)" = "$(printf '%s\n' "$n" | grep '^R ' || true)" ]
}

moc_changed_types() {
  diff <(moc_web_sig "$1" | grep '^T ' | sort) <(moc_web_sig "$2" | grep '^T ' | sort) | grep -E '^[<>] T ' | awk -F'\t' '{ sub(/^[<>] T /, "", $1); print $1 }' | sort -u || true
}

_tests_mentioning() {   # _tests_mentioning <extended regex>: test files containing it
  [ -z "$1" ] || grep -rlwE "$1" web/src --include='*.test.ts' --include='*.test.tsx' || true
}

_importers() {   # _importers <alternation of module basenames>
  grep -rlE "from ['\"][^'\"]*/($1)(\.tsx?)?['\"]" web/src --include='*.ts' --include='*.tsx' || true
}

moc_select_web_tests() {   # stdin: staged web files; stdout: test files
  local f alt g tmp names old new segs
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' RETURN
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    case "$f" in
      *.test.ts|*.test.tsx) echo "$f"; continue ;;
    esac
    case "$f" in
      web/src/lib/api.ts|web/src/lib/api/*.ts)
        if git cat-file -e "HEAD:$f" 2>/dev/null; then
          git show "HEAD:$f" > "$tmp/old"; git show ":$f" > "$tmp/new"
          if moc_type_only "$tmp/old" "$tmp/new"; then
            names="$(moc_changed_types "$tmp/old" "$tmp/new" | paste -sd'|' -)"
            _tests_mentioning "$names"
            continue
          fi
        fi
        case "$f" in
          web/src/lib/api/*.ts)   # runtime change in a domain file: the tests of that domain, not all importers of lib/api
            names="$(grep -oE 'export (async )?(function|const|class|type|interface) [A-Za-z_0-9]+' "$f" | awk '{print $NF}' | paste -sd'|' -)"
            segs="$(grep -oE '/api/[a-z_-]+' "$f" | sort -u | paste -sd'|' -)"
            { _tests_mentioning "$names"; _tests_mentioning "$segs"; echo web/src/lib/api.test.ts; } | sort -u
            continue ;;
        esac ;;
    esac
    alt="$(basename "${f%.*}")"
    for g in $(_importers "$alt" | grep -v '\.test\.' || true); do alt="$alt|$(basename "${g%.*}")"; done
    _importers "$alt" | grep '\.test\.' || true
  done
}

main() {
  cd "$(git rev-parse --show-toplevel)"
  git diff --cached --name-only --diff-filter=ACMR | grep -E '^web/src/.*\.(ts|tsx)$' | moc_select_web_tests | sort -u
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then set -euo pipefail; main; fi
