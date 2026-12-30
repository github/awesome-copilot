#!/usr/bin/env bash
# diff-audit.sh: list things worth a second look in the current Swift diff.
#
#   diff-audit.sh            working tree (staged, unstaged, untracked) against HEAD
#   diff-audit.sh <base>     everything since the merge base with <base>, plus the working tree
#
# Read-only. Prints Markdown with file and line for each hit. It is a list for
# a reviewer, not a verdict: explain each hit in the report or fix it. A line
# that may hold a secret is listed by file and line only, never its text.
# Works with the bash 3.2 and BSD tools that ship with macOS.
#
# PLAYBOOK_AUDIT_MAX      hits shown per rule (default 15)
# PLAYBOOK_AUDIT_STRICT   set to 1 to exit 1 when a blocker is found

set -u

MAX="${PLAYBOOK_AUDIT_MAX:-15}"
STRICT="${PLAYBOOK_AUDIT_STRICT:-0}"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "diff-audit: not inside a git repository" >&2
  exit 2
fi
cd "$(git rev-parse --show-toplevel)" || exit 2

EMPTY_TREE="4b825dc642cb6eb9a060e54bf8d69288fbee4904"
if [ -n "${1:-}" ]; then
  BASE="$(git merge-base "$1" HEAD 2>/dev/null)"
  if [ -z "$BASE" ]; then
    echo "diff-audit: cannot find a merge base with '$1'" >&2
    exit 2
  fi
  BASE_LABEL="merge base with $1 ($(git rev-parse --short "$BASE"))"
elif git rev-parse --verify -q HEAD >/dev/null 2>&1; then
  BASE="HEAD"
  BASE_LABEL="HEAD ($(git rev-parse --short HEAD))"
else
  BASE="$EMPTY_TREE"
  BASE_LABEL="empty tree (no commits yet)"
fi

TMP="$(mktemp -d 2>/dev/null || mktemp -d -t iosplaybook)"
trap 'rm -rf "$TMP"' EXIT

count_lines() { wc -l < "$1" | tr -d ' '; }

# ------------------------------------------------------------- collect the diff
git -c core.quotePath=false diff --no-color --no-ext-diff -U0 "$BASE" -- . > "$TMP/diff.txt" 2>/dev/null
# The changed Swift files again with every line as context, so the secret
# redaction can follow a multi-line literal across lines this change kept.
git -c core.quotePath=false diff --no-color --no-ext-diff -U1000000 "$BASE" -- '*.swift' > "$TMP/diff-full.txt" 2>/dev/null
git -c core.quotePath=false diff --name-only "$BASE" -- . > "$TMP/files.txt" 2>/dev/null
git -c core.quotePath=false ls-files -o --exclude-standard > "$TMP/untracked.txt" 2>/dev/null
cat "$TMP/untracked.txt" >> "$TMP/files.txt"
sort -u "$TMP/files.txt" -o "$TMP/files.txt"

