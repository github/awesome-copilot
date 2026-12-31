#!/usr/bin/env bash
# diff-audit.sh: list things worth a second look in the current Swift diff.
#
#   diff-audit.sh            working tree (staged, unstaged, untracked) against HEAD
#   diff-audit.sh <base>     everything since the merge base with <base>, plus the working tree
#
# Read-only. Prints Markdown with the file and line of each hit and never the
# text of a line, so nothing from the source, a secret included, reaches the
# output, a log or a model. It is a list for a reviewer, not a verdict: open
# each hit, then explain it in the report or fix it.
# Works with the bash 3.2 and BSD tools that ship with macOS.
#
# PLAYBOOK_AUDIT_MAX      hits shown per rule (default 15)
# PLAYBOOK_AUDIT_STRICT   set to 1 to exit 1 when a blocker is found

set -u
# Byte-wise text handling, so a file name or line that is not valid UTF-8
# is read like any other instead of being taken for binary and skipped.
export LC_ALL=C

MAX="${PLAYBOOK_AUDIT_MAX:-15}"
STRICT="${PLAYBOOK_AUDIT_STRICT:-0}"

# ------------------------------------------------------------ git, run safely
# Git can start programs that a user's or repository's config names. No git
# call in this script starts one:
# - Hooks: the hooks folder is set to none, and nothing writes the index
#   (GIT_OPTIONAL_LOCKS=0 and diff.autoRefreshIndex=false), so no hook fires.
# - fsmonitor is off, and so are the pager, external diffs and textconv.
# - Clean and process filters (Git LFS, git-crypt and others) are turned off
#   by no_filters below. A changed file that uses one is left out and named,
#   because without its filter git cannot tell whether it really changed.
# - Submodules: their working trees are not checked and their changes are
#   shown as commit ids only, so git never runs inside one, where the
#   submodule's own config would apply.
# - Partial clones: a missing file is not downloaded (GIT_NO_LAZY_FETCH, which
#   git 2.44 and later honor). With an older git, a partial clone is refused.
export GIT_OPTIONAL_LOCKS=0
export GIT_NO_LAZY_FETCH=1
G() {
  git --no-pager -c core.hooksPath=/dev/null -c core.fsmonitor=false \
      -c diff.autoRefreshIndex=false -c core.quotePath=false -c diff.noprefix=false \
      -c diff.mnemonicPrefix=false -c diff.relative=false -c diff.interHunkContext=0 \
      -c diff.suppressBlankEmpty=false -c color.ui=false "$@"
}

if ! G rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "diff-audit: not inside a git repository" >&2
  exit 2
fi
cd -- "$(G rev-parse --show-toplevel)" || exit 2

TMP="$(mktemp -d 2>/dev/null || mktemp -d -t iosplaybook)"
if [ -z "$TMP" ] || [ ! -d "$TMP" ]; then
  echo "diff-audit: could not make a temporary folder" >&2
  exit 2
fi
trap 'rm -rf "$TMP"' EXIT

# no_filters: give every clean and process filter in the config an empty
# command, and mark it not required, through GIT_CONFIG_COUNT so that a driver
# name with any character in it is matched. Then check that each one is off.
# The drivers turned off are listed in $TMP/filters.txt.
no_filters() {
  local key d i
  i="${GIT_CONFIG_COUNT:-0}"
  case "$i" in ''|*[!0-9]*) return 1 ;; esac
  G config -z --name-only --get-regexp '^filter\..+\.(clean|process)$' 2>/dev/null \
    | tr '\0' '\n' > "$TMP/filter-keys.txt"
  while IFS= read -r key; do
    d="${key#filter.}"
    printf '%s\n' "${d%.*}"
  done < "$TMP/filter-keys.txt" | sort -u > "$TMP/filters.txt"
  while IFS= read -r d; do
    export "GIT_CONFIG_KEY_$i=filter.$d.clean" "GIT_CONFIG_VALUE_$i="
    i=$((i + 1))
    export "GIT_CONFIG_KEY_$i=filter.$d.process" "GIT_CONFIG_VALUE_$i="
    i=$((i + 1))
    export "GIT_CONFIG_KEY_$i=filter.$d.required" "GIT_CONFIG_VALUE_$i=false"
    i=$((i + 1))
  done < "$TMP/filters.txt"
  export GIT_CONFIG_COUNT="$i"
  while IFS= read -r key; do
    [ -z "$(G config --get "$key" 2>/dev/null)" ] || return 1
  done < "$TMP/filter-keys.txt"
}
if ! no_filters; then
  echo "diff-audit: a git filter in the config could not be turned off, so nothing was audited" >&2
  exit 2
fi

PARTIAL=0
if [ -n "$(G config --get extensions.partialClone 2>/dev/null)" ] ||
   G config --bool --get-regexp '^remote\..+\.promisor$' 2>/dev/null | grep -q ' true$'; then
  PARTIAL=1
  gitv="$(G version 2>/dev/null | sed -n 's/^git version \([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p')"
  vmajor="${gitv% *}"; vminor="${gitv#* }"
  if [ -z "$gitv" ] || [ "$vmajor" -lt 2 ] || { [ "$vmajor" -eq 2 ] && [ "$vminor" -lt 44 ]; }; then
    echo "diff-audit: this is a partial clone, and this git cannot be stopped from downloading missing files, so nothing was audited. Git 2.44 or later can." >&2
    exit 2
  fi
fi

EMPTY_TREE="4b825dc642cb6eb9a060e54bf8d69288fbee4904"
if [ -n "${1:-}" ]; then
  case "$1" in
    -*) echo "diff-audit: the base must be a branch, tag or commit, not an option: '$1'" >&2; exit 2 ;;
  esac
  BASE="$(G merge-base "$1" HEAD 2>/dev/null)"
  if [ -z "$BASE" ]; then
    echo "diff-audit: cannot find a merge base with '$1'" >&2
    exit 2
  fi
  BASE_LABEL="merge base with $1 ($(G rev-parse --short "$BASE"))"
