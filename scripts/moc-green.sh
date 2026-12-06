#!/usr/bin/env bash
# "Already green" marker for the pre-commit hook (Step 17D). Only the hook writes it (after its own checks passed on the staged
# content); `scripts/test.sh` runs never do, since only the hook's run proves what is staged. One line per kind (be / web):
#   <kind> <sha256 of HEAD + the staged blobs + the selected test list>
# Any change to HEAD, a staged file or the test list changes the hash, so the checks rerun. MOC_GREEN_FILE overrides the file (tests).
moc_green_file() { echo "${MOC_GREEN_FILE:-$(git rev-parse --absolute-git-dir)/moc-hook-green}"; }
moc_hash() { if command -v sha256sum >/dev/null 2>&1; then sha256sum; else shasum -a 256; fi | cut -d' ' -f1; }
moc_green_hit() {   # moc_green_hit <kind> <hash>
  local f; f="$(moc_green_file)"; [ -f "$f" ] && grep -qxF "$1 $2" "$f"
}
moc_green_mark() {  # moc_green_mark <kind> <hash>
  local f tmp; f="$(moc_green_file)"; tmp="$f.tmp.$$"
  { [ -f "$f" ] && grep -v "^$1 " "$f" || true; echo "$1 $2"; } > "$tmp" && mv "$tmp" "$f"
}