# lines.tsv: kind (A added, D removed, C an unchanged line of a changed Swift
# file) <tab> file <tab> line <tab> text. Only the redaction reads C lines.
# git ends a ---/+++ path that has a space in it with a tab, which is dropped.
awk '
  /^diff --git / { inhdr = 1; next }
  inhdr && /^--- / { old = substr($0, 5); sub(/\t$/, "", old); sub(/^a\//, "", old); next }
  inhdr && /^\+\+\+ / { new = substr($0, 5); sub(/\t$/, "", new); sub(/^b\//, "", new); next }
  /^@@ / { inhdr = 0; s = $0; sub(/^@@ -[0-9,]+ \+/, "", s); line = s + 0; next }
  inhdr { next }
  /^\+/ { printf "A\t%s\t%d\t%s\n", new, line, substr($0, 2); line++; next }
  /^-/  { printf "D\t%s\t0\t%s\n", old, substr($0, 2); next }
' "$TMP/diff.txt" > "$TMP/lines.tsv"
awk '
  /^diff --git / { inhdr = 1; next }
  inhdr && /^\+\+\+ / { new = substr($0, 5); sub(/\t$/, "", new); sub(/^b\//, "", new); next }
  /^@@ / { inhdr = 0; s = $0; sub(/^@@ -[0-9,]+ \+/, "", s); line = s + 0; next }
  inhdr { next }
  /^ / && new ~ /\.swift$/ { printf "C\t%s\t%d\t%s\n", new, line, substr($0, 2); line++; next }
  /^\+/ { line++; next }
' "$TMP/diff-full.txt" >> "$TMP/lines.tsv"
LC_ALL=C sort -t "$(printf '\t')" -k2,2 -k3,3n -s "$TMP/lines.tsv" -o "$TMP/lines.tsv"

# Untracked Swift files count as fully added.
# A symlink is skipped, because it can point outside the repository.
grep -E '\.swift$' "$TMP/untracked.txt" 2>/dev/null | while IFS= read -r f; do
  [ -L "$f" ] && continue
  [ -f "$f" ] || continue
  awk -v f="$f" '{ printf "A\t%s\t%d\t%s\n", f, NR, $0 }' "$f"
done >> "$TMP/lines.tsv"

# The source text is everything after the third tab, so tabs inside the code
# (tab indentation included) are kept.
AWK_CODE='function code(s) { sub(/^[^\t]*\t/, "", s); sub(/^[^\t]*\t/, "", s); sub(/^[^\t]*\t/, "", s); return s }'

# Lines that may hold a credential are listed by file and line only, so a value
# never reaches the output, a log or a model. Key names are matched in lower case
# after tolower(), so API_KEY, apiKey and Api_Key all count. A line is hidden when:
#   - it names a secret anywhere (a declaration, a dictionary key, an "ENV=" string),
#     even when the name is not one (tokenizer, URLCredential): the file and line
#     are still listed, so nothing is lost,
#   - it holds a value shaped like a known credential (a PEM private key, an AWS,
#     GitHub, Slack, Stripe, OpenAI-style or Google key, a Slack webhook, a JWT, a
#     bearer token, or a long quoted run of base64 or hex),
#   - it continues a multi-line string literal that a secret-named line opened, or
#   - it continues an expression that a secret-named line started: a value after
#     "=" or ":", a "=" that starts the next line, a "+" or "??" at the end of a
#     line or the start of the next, or an open "(" or "[", until the expression
#     ends, past comments of either kind, or the body of a secret declared with
#     braces (a computed property, a closure or a function named after a secret
#     that returns a value) to its "}", with the "{" on the same line or the next.
# The diff holds only changed lines, so a line added inside a multi-line literal
# whose opening line did not change is hidden only when it looks like a key
# itself. Long quoted runs and long base64-like runs are hidden too, so a hash
# in a string can be listed as a possible secret.
# Only added Swift lines are ever printed, and in those a quoted value with no
# spaces shows as "***", so a secret the rules above miss is still not printed.
# Other files, such as plists, .xcconfig and .env files, are listed by name only.
SECRET_KEY_RE='password|passwd|passphrase|passcode|(^|[^a-z])pwd([^a-z]|$)|secret|token|api[_-]?key|(access|private|signing|auth|client|encryption|master|session|license|account|app|consumer|subscription|service|webhook|shared[_-]?access)[_-]?key|connection[_-]?string|credential|authorization|bearer'
# The secrets rule lists a secret-named key given a literal value: let, var,
# static, typed (String, String?, String!), raw (#"..."#), multi-line ("""),
# dictionary ("apiKey": "..."), a value on the next line, "KEY=value" text and
# plist text (<key>Password</key><string>...).
# It also lists any line with a value shaped like a credential.
SECRET_DECL_RE="($SECRET_KEY_RE)"'[a-z0-9_-]*"?[[:space:]]*(:[[:space:]]*string[?!]?[[:space:]]*)?(=|:)[[:space:]]*#*"|('"$SECRET_KEY_RE"')[a-z0-9_-]*=[a-z0-9+/]|('"$SECRET_KEY_RE"')[a-z0-9_-]*</key>[[:space:]]*<string>[^<]'
SECRET_VALUE_RE='-----BEGIN [A-Z ]*PRIVATE KEY|(^|[^A-Za-z0-9])(AKIA|ASIA)[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]|gh[pousr]_[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]|github_pat_|xox[abprs]-|hooks[.]slack[.]com/services/|(sk|rk)_(live|test)_[A-Za-z0-9]|(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-]|AIza[0-9A-Za-z_-][0-9A-Za-z_-][0-9A-Za-z_-][0-9A-Za-z_-]|eyJ[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.]|[Bb]earer [A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-][A-Za-z0-9._~+/-]|[A-Za-z][A-Za-z0-9+.-]*://[^/[:space:]"@]+@|glpat-[A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-]|npm_[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]|SG[.][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-][A-Za-z0-9_-]*[.]|[Bb]asic [A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=][A-Za-z0-9+/=]'
# hidden() keeps state per file, so every awk program calls it for each added
# Swift line, in file order, before any rule decides to print.
AWK_SHOW='function longrun(t,   r, m) {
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
# ":". Each line of it is hidden until the expression ends, comments included.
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
# When a literal closes inside a continued expression or a body, hiding goes
# on until that expression or body ends.
function tqclose(   r) {
  r = strip(tqrest)
  hdepth += hdelta(r)
  hstate = hmore(r) ? 1 : 3
}
function hidden(file, line, text,   h, q, lc, t, blank, fn) {
  if (file != hf || line != hl + 1) { hstate = 0; hdepth = 0; hbrace = 0; hraw = 0 }
  if (hstate == 0) hcom = 0
  hf = file; hl = line; hcont = 0; h = 0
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
      # A secret with a body is hidden to its "}": a computed property or a
      # closure ("var apiKey: String {", "let token = { () -> String in",
      # "let key = make { seed in"), an assignment that opens a body
      # ("password = switch mode {"), and a function named after a secret that
      # returns a value ("func apiKey() -> String {"). A function that returns
      # nothing still shows its body.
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
}
# mask hides the text of every quoted value with no spaces in it, which is
# how keys and tokens look, so a secret the tracking above missed is still
# not printed. Quoted text with spaces, such as a message, is kept.
function mask(s,   out, m) {
  out = ""
  while (match(s, /"([^"\\]|\\.)*"/)) {
    m = substr(s, RSTART, RLENGTH)
    if (RLENGTH > 2 && m !~ /[[:space:]]/) m = "\"***\""
    out = out substr(s, 1, RSTART - 1) m
    s = substr(s, RSTART + RLENGTH)
  }
  if (match(s, /"[^"[:space:]]+/)) s = substr(s, 1, RSTART) "***"
  return out s
}
function show(file, line, text, h) {
  if (h) return sprintf("`%s:%d` (line not shown, it may hold a secret)", file, line)
  sub(/^[[:space:]]+/, "", text)
  return sprintf("`%s:%d` %s", file, line, substr(mask(text), 1, 140))
}'
secret_env() {  # secret_env <command...>: runs it with the secret patterns set
  SECRET_KEY_RE="$SECRET_KEY_RE" SECRET_DECL_RE="$SECRET_DECL_RE" SECRET_VALUE_RE="$SECRET_VALUE_RE" "$@"
}

# -------------------------------------------------------------------- the rules
# rule <output file> <extended regex | SECRET> [skip-comments]
# Matches added lines in Swift files and writes "`file:line` code", or only
# "`file:line`" for a line that may hold a secret. SECRET runs the secrets rule.
rule() {
  RE="$2" SKIP="${3:-yes}" secret_env awk -F'\t' "$AWK_CODE
$AWK_SHOW"'
    ($1 == "A" || $1 == "C") && $2 ~ /\.swift$/ {
      text = code($0)
      h = hidden($2, $3, text)
      if ($1 == "C") next
      if (ENVIRON["SKIP"] == "yes" && text ~ /^[[:space:]]*\/\//) next
      if (ENVIRON["RE"] == "SECRET") { if (secretdecl(text)) print show($2, $3, text, h) }
      else if (text ~ ENVIRON["RE"]) print show($2, $3, text, h)
    }
  ' "$TMP/lines.tsv" > "$1"
}

rule "$TMP/b-silencers.txt"   '@unchecked[[:space:]]+Sendable|nonisolated[(]unsafe[)]|@preconcurrency'
rule "$TMP/forced-all.txt"    'try!|[[:space:]]as![[:space:]]'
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
  f="$(printf '%s\n' "$hit" | sed -E 's/^`(.*):([0-9]+)` .*/\1/')"
  n="$(printf '%s\n' "$hit" | sed -E 's/^`(.*):([0-9]+)` .*/\2/')"
  if printf '%s\n' "$f" | grep -qE '(Tests?/|Tests?[.]swift$|Preview Content/)' \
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
rule "$TMP/r-secrets.txt"     SECRET no

# Possible force unwraps: an identifier, ")" or "]" followed by "!" that is not
# "!=". try! and as! are reported separately, so they are removed first.
secret_env awk -F'\t' "$AWK_CODE
$AWK_SHOW"'
  ($1 == "A" || $1 == "C") && $2 ~ /\.swift$/ {
    text = code($0)
    h = hidden($2, $3, text)
    if ($1 == "C") next
    if (text ~ /^[[:space:]]*\/\//) next
    probe = text
    gsub(/try!/, "try", probe)
    gsub(/as!/, "as", probe)
    if (probe ~ /[]A-Za-z0-9_)]!([^="]|$)/) print show($2, $3, text, h)
  }
' "$TMP/lines.tsv" > "$TMP/r-unwrap.txt"

# Functions removed from test files whose name does not reappear in the same
# file. A test that was only edited keeps its name, so it is not listed.
awk -F'\t' "$AWK_CODE"'
  function fname(s,   m) {
    if (match(s, /func[[:space:]]+[A-Za-z_][A-Za-z0-9_]*/)) {
      m = substr(s, RSTART, RLENGTH)
      sub(/func[[:space:]]+/, "", m)
      return m
    }
    return ""
  }
  $2 !~ /\.swift$/ { next }
  $2 !~ /Tests?\// && $2 !~ /Tests?\.swift$/ { next }
  { name = fname(code($0)); if (name == "") next }
  $1 == "A" { added[$2 SUBSEP name] = 1; next }
  $1 == "D" { removed[++count] = $2 SUBSEP name }
  END {
    for (i = 1; i <= count; i++) {
      if (!(removed[i] in added)) {
        split(removed[i], parts, SUBSEP)
        printf "`%s` func %s\n", parts[1], parts[2]
      }
    }
  }
' "$TMP/lines.tsv" > "$TMP/b-removed-tests.txt"

# Changed Swift files that declare @Model types, or did before this change.
# A deleted file, or a removed @Model line, counts too.
awk -F'\t' '$2 ~ /\.swift$/ { print $2 }' "$TMP/lines.tsv" | sort -u > "$TMP/changed-swift.txt"
awk -F'\t' "$AWK_CODE"'$2 ~ /\.swift$/ && code($0) ~ /@Model([^A-Za-z]|$)/ { print $2 }' \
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
grep -E 'project[.]pbxproj$|[.]entitlements$|Info[.]plist$|PrivacyInfo[.]xcprivacy$|[.]xcconfig$|Package[.]swift$|Package[.]resolved$|[.]xcscheme$|[.]xctestplan$|(^|/)Podfile|[.]github/workflows/|(^|/)fastlane/|ExportOptions[.]plist$' \
  "$TMP/files.txt" 2>/dev/null | sed -E 's/^(.*)$/`\1`/' > "$TMP/f-sensitive.txt"

# ---------------------------------------------------------------------- output
section() {  # section <title> <file> <advice>
  local n
  n="$(count_lines "$2")"
  [ "$n" -gt 0 ] || return 0
  echo "### $1 ($n)"
  echo
  echo "$3"
  echo
  head -n "$MAX" "$2" | sed 's/^/- /'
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

files_changed="$(count_lines "$TMP/files.txt")"
swift_changed="$(count_lines "$TMP/changed-swift.txt")"
added="$(awk -F'\t' '$1 == "A" && $2 ~ /\.swift$/' "$TMP/lines.tsv" | wc -l | tr -d ' ')"
removed="$(awk -F'\t' '$1 == "D" && $2 ~ /\.swift$/' "$TMP/lines.tsv" | wc -l | tr -d ' ')"

blockers="$(total "$TMP/b-silencers.txt" "$TMP/b-forced.txt" "$TMP/b-lint.txt" "$TMP/b-disabled.txt" "$TMP/b-removed-tests.txt")"
review="$(total "$TMP/r-forced-tests.txt" "$TMP/r-unwrap.txt" "$TMP/r-legacy.txt" "$TMP/r-tasks.txt" "$TMP/r-debug.txt" "$TMP/r-todo.txt" "$TMP/r-fatal.txt" "$TMP/r-sleep.txt" "$TMP/r-secrets.txt")"
filenotes="$(total "$TMP/f-models.txt" "$TMP/f-sensitive.txt")"

echo "# Diff audit"
echo
echo "- Compared with: $BASE_LABEL"
echo "- Files changed: $files_changed ($swift_changed Swift)"
echo "- Swift lines: +$added -$removed"
echo "- Blockers: $blockers, worth a look: $review, file notes: $filenotes"
echo

if [ "$files_changed" -eq 0 ]; then
  echo "No changes to audit."
  exit 0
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
  section "Test functions removed" "$TMP/b-removed-tests.txt" "These functions were deleted from test files and do not reappear there. If a test was renamed or moved, say so."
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
  section "Possible secrets in source" "$TMP/r-secrets.txt" "Shown by file and line only. Secrets belong in the Keychain or configuration, not in source."
fi

if [ "$filenotes" -gt 0 ]; then
  echo "## File notes"
  echo
  section "Files with @Model types changed or removed" "$TMP/f-models.txt" "If a stored property, relationship or attribute changed and the store has shipped, this needs a new schema version and a migration test."
  section "Sensitive files changed" "$TMP/f-sensitive.txt" "Project, signing, privacy, dependency and CI files. Confirm each change was intended and is named in the plan."
fi

if [ "$blockers" -eq 0 ] && [ "$review" -eq 0 ] && [ "$filenotes" -eq 0 ]; then
  echo "No flags. Still read the diff top to bottom: this script only knows patterns."
  echo
fi

if [ "$STRICT" = "1" ] && [ "$blockers" -gt 0 ]; then
  exit 1
fi
exit 0