elif G rev-parse --verify -q HEAD >/dev/null 2>&1; then
  BASE="HEAD"
  BASE_LABEL="HEAD ($(G rev-parse --short HEAD))"
else
  BASE="$EMPTY_TREE"
  BASE_LABEL="empty tree (no commits yet)"
fi

count_lines() { wc -l < "$1" | tr -d ' '; }

# ------------------------------------------------------------- collect the diff
# Every git call goes through G, which also fixes the settings that change what
# the diff looks like, so a user's or repository's config cannot shift paths or
# line numbers. If a call fails, the audit stops: a partial diff would look like
# a clean one.
collect() {  # collect <output file> <git arguments...>
  local out="$1"; shift
  if ! G "$@" > "$out" 2> "$TMP/git-error.txt"; then
    echo "diff-audit: could not read the changes ('git $1' failed), so nothing was audited:" >&2
    head -n 3 "$TMP/git-error.txt" >&2
    if [ "$PARTIAL" -eq 1 ]; then
      echo "This is a partial clone, and the audit does not download missing files." >&2
    fi
    exit 2
  fi
}
SUB_OPTS="--ignore-submodules=dirty --submodule=short"
DIFF_OPTS="--no-color --no-ext-diff --no-textconv --src-prefix=a/ --dst-prefix=b/ $SUB_OPTS"
# shellcheck disable=SC2086
collect "$TMP/diff.txt" diff $DIFF_OPTS -U0 "$BASE" -- .
# The changed Swift files again with every line as context, so the secrets
# rule can follow a multi-line literal across lines this change kept. File
# extensions are matched in any case, so App/Main.SWIFT counts as Swift.
# shellcheck disable=SC2086
collect "$TMP/diff-full.txt" diff $DIFF_OPTS -U1000000 "$BASE" -- ':(icase)*.swift'
# File names are collected with NUL delimiters, so any name is read whole. A
# name that holds a newline or a tab cannot be carried in the line and tab
# separated lists below, so it is counted and named as skipped instead.
# shellcheck disable=SC2086
collect "$TMP/files.z" diff --name-only -z $SUB_OPTS "$BASE" -- .
collect "$TMP/untracked.z" ls-files -z -o --exclude-standard
# A changed tracked file whose filter attribute names a driver that no_filters
# turned off is left out of the audit and named, since without the filter its
# content cannot be compared. Untracked files are read as they are.
: > "$TMP/filtered.txt"
if [ -s "$TMP/filters.txt" ] && [ -s "$TMP/files.z" ]; then
  collect "$TMP/attr.z" check-attr -z --stdin filter < "$TMP/files.z"
  # check-attr -z prints path NUL attribute NUL value NUL for each path.
  tr '\n\0' '\001\n' < "$TMP/attr.z" | awk '
    NR == FNR { off[$0] = 1; next }
    FNR % 3 == 1 { p = $0 }
    FNR % 3 == 0 && ($0 in off) { print p }
  ' "$TMP/filters.txt" - | sort -u > "$TMP/filtered.txt"
fi
SOH="$(printf '\001')"
TAB="$(printf '\t')"
# tr turns each newline inside a name into \001 and each NUL into a newline.
tr '\n\0' '\001\n' < "$TMP/files.z" > "$TMP/files-all.txt"
if [ -s "$TMP/filtered.txt" ]; then
  awk 'NR == FNR { skip[$0] = 1; next } !($0 in skip)' "$TMP/filtered.txt" "$TMP/files-all.txt" > "$TMP/files-kept.txt"
  mv "$TMP/files-kept.txt" "$TMP/files-all.txt"
fi
tr '\n\0' '\001\n' < "$TMP/untracked.z" > "$TMP/untracked-all.txt"
cat "$TMP/files-all.txt" "$TMP/untracked-all.txt" | grep -E "[$SOH$TAB]" | sort -u > "$TMP/skipped.txt"
grep -vE "[$SOH$TAB]" "$TMP/untracked-all.txt" > "$TMP/untracked.txt"
cat "$TMP/files-all.txt" "$TMP/untracked.txt" | grep -vE "[$SOH$TAB]" | sort -u > "$TMP/files.txt"

# lines.tsv: kind (A added, D removed, C an unchanged line of a changed Swift
# file) <tab> file <tab> line <tab> text. A removed line carries its line number
# before the change. Only the secrets rule reads C lines. The text is read by
# the rules and is never printed.
# git ends a ---/+++ path that has a space in it with a tab, which is dropped.
# A path with a quote, a backslash or a control character in it is written in
# C-style quotes ("b/Say \"hi\".swift"), which unq() undoes. A file whose name
# holds a newline or a tab is skipped, since it cannot be carried in a line.
AWK_PATH='function unq(s,   out, i, c, n, d) {
  sub(/\t$/, "", s)
  if (substr(s, 1, 1) != "\"") return s
  s = substr(s, 2, length(s) - 2); out = ""; n = length(s)
  for (i = 1; i <= n; i++) {
    c = substr(s, i, 1)
    if (c != "\\") { out = out c; continue }
    c = substr(s, ++i, 1)
    if (c ~ /[0-7]/) {
      d = (c + 0) * 64 + (substr(s, i + 1, 1) + 0) * 8 + (substr(s, i + 2, 1) + 0); i += 2
      out = out sprintf("%c", d)
    }
    else if (c == "t") out = out "\t"
    else if (c == "n") out = out "\n"
    else if (c == "a") out = out "\a"
    else if (c == "b") out = out "\b"
    else if (c == "f") out = out "\f"
    else if (c == "r") out = out "\r"
    else if (c == "v") out = out "\v"
    else out = out c
  }
  return out
}
function path(s, prefix) {
  s = unq(s)
  if (s == "/dev/null") return s
  if (index(s, "\t") || index(s, "\n")) return ""
  if (substr(s, 1, 2) == prefix) s = substr(s, 3)
  return s
}'
awk "$AWK_PATH"'
  /^diff --git / { inhdr = 1; next }
  inhdr && /^--- / { old = path(substr($0, 5), "a/"); next }
  inhdr && /^\+\+\+ / { new = path(substr($0, 5), "b/"); next }
  /^@@ / {
    inhdr = 0
    s = $0; sub(/^@@ -/, "", s); oline = s + 0
    s = $0; sub(/^@@ -[0-9,]+ \+/, "", s); line = s + 0
    next
  }
  inhdr { next }
  /^\+/ { if (new != "") printf "A\t%s\t%d\t%s\n", new, line, substr($0, 2); line++; next }
  /^-/  { if (old != "") printf "D\t%s\t%d\t%s\n", old, oline, substr($0, 2); oline++; next }
' "$TMP/diff.txt" > "$TMP/lines.tsv"
awk "$AWK_PATH"'
  /^diff --git / { inhdr = 1; next }
  inhdr && /^\+\+\+ / { new = path(substr($0, 5), "b/"); next }
  /^@@ / { inhdr = 0; s = $0; sub(/^@@ -[0-9,]+ \+/, "", s); line = s + 0; next }
  inhdr { next }
  /^ / && tolower(new) ~ /\.swift$/ { printf "C\t%s\t%d\t%s\n", new, line, substr($0, 2); line++; next }
  /^\+/ { line++; next }
' "$TMP/diff-full.txt" >> "$TMP/lines.tsv"
if [ -s "$TMP/filtered.txt" ]; then
  awk -F'\t' 'NR == FNR { skip[$0] = 1; next } !($2 in skip)' "$TMP/filtered.txt" "$TMP/lines.tsv" > "$TMP/lines-kept.tsv"
  mv "$TMP/lines-kept.tsv" "$TMP/lines.tsv"
fi

# Configuration files whose lines the secrets rules read: .env files (.env,
# .env.local, prod.env and the like) and .xcconfig files. A template, such as
# .env.example or Config.sample.xcconfig, holds placeholders by design.
CONF_RE='(^|/)[.]env([.][^/]*)?$|[^/][.]env$|[.]xcconfig$'
CONF_TEMPLATE_RE='(^|/|[.])(example|sample|template|dist|defaults)([.][^/]*)?$'

# Untracked Swift and configuration files count as fully added, so a new file
# gives the same hits whether it is staged or not. A file git ignores is not
# read. A symlink is skipped, because it can point outside the repository.
# The name goes to awk through the environment, since awk -v would turn a
# backslash in it into an escape.
grep -iE "[.]swift\$|$CONF_RE" "$TMP/untracked.txt" 2>/dev/null | while IFS= read -r f; do
  [ -L "$f" ] && continue
  [ -f "$f" ] || continue
  F="$f" awk '{ printf "A\t%s\t%d\t%s\n", ENVIRON["F"], NR, $0 }' "$f"
done >> "$TMP/lines.tsv"
# Sorted by file and line, so tracked and untracked files are listed in the
# same order.
LC_ALL=C sort -t "$(printf '\t')" -k2,2 -k3,3n -s "$TMP/lines.tsv" -o "$TMP/lines.tsv"

# The source text is everything after the third tab, so tabs inside the code
# (tab indentation included) are kept.
AWK_CODE='function code(s) { sub(/^[^\t]*\t/, "", s); sub(/^[^\t]*\t/, "", s); sub(/^[^\t]*\t/, "", s); return s }'

# Possible secrets. The audit prints no source text, so these patterns decide
# only what is listed: a secret they miss is a missed finding, never a printed
# value. Key names are matched in lower case after tolower(), so API_KEY, apiKey
# and Api_Key all count. track() follows a secret-named line through what it
# starts: a multi-line string literal, an expression continued after "=" or ":",
# a "=" that starts the next line, a "+" or "??" at the end of a line or the
# start of the next, or an open "(" or "[", past comments of either kind, and the
# body of a secret declared with braces (a computed property, a closure or a
# function named after a secret that returns a value) to its "}". The diff holds
# only changed lines, so the unchanged lines of a changed file are read too, and
# a line added inside a secret literal whose opening line did not change is
# still followed. .env and .xcconfig files have a secrets rule of their own,
# below. Other files, such as plists, are not read for secrets.
SECRET_KEY_RE='password|passwd|passphrase|passcode|(^|[^a-z])pwd([^a-z]|$)|secret|token|api[_-]?key|(access|private|signing|auth|client|encryption|master|session|license|account|app|consumer|subscription|service|webhook|shared[_-]?access)[_-]?key|connection[_-]?string|credential|authorization|bearer'
# The secrets rule lists a secret-named key given a literal value: let, var,
# static, typed (String, String?, String!), raw (#"..."#), multi-line ("""),
# dictionary ("apiKey": "..."), a value on the next line, "KEY=value" text and
# plist text (<key>Password</key><string>...).
# It also lists any line with a value shaped like a credential.
SECRET_DECL_RE="($SECRET_KEY_RE)"'[a-z0-9_-]*"?[[:space:]]*(:[[:space:]]*string[?!]?[[:space:]]*)?(=|:)[[:space:]]*#*"|('"$SECRET_KEY_RE"')[a-z0-9_-]*=[a-z0-9+/]|('"$SECRET_KEY_RE"')[a-z0-9_-]*</key>[[:space:]]*<string>[^<]'
SECRET_VALUE_RE='-----BEGIN [A-Z ]*PRIVATE KEY|(^|[^A-Za-z0-9])(AKIA|ASIA)[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]|gh[pousr]_[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]|github_pat_|xox[abprs]-|hooks[.]slack[.]com/services/|(sk|rk)_(live|test)_[A-Za-z0-9]|(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-]|AIza[0-9A-Za-z_-][0-9A-Za-z_-][0-9A-Za-z_-][0-9A-Za-z_-]|eyJ[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.]|[Bb]earer [A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-]|[A-Za-z][A-Za-z0-9+.-]*://[^/[:space:]"@]+@|glpat-[A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-]|npm_[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]|SG[.][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-]*[.]|[Bb]asic [A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=]'
# track() keeps state per file, so the secrets rule calls it for every Swift
# line it reads, in file order.
AWK_SECRET='function longrun(t,   r, m) {
  r = t
  while (match(r, /"[A-Za-z0-9+\/=_-]+"/)) {
    if (RLENGTH >= 42) return 1
    r = substr(r, RSTART + RLENGTH)
  }
  # An unquoted run of 40 or more key characters with digits and both cases,
  # such as a base64 line inside a multi-line literal whose opening line did
  # not change.
  r = t
  while (match(r, /[A-Za-z0-9+\/=]+/)) {
    m = substr(r, RSTART, RLENGTH)
    if (RLENGTH >= 40 && m ~ /[0-9]/ && m ~ /[A-Z]/ && m ~ /[a-z]/) return 1
    r = substr(r, RSTART + RLENGTH)
  }
  return 0
}
# A secret expression can run over several lines: "+" or "??" at the end of a
# line or the start of the next, an open "(" or "[", or a value after "=" or
# ":". Each line of it is followed until the expression ends, comments included.
# strip removes comments outside string literals: "//" to the end of the line
# and "/* */", which can run over several lines (hcom is set while one is open).
function strip(s,   out, i, n, c, inq) {
  out = ""; n = length(s); inq = 0
  for (i = 1; i <= n; i++) {
    c = substr(s, i, 1)
    if (hcom) {
      if (c == "*" && substr(s, i + 1, 1) == "/") { hcom = 0; i++ }
      continue
    }
    if (inq) {
      out = out c
      if (c == "\\") { out = out substr(s, i + 1, 1); i++ }
      else if (c == "\"") inq = 0
      continue
    }
    if (c == "/" && substr(s, i + 1, 1) == "/") break
    if (c == "/" && substr(s, i + 1, 1) == "*") { hcom = 1; i++; continue }
    if (c == "\"") inq = 1
    out = out c
  }
  return out
}
# bdelta is the braces a line opens minus those it closes, outside literals.
function bdelta(s,   o, c) {
  gsub(/"([^"\\]|\\.)*"/, "", s)
  o = gsub(/[{]/, "", s); c = gsub(/[}]/, "", s)
  return o - c
}
function hdelta(s,   o, c) {
  gsub(/"([^"\\]|\\.)*"/, "", s)
  o = gsub(/[(\[]/, "", s); c = gsub(/[)\]]/, "", s)
  if (hbrace) { o += gsub(/[{]/, "", s); c += gsub(/[}]/, "", s) }
  return o - c
}
function hmore(t,   m) {
  if (hdepth < 0) hdepth = 0
  m = (hdepth > 0 || t ~ /([=:+*\/%|&(\[-]|[?][?])[[:space:]]*$/)
  if (!m) hbrace = 0
  return m
}
# A multi-line literal ends only at a matching delimiter: an unescaped """
# for a plain literal, or """ followed by the same number of "#" as opened
# a raw one (#"""). A """ inside a raw literal, or an escaped \""" in a plain
# one, is string content. tq returns 1 when the line leaves the literal state
# changed, and sets tqrest to the text after the last delimiter it read.
function tqbs(s, p,   n) {
  n = 0
  while (p - n > 1 && substr(s, p - n - 1, 1) == "\\") n++
  return n % 2
}
function tq(s, inside,   p, k, n, d, c) {
  n = 0; tqrest = s
  while (1) {
    if (inside) {
      if (hraw > 0) {
        c = "\"\"\""; for (k = 0; k < hraw; k++) c = c "#"
        p = index(s, c); if (!p) break
        d = length(c)
      } else {
        p = 0; d = 3; c = s
        while ((k = index(c, "\"\"\"")) > 0) {
          if (!tqbs(s, p + k)) { p += k; break }
          p += k; c = substr(s, p + 1)
        }
        if (!k) break
      }
      s = substr(s, p + d); inside = 0; n++; tqrest = s
    } else {
      if (!match(s, /#*"""/)) break
      p = RSTART; k = RLENGTH
      if (tqbs(s, p)) { s = substr(s, p + k); continue }
      hraw = k - 3; s = substr(s, p + k); inside = 1; n++; tqrest = s
    }
  }
  return n % 2
}
# When a literal closes inside a continued expression or a body, tracking goes
# on until that expression or body ends.
function tqclose(   r) {
  r = strip(tqrest)
  hdepth += hdelta(r)
  hstate = hmore(r) ? 1 : 3
}
function track(file, line, text,   h, q, lc, t, blank, fn) {
  if (file != hf || line != hl + 1) { hstate = 0; hdepth = 0; hbrace = 0; hraw = 0 }
  if (hstate == 0) hcom = 0
  hf = file; hl = line; hcont = 0; h = 0; hwas = hstate
  q = tq(text, hstate == 2)
  t = text; gsub(/"""/, "", t)
  if (hstate != 2) t = strip(t)
  lc = tolower(text)
  # A line that is only a comment, or empty, but not one that holds a """.
  blank = (t ~ /^[[:space:]]*$/ && !index(text, "\"\"\""))
  if (hstate == 2) { h = 1; if (q) { tqclose(); q = 0 } }
  else if (hstate == 1) {
    h = 1
    if (blank) return h
    hcont = 1
    # A brace that opens inside the expression, such as a closure on its own
    # line, keeps the expression open to its "}".
    if (!hbrace && bdelta(t) > 0) hbrace = 1
    hdepth += hdelta(t)
    if (q) { hstate = 2; q = 0 }
    else hstate = hmore(t) ? 1 : 3
  }
  else if (hstate == 3 && !blank) {
    # The next code line goes on with the expression when it starts with an
    # operator, "=" (a value after a type or a comment) or "{" (a body on its
    # own line). Comments between them are skipped.
    if (t ~ /^[[:space:]]*([+*%.,?:|&={\/-])/) {
      h = 1; hcont = 1
      if (!hbrace && bdelta(t) > 0) hbrace = 1
      hdepth += hdelta(t)
      if (q) { hstate = 2; q = 0 }
      else hstate = hmore(t) ? 1 : 3
    }
    else { hstate = 0; hdepth = 0; hbrace = 0 }
  }
  if (lc ~ ENVIRON["SECRET_KEY_RE"] || text ~ ENVIRON["SECRET_VALUE_RE"] || longrun(text)) {
    h = 1
    if (q) { hbrace = 0; hdepth = hdelta(t); hstate = 2 }
    else if (lc ~ ENVIRON["SECRET_KEY_RE"] && hstate != 1 && hstate != 2) {
      # A secret with a body is followed to its "}": a computed property or a
      # closure ("var apiKey: String {", "let token = { () -> String in",
      # "let key = make { seed in"), an assignment that opens a body
      # ("password = switch mode {"), and a function named after a secret that
      # returns a value ("func apiKey() -> String {"). The body of a function
      # that returns nothing is not followed.
      fn = ""
      if (match(lc, /func[[:space:]]+[a-z0-9_]+/)) { fn = substr(lc, RSTART, RLENGTH); sub(/^func[[:space:]]+/, "", fn) }
      hbrace = ((lc ~ /(^|[^a-z0-9_])(var|let)[[:space:]]/ || t ~ /(^|[^=!<>])=([^=]|$)/ \
        || (fn ~ ENVIRON["SECRET_KEY_RE"] && t ~ /->/)) && bdelta(t) > 0)
      hdepth = hdelta(t); hstate = hmore(t) ? 1 : 3
    }
  }
  return h
}
function secretdecl(text) {
  return (tolower(text) ~ ENVIRON["SECRET_DECL_RE"] || (hcont && text ~ /^[[:space:]]*(return[[:space:]]+|=[[:space:]]*)?#*"/) \
    || text ~ ENVIRON["SECRET_VALUE_RE"] || longrun(text))
}'
secret_env() {  # secret_env <command...>: runs it with the secret patterns set
  SECRET_KEY_RE="$SECRET_KEY_RE" SECRET_DECL_RE="$SECRET_DECL_RE" SECRET_VALUE_RE="$SECRET_VALUE_RE" "$@"
}

# -------------------------------------------------------------------- the rules
# Every hit is written as "`file:line`" and nothing else. The rule's own
# heading and advice say what was found, so no text from the line is printed.
# rule <output file> <extended regex> [skip-comments]
# Matches added lines in Swift files.
rule() {
  RE="$2" SKIP="${3:-yes}" awk -F'\t' "$AWK_CODE"'
    $1 == "A" && tolower($2) ~ /\.swift$/ {
      text = code($0)
      if (ENVIRON["SKIP"] == "yes" && text ~ /^[[:space:]]*\/\//) next
      if (text ~ ENVIRON["RE"]) printf "`%s:%d`\n", $2, $3
    }
  ' "$TMP/lines.tsv" > "$1"
}

rule "$TMP/b-silencers.txt"   '@unchecked[[:space:]]+Sendable|nonisolated[(]unsafe[)]|@preconcurrency'
# try and as are keywords, so a name that ends in them, such as retry! or
# alias!, is a force unwrap and not a forced try or cast.
rule "$TMP/forced-all.txt"    '(^|[^A-Za-z0-9_])(try|as)!'
# try! and as! are allowed in tests and previews, so there they are worth a
# look, not blockers. A preview is a #Preview or PreviewProvider block, or a
# file under Preview Content.
in_preview() {  # in_preview <file> <line>: prints 1 if the line is in a preview
  [ -f "$1" ] && [ ! -L "$1" ] || { echo 0; return; }
  awk -v t="$2" '
    {
      # Braces inside string literals and comments are not scope.
      s = $0
      gsub(/\\./, "", s)
      gsub(/"[^"]*"/, "\"\"", s)
      gsub(/\/\*([^*]|\*[^\/])*\*\//, "", s)
      sub(/\/\/.*$/, "", s)
    }
    depth == 0 && s ~ /#Preview|PreviewProvider/ { start = 1 }
    {
      inside = (start || depth > 0)
      if (NR == t) { print inside + 0; found = 1; exit }
      if (inside) {
        o = gsub(/[{]/, "{", s); c = gsub(/[}]/, "}", s)
        depth += o - c
        if (o > 0) start = 0
        if (depth < 0) depth = 0
      }
    }
    END { if (!found) print 0 }
  ' "$1"
}
: > "$TMP/r-forced-tests.txt"
: > "$TMP/b-forced.txt"
while IFS= read -r hit; do
  f="$(printf '%s\n' "$hit" | sed -E 's/^`(.*):([0-9]+)`$/\1/')"
  n="$(printf '%s\n' "$hit" | sed -E 's/^`(.*):([0-9]+)`$/\2/')"
  if printf '%s\n' "$f" | grep -qE '(Tests?/|Tests?[.][Ss][Ww][Ii][Ff][Tt]$|Preview Content/)' \
     || [ "$(in_preview "$f" "$n")" = 1 ]; then
    printf '%s\n' "$hit" >> "$TMP/r-forced-tests.txt"
  else
    printf '%s\n' "$hit" >> "$TMP/b-forced.txt"
  fi
done < "$TMP/forced-all.txt"
rule "$TMP/b-lint.txt"        'swiftlint:disable|swift-format-ignore|swiftformat:disable' no
# Swift Testing's .disabled trait takes a comment, if: or nothing. SwiftUI's
# .disabled(_:) view modifier always takes a Bool, so it is not matched.
rule "$TMP/b-disabled.txt"    '[.]disabled[(][[:space:]]*("|if:|[)])|XCTSkip'

rule "$TMP/r-legacy.txt"      'DispatchQueue|DispatchGroup|DispatchSemaphore|OperationQueue|Task[.]detached|NSLock|os_unfair_lock'
rule "$TMP/r-tasks.txt"       '(^|[^A-Za-z0-9_.])Task[[:space:]]*([(][^)]*[)])?[[:space:]]*[{]'
rule "$TMP/r-debug.txt"       '(^|[^A-Za-z0-9_.])(print|debugPrint|dump|NSLog)[(]'
rule "$TMP/r-todo.txt"        'TODO|FIXME|HACK' no
rule "$TMP/r-fatal.txt"       'fatalError[(]|preconditionFailure[(]'
rule "$TMP/r-sleep.txt"       'Task[.]sleep|Thread[.]sleep|(^|[^A-Za-z0-9_.])u?sleep[(]'

# Possible secrets: a secret-named key given a literal value, a value shaped
# like a credential, and every line with text that a secret-named line carries
# on: a line inside its multi-line literal, or a line of its expression or body
# that holds a quote. Comment lines count too.
secret_env awk -F'\t' "$AWK_CODE
$AWK_SECRET"'
  ($1 == "A" || $1 == "C") && tolower($2) ~ /\.swift$/ {
    text = code($0)
    h = track($2, $3, text)
    if ($1 != "A") next
    if (secretdecl(text) || (h && text ~ /[A-Za-z0-9]/ && (hwas == 2 || index(text, "\""))))
      printf "`%s:%d`\n", $2, $3
  }
' "$TMP/lines.tsv" > "$TMP/r-secrets.txt"

# Possible secrets in .env and .xcconfig files: a secret-named key given a real
# value, or a value shaped like a credential. Comment lines count too, since a
# key that is commented out is still in the file. Not listed: an empty value, a
# value that only refers to another setting ($(VAR), ${VAR} or $VAR), a
# placeholder (<your-key>, changeme, xxxx and the like), true or false, and a
# key that names where a secret is rather than the secret (..._URL, ..._PATH
# and the like). In a template, only a value shaped like a credential counts.
secret_env env CONF_TEMPLATE_RE="$CONF_TEMPLATE_RE" CONF_RE="$CONF_RE" awk -F'\t' "$AWK_CODE"'
  function trim(s) { sub(/^[[:space:]]+/, "", s); sub(/[[:space:]]+$/, "", s); return s }
  function fake(v,   lv) {
    lv = tolower(v)
    if (v == "") return 1
    if (v ~ /^([$][(][^)]*[)]|[$][{][^}]*[}]|[$][A-Za-z_][A-Za-z0-9_]*|[[:space:]])+$/) return 1
    if (v ~ /^<.*>$/) return 1
    if (lv ~ /xxxx|[*][*][*]|[.][.][.]|your[_-]|placeholder|changeme|change[_-]me|replace[_-]?me|example|redacted/) return 1
    if (lv ~ /^(true|false|yes|no|on|off|none|null|nil|empty|todo|tbd|dummy|secret|password)$/) return 1
    return 0
  }
  function value(v, xc,   q, e) {
    v = trim(v)
    q = substr(v, 1, 1)
    if (q == "\"" || q == "\047") {
      e = index(substr(v, 2), q)
      return e ? substr(v, 2, e - 1) : substr(v, 2)
    }
    if (xc) sub(/\/\/.*$/, "", v)
    else sub(/[[:space:]]#.*$/, "", v)
    return trim(v)
  }
  $1 == "A" && tolower($2) ~ ENVIRON["CONF_RE"] {
    t = code($0)
    xc = ($2 ~ /[.]xcconfig$/)
    tmpl = (tolower($2) ~ ENVIRON["CONF_TEMPLATE_RE"])
    sub(/^[[:space:]]*(#+|\/\/+)[[:space:]]*/, "", t)
    sub(/^export[[:space:]]+/, "", t)
    # An .xcconfig condition such as [config=Debug] holds a "=" of its own.
    if (match(t, /^[^=[]*([[][^]]*[]][[:space:]]*)+/)) {
      pre = substr(t, 1, RLENGTH); gsub(/[[][^]]*[]]/, "", pre); t = pre substr(t, RLENGTH + 1)
    }
    i = index(t, "=")
    v = i ? value(substr(t, i + 1), xc) : trim(t)
    if (t ~ ENVIRON["SECRET_VALUE_RE"] && !fake(v)) { printf "`%s:%d`\n", $2, $3; next }
    if (tmpl || !i) next
    k = substr(t, 1, i - 1)
    k = tolower(trim(k))
    if (k !~ /^[a-z_][a-z0-9_.-]*$/) next
    if (k !~ ENVIRON["SECRET_KEY_RE"]) next
    if (k ~ /[_.-](url|uri|host|endpoint|path|file|dir|name|enabled|timeout|ttl|expiry|expires|length|type|header|prefix)$/) next
    if (!fake(v)) printf "`%s:%d`\n", $2, $3
  }
' "$TMP/lines.tsv" > "$TMP/r-conf-secrets.txt"

# Possible force unwraps: an identifier, ")" or "]" followed by "!" that is not
# "!=". try! and as! are reported separately, so the "!" after the keyword is
# removed first. Only the keyword is removed, not a name that ends in it.
awk -F'\t' "$AWK_CODE"'
  function nokw(s, kw,   out, re) {
    out = ""; re = "(^|[^A-Za-z0-9_])" kw "!"
    while (match(s, re)) { out = out substr(s, 1, RSTART + RLENGTH - 2); s = substr(s, RSTART + RLENGTH) }
    return out s
  }
  $1 == "A" && tolower($2) ~ /\.swift$/ {
    text = code($0)
    if (text ~ /^[[:space:]]*\/\//) next
    probe = nokw(nokw(text, "try"), "as")
    if (probe ~ /[]A-Za-z0-9_)]!([^="]|$)/) printf "`%s:%d`\n", $2, $3
  }
' "$TMP/lines.tsv" > "$TMP/r-unwrap.txt"

# Functions removed from test files whose name does not reappear in the same
# file. A test that was only edited keeps its name, so it is not listed. The
# name is used only to compare: each one is listed by its line before the
# change, so no text from the file is printed.
awk -F'\t' "$AWK_CODE"'
  function fname(s,   m) {
    if (match(s, /func[[:space:]]+[A-Za-z_][A-Za-z0-9_]*/)) {
      m = substr(s, RSTART, RLENGTH)
      sub(/func[[:space:]]+/, "", m)
      return m
    }
    return ""
  }
  tolower($2) !~ /\.swift$/ { next }
  $2 !~ /Tests?\// && $2 !~ /Tests?\.[Ss][Ww][Ii][Ff][Tt]$/ { next }
  { name = fname(code($0)); if (name == "") next }
  $1 == "A" { added[$2 SUBSEP name] = 1; next }
  $1 == "D" { removed[++count] = $2 SUBSEP name; was[count] = $3 }
  END {
    for (i = 1; i <= count; i++) {
      if (!(removed[i] in added)) {
        split(removed[i], parts, SUBSEP)
        printf "`%s`, line %d before this change\n", parts[1], was[i]
      }
    }
  }
' "$TMP/lines.tsv" > "$TMP/b-removed-tests.txt"

# Changed Swift files that declare @Model types, or did before this change.
# A deleted file, or a removed @Model line, counts too.
awk -F'\t' 'tolower($2) ~ /\.swift$/ { print $2 }' "$TMP/lines.tsv" | sort -u > "$TMP/changed-swift.txt"
awk -F'\t' "$AWK_CODE"'tolower($2) ~ /\.swift$/ && code($0) ~ /@Model([^A-Za-z]|$)/ { print $2 }' \
  "$TMP/lines.tsv" > "$TMP/models-raw.txt"
while IFS= read -r f; do
  [ -L "$f" ] && continue
  [ -f "$f" ] || continue
  if grep -qE '@Model([^A-Za-z]|$)' "$f" 2>/dev/null; then
    printf '%s\n' "$f" >> "$TMP/models-raw.txt"
  fi
done < "$TMP/changed-swift.txt"
sort -u "$TMP/models-raw.txt" | sed -E 's/^(.*)$/`\1`/' > "$TMP/f-models.txt"

# Files where a mistake fails late: at signing, review or release.
grep -iE 'project[.]pbxproj$|[.]entitlements$|Info[.]plist$|PrivacyInfo[.]xcprivacy$|[.]xcconfig$|Package[.]swift$|Package[.]resolved$|[.]xcscheme$|[.]xctestplan$|(^|/)Podfile|[.]github/workflows/|(^|/)fastlane/|ExportOptions[.]plist$' \
  "$TMP/files.txt" 2>/dev/null > "$TMP/f-sensitive-raw.txt"
# A .env file that is not a template is sensitive too.
grep -iE '(^|/)[.]env([.][^/]*)?$|[^/][.]env$' "$TMP/files.txt" 2>/dev/null \
  | grep -viE "$CONF_TEMPLATE_RE" >> "$TMP/f-sensitive-raw.txt"
sort -u "$TMP/f-sensitive-raw.txt" | sed -E 's/^(.*)$/`\1`/' > "$TMP/f-sensitive.txt"

# ---------------------------------------------------------------------- output
# Names are printed escaped, C-style, so that no control character in a name
# reaches the output and a backtick cannot end the code span: a backslash as
# \\, a backtick as \140, a tab, newline or carriage return as \t, \n or \r,
# and any other control character as \ooo. In the lists, \001 stands for a
# newline in a name, so it is shown as \n.
AWK_ESC='BEGIN {
  for (i = 1; i < 32; i++) E[sprintf("%c", i)] = sprintf("\\%03o", i)
  E[sprintf("%c", 127)] = "\\177"
  E["\t"] = "\\t"; E["\n"] = "\\n"; E["\r"] = "\\r"; E["\001"] = "\\n"
}
function esc(s,   out, i, c, n) {
  out = ""; n = length(s)
  for (i = 1; i <= n; i++) {
    c = substr(s, i, 1)
    if (c == "\\") out = out "\\\\"
    else if (c == "`") out = out "\\140"
    else if (c in E) out = out E[c]
    else out = out c
  }
  return out
}'
# esc_items: escape the name in each list item: "`name:line`", "`name`, line
# N before this change" or "`name`". A bare name is wrapped in backticks.
esc_items() {
  awk "$AWK_ESC"'
    substr($0, 1, 1) == "`" && match($0, /:[0-9]+`$/) {
      print "`" esc(substr($0, 2, RSTART - 2)) substr($0, RSTART); next
    }
    substr($0, 1, 1) == "`" && match($0, /`, line [0-9]+ before this change$/) {
      print "`" esc(substr($0, 2, RSTART - 2)) substr($0, RSTART); next
    }
    substr($0, 1, 1) == "`" && length($0) > 1 && substr($0, length($0)) == "`" {
      print "`" esc(substr($0, 2, length($0) - 2)) "`"; next
    }
    { print "`" esc($0) "`" }
  '
}

section() {  # section <title> <file> <advice>
  local n
  n="$(count_lines "$2")"
  [ "$n" -gt 0 ] || return 0
  echo "### $1 ($n)"
  echo
  echo "$3"
  echo
  head -n "$MAX" "$2" | esc_items | sed 's/^/- /'
  if [ "$n" -gt "$MAX" ]; then
    echo "- ... and $((n - MAX)) more"
  fi
  echo
}

total() {  # total <file>... : sum of line counts
  local sum=0 f
  for f in "$@"; do
    sum=$((sum + $(count_lines "$f")))
  done
  echo "$sum"
}

files_changed="$(( $(count_lines "$TMP/files.txt") + $(count_lines "$TMP/skipped.txt") ))"
swift_changed="$(count_lines "$TMP/changed-swift.txt")"
added="$(awk -F'\t' '$1 == "A" && tolower($2) ~ /\.swift$/' "$TMP/lines.tsv" | wc -l | tr -d ' ')"
removed="$(awk -F'\t' '$1 == "D" && tolower($2) ~ /\.swift$/' "$TMP/lines.tsv" | wc -l | tr -d ' ')"

blockers="$(total "$TMP/b-silencers.txt" "$TMP/b-forced.txt" "$TMP/b-lint.txt" "$TMP/b-disabled.txt" "$TMP/b-removed-tests.txt")"
review="$(total "$TMP/r-forced-tests.txt" "$TMP/r-unwrap.txt" "$TMP/r-legacy.txt" "$TMP/r-tasks.txt" "$TMP/r-debug.txt" "$TMP/r-todo.txt" "$TMP/r-fatal.txt" "$TMP/r-sleep.txt" "$TMP/r-secrets.txt" "$TMP/r-conf-secrets.txt")"
filenotes="$(total "$TMP/f-models.txt" "$TMP/f-sensitive.txt")"
filtered="$(count_lines "$TMP/filtered.txt")"
skipped="$(count_lines "$TMP/skipped.txt")"

echo "# Diff audit"
echo
echo "- Compared with: $BASE_LABEL"
echo "- Files changed: $files_changed ($swift_changed Swift)"
echo "- Swift lines: +$added -$removed"
echo "- Blockers: $blockers, worth a look: $review, file notes: $filenotes"
if [ $((filtered + skipped)) -gt 0 ]; then
  echo "- Not audited: $((filtered + skipped))"
fi
echo

if [ "$filtered" -gt 0 ]; then
  echo "Not audited: $filtered changed file(s) use a git filter, such as Git LFS or git-crypt. The audit runs no filter, and without it git cannot tell whether these files really changed, so they are not counted. Check them by hand:"
  echo
  head -n "$MAX" "$TMP/filtered.txt" | esc_items | sed 's/^/- /'
  if [ "$filtered" -gt "$MAX" ]; then
    echo "- ... and $((filtered - MAX)) more"
  fi
  echo
fi

if [ "$files_changed" -eq 0 ]; then
  echo "No changes to audit."
  exit 0
fi

echo "Each hit is a file and line. The audit never prints the text of a line, so open each one to read it."
echo

if [ "$skipped" -gt 0 ]; then
  echo "Not audited: $skipped changed file(s) have a newline or a tab in the name, which this script cannot read. Check them by hand:"
  echo
  head -n "$MAX" "$TMP/skipped.txt" | esc_items | sed 's/^/- /'
  if [ "$skipped" -gt "$MAX" ]; then
    echo "- ... and $((skipped - MAX)) more"
  fi
  echo
fi

if [ "$added" -gt 150 ]; then
  echo "Note: $added added Swift lines is larger than one slice. If this is a single slice, consider splitting it."
  echo
fi

if [ "$blockers" -gt 0 ]; then
  echo "## Blockers"
  echo
  echo "The hard rules say fix these, or get the user's agreement and explain each one in the report."
  echo
  section "Concurrency silencers" "$TMP/b-silencers.txt" "These hide a data race report instead of fixing it."
  section "Forced try or cast" "$TMP/b-forced.txt" "A failure here is a crash. Handle the error or prove the invariant in a comment."
  section "Lint suppressions" "$TMP/b-lint.txt" "A rule was switched off. Fix the code or justify it."
  section "Tests disabled or skipped" "$TMP/b-disabled.txt" "Never disable a test to get to green."
  section "Test functions removed" "$TMP/b-removed-tests.txt" "A function was deleted from a test file at this line and its name does not reappear there. If a test was renamed or moved, say so."
fi

if [ "$review" -gt 0 ]; then
  echo "## Worth a look"
  echo
  section "Forced try or cast in tests or previews" "$TMP/r-forced-tests.txt" "Allowed in tests and previews. A failure here crashes the test run or the preview, so a thrown error is often clearer."
  section "Possible force unwraps" "$TMP/r-unwrap.txt" "Pattern match only, so expect false positives such as text inside string literals."
  section "Legacy concurrency" "$TMP/r-legacy.txt" "New code should use structured concurrency unless it bridges an old API."
  section "Unstructured tasks" "$TMP/r-tasks.txt" "Check error handling, cancellation and whether ordering matters."
  section "Debug output" "$TMP/r-debug.txt" "Use the project logger, or remove."
  section "TODO, FIXME, HACK" "$TMP/r-todo.txt" "Finish it, or move it to the Follow-ups list in the report."
  section "fatalError and preconditionFailure" "$TMP/r-fatal.txt" "Confirm this state is truly unreachable."
  section "Sleeps" "$TMP/r-sleep.txt" "In tests this makes them slow and flaky. Inject a clock or await the real condition."
  section "Possible secrets in source" "$TMP/r-secrets.txt" "Secrets belong in the Keychain or in configuration that the repository does not track, not in source. In the report, name the file and line only, never the value."
  section "Possible secrets in .env and .xcconfig files" "$TMP/r-conf-secrets.txt" "Real keys belong in a file that git ignores, in CI secrets or in the Keychain. Confirm each file is ignored or holds only placeholders. In the report, name the file and line only, never the value."
fi

if [ "$filenotes" -gt 0 ]; then
  echo "## File notes"
  echo
  section "Files with @Model types changed or removed" "$TMP/f-models.txt" "If a stored property, relationship or attribute changed and the store has shipped, this needs a new schema version and a migration test."
  section "Sensitive files changed" "$TMP/f-sensitive.txt" "Project, signing, privacy, dependency and CI files. Confirm each change was intended and is named in the plan."
fi

if [ "$blockers" -eq 0 ] && [ "$review" -eq 0 ] && [ "$filenotes" -eq 0 ]; then
  if [ $((filtered + skipped)) -gt 0 ]; then
    echo "No flags in the files the audit could read. $((filtered + skipped)) changed file(s) were not audited, so check them by hand before reporting a clean result. Still read the diff top to bottom: this script only knows patterns."
  else
    echo "No flags. Still read the diff top to bottom: this script only knows patterns."
  fi
  echo
fi

if [ "$STRICT" = "1" ] && [ "$blockers" -gt 0 ]; then
  exit 1
fi
exit 0
