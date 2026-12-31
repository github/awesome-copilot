#!/usr/bin/env bash
# project-facts.sh: print facts about an Apple platform project as Markdown.
#
#   project-facts.sh [path]      path defaults to the current directory
#
# Read-only. It never builds, never resolves packages and never writes into
# the project. It prints paths, names and counts, and from source and settings
# files only values of a known shape (versions, setting values, feature names),
# never a line's text, so a secret in a file cannot reach the output. Needs
# bash, find, grep, sed, awk, sort and uniq, and works with the bash 3.2 and BSD
# tools that ship with macOS. If a folder cannot be read, the output says so,
# because the lists are then incomplete.
#
# PLAYBOOK_FACTS_MAX   lines shown per list (default 12)

set -u
# Byte-wise text handling, so a file name or line that is not valid UTF-8
# is read like any other instead of being taken for binary and skipped.
export LC_ALL=C

ROOT="${1:-.}"
if [ ! -d "$ROOT" ]; then
  echo "project-facts: not a directory: $ROOT" >&2
  exit 2
fi
cd -- "$ROOT" || exit 2

MAX="${PLAYBOOK_FACTS_MAX:-12}"
TMP="$(mktemp -d 2>/dev/null || mktemp -d -t iosplaybook)"
if [ -z "$TMP" ] || [ ! -d "$TMP" ]; then
  echo "project-facts: could not make a temporary folder" >&2
  exit 2
fi
trap 'rm -rf "$TMP"' EXIT

# find_files <find expression>: paths relative to the root, build and
# dependency folders skipped. The lists are one path per line, so a path with
# a newline in it is skipped rather than split into two wrong paths, and so is
# one with the \001 character that grep_list uses to separate a path from its
# line number. A folder find cannot read is recorded, not ignored.
NL='
'
SOH="$(printf '\001')"
find_files() {
  find . \( -name .git -o -name .build -o -name DerivedData -o -name Pods \
            -o -name Carthage -o -name node_modules -o -name .swiftpm \
            -o -name xcuserdata -o -name SourcePackages -o -name "*$NL*" \
            -o -name "*$SOH*" \) -prune \
         -o "$@" -print 2>> "$TMP/find-errors.txt" | sed 's|^\./||' | sort
}

count_lines() { wc -l < "$1" | tr -d ' '; }

# Names are printed escaped, C-style, so that no control character in a name
# reaches the output and a backtick cannot end a code span: a backslash as
# \\, a backtick as \140, a tab or carriage return as \t or \r, and any other
# control character as \ooo.
AWK_ESC='BEGIN {
  for (i = 1; i < 32; i++) E[sprintf("%c", i)] = sprintf("\\%03o", i)
  E[sprintf("%c", 127)] = "\\177"
  E["\t"] = "\\t"; E["\r"] = "\\r"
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
esc_lines() { awk "$AWK_ESC"'{ print esc($0) }'; }

# show <file>: up to MAX lines as a Markdown list, then how many were left out.
show() {
  local n
  n="$(count_lines "$1")"
  if [ "$n" -eq 0 ]; then
    echo "- none found"
    return 0
  fi
  head -n "$MAX" "$1" | sed 's/^/- /'
  if [ "$n" -gt "$MAX" ]; then
    echo "- ... and $((n - MAX)) more"
  fi
}

# show_paths <file>: show for a list of paths, each one escaped.
show_paths() {
  esc_lines < "$1" > "$1.shown"
  show "$1.shown"
}

# grep_list <list file> <extended regex>: file<\001>line:text for every match.
# grep --null ends each file name with a NUL, which becomes \001 here, so a
# path that holds ":" is still split from its line number in the right place.
grep_list() {
  [ -s "$1" ] || return 0
  tr '\n' '\0' < "$1" | xargs -0 grep --null -nE -- "$2" /dev/null 2>/dev/null | tr '\0' '\001'
}

# grep_files <list file> <extended regex>: names of matching files.
grep_files() {
  [ -s "$1" ] || return 0
  tr '\n' '\0' < "$1" | xargs -0 grep -lE -- "$2" /dev/null 2>/dev/null
}

# as_refs [label]: turn grep_list's file<\001>line:text into "`file:line`", with
# the name escaped and the fixed label after it when one is given. The text is
# dropped, and a line that does not have that shape is dropped too, so no
# source text is printed.
as_refs() {
  LABEL="${1:-}" awk -F"$SOH" "$AWK_ESC"'
    NF >= 2 && $1 != "" && match($2, /^[0-9]+:/) {
      printf "`%s:%s`", esc($1), substr($2, 1, RLENGTH - 1)
      if (ENVIRON["LABEL"] != "") printf " %s", ENVIRON["LABEL"]
      printf "\n"
    }
  '
}

# Extensions are matched in any case, so App/Main.SWIFT counts as Swift.
find_files -type f -iname '*.swift' > "$TMP/swift.txt"
find_files -type f \( -name 'project.pbxproj' -o -iname '*.xcconfig' \) > "$TMP/settings.txt"
# Paths that find_files leaves out because of their name are counted, so the
# report can say the lists are incomplete.
find . \( -name .git -o -name .build -o -name DerivedData -o -name Pods \
          -o -name Carthage -o -name node_modules -o -name .swiftpm \
          -o -name xcuserdata -o -name SourcePackages \) -prune \
       -o \( -name "*$NL*" -o -name "*$SOH*" \) -print -prune 2>/dev/null \
  | grep -c '^\./' > "$TMP/odd-names.txt" || true
find_files -type f -name 'Package.swift' > "$TMP/packages.txt"
find_files -type d -name '*.xcodeproj' > "$TMP/projects.txt"
find_files -type d -name '*.xcworkspace' | grep -v '\.xcodeproj/' > "$TMP/workspaces.txt"
find_files -type f -name '*.xcscheme' | grep 'xcshareddata' > "$TMP/schemes.txt"
find_files -type f -name '*.xctestplan' > "$TMP/testplans.txt"

echo "# Project facts"
echo
echo "Root: \`$(pwd | esc_lines)\`"
echo
odd_names="$(cat "$TMP/odd-names.txt")"
if [ "${odd_names:-0}" -gt 0 ]; then
  echo "Note: $odd_names path(s) have a newline in the name, or another character that the lists cannot carry, so they are left out of the lists below. Check them by hand."
  echo
fi
if [ -s "$TMP/find-errors.txt" ]; then
  echo "Note: $(count_lines "$TMP/find-errors.txt") path(s) under the root could not be read, so the lists below may be incomplete. Check the folder permissions before relying on them."
  echo
fi

# ---------------------------------------------------------------- containers
echo "## Workspaces, projects and packages"
echo
echo "Workspaces:"
show_paths "$TMP/workspaces.txt"
echo
echo "Xcode projects:"
show_paths "$TMP/projects.txt"
echo
echo "Swift packages (Package.swift):"
show_paths "$TMP/packages.txt"
echo
for f in project.yml Project.swift Tuist.swift; do
  if [ -f "$f" ]; then
    echo "Note: \`$f\` is present, so the Xcode project is probably generated. Edit the manifest, not the project file."
    echo
  fi
done

# ------------------------------------------------------------ build settings
# setting <KEY>: each distinct value with the number of places it is set.
# A conditional setting, such as "SWIFT_VERSION[sdk=iphoneos*]" = 6.0 in a
# project file or SWIFT_VERSION[config=Release][arch=*] = 6.0 in an .xcconfig,
# is listed with its condition, since it applies only where that matches.
# A value is printed only when it is one this setting takes: a version for the
# deployment targets and SWIFT_VERSION, a device family list, or a word from
# the setting's own set. Anything else shows as "(value not shown)".
setting() {
  [ -s "$TMP/settings.txt" ] || return 0
  tr '\n' '\0' < "$TMP/settings.txt" \
    | xargs -0 grep -hE -- "^[[:space:]]*\"?$1(\[[^]]*\])*\"?[[:space:]]*=" /dev/null 2>/dev/null \
    | sed -E 's/[[:space:]]*\/\/.*$//; s/[[:space:]]*;[[:space:]]*$//' \
    | awk -v key="$1" '{
        s = $0; cond = ""
        sub(/^[[:space:]]*"?[A-Za-z0-9_]+/, "", s)
        while (substr(s, 1, 1) == "[" && (p = index(s, "]")) > 0) {
          cond = cond substr(s, 1, p); s = substr(s, p + 1)
        }
        sub(/^"?[[:space:]]*=[[:space:]]*/, "", s)
        sub(/^"/, "", s); sub(/"$/, "", s)
        if (key ~ /_DEPLOYMENT_TARGET$/ || key == "SWIFT_VERSION") ok = (s ~ /^[0-9]+([.][0-9]+)*$/)
        else if (key == "SWIFT_STRICT_CONCURRENCY") ok = (s ~ /^(minimal|targeted|complete)$/)
        else if (key == "SWIFT_DEFAULT_ACTOR_ISOLATION") ok = (s ~ /^(MainActor|nonisolated)$/)
        else if (key == "TARGETED_DEVICE_FAMILY") ok = (s ~ /^[0-9]+(,[0-9]+)*$/)
        else ok = (s ~ /^(YES|NO)$/)
        if (!ok) s = "(value not shown)"
        if (cond !~ /^(\[[A-Za-z0-9_=*.,-]*\])*$/) cond = "[condition not shown]"
        if (cond != "") s = s " for `" cond "`"
        print s
      }' \
    | sort | uniq -c | sort -rn \
    | awk '{ n = $1; $1 = ""; sub(/^ /, ""); printf "%s (%d)\n", $0, n }'
}

echo "## Build settings"
echo
if [ -s "$TMP/settings.txt" ]; then
  echo "From \`project.pbxproj\` and \`.xcconfig\` files. The number is how many build configurations set that value. More than one value usually means targets differ, so check the target you are changing."
  echo
  echo "| Setting | Values |"
  echo "|---|---|"
  found=0
  for key in IPHONEOS_DEPLOYMENT_TARGET MACOSX_DEPLOYMENT_TARGET XROS_DEPLOYMENT_TARGET \
             WATCHOS_DEPLOYMENT_TARGET TVOS_DEPLOYMENT_TARGET SWIFT_VERSION \
             SWIFT_STRICT_CONCURRENCY SWIFT_DEFAULT_ACTOR_ISOLATION \
             SWIFT_APPROACHABLE_CONCURRENCY SWIFT_TREAT_WARNINGS_AS_ERRORS \
             TARGETED_DEVICE_FAMILY; do
    vals="$(setting "$key" | paste -sd ';' - | sed 's/;/; /g')"
    if [ -n "$vals" ]; then
      printf '| `%s` | %s |\n' "$key" "$vals"
      found=1
    fi
  done
  if [ "$found" -eq 0 ]; then
    echo "| (none of the tracked settings are set explicitly) | |"
  fi
  echo
  tr '\n' '\0' < "$TMP/settings.txt" \
    | xargs -0 grep -hoE -- 'SWIFT_UPCOMING_FEATURE_[A-Z0-9_]+(\[[A-Za-z0-9_=*.,-]*\])*"?[[:space:]]*=[[:space:]]*[A-Za-z]+' /dev/null 2>/dev/null \
    | sed -E 's/"//g; s/[[:space:]]*=[[:space:]]*([A-Za-z]+)$/ = \1/; / = (YES|NO)$/!s/ = [A-Za-z]+$/ = (value not shown)/' | sort | uniq -c \
    | awk '{ n = $1; $1 = ""; sub(/^ /, ""); printf "`%s` (%d)\n", $0, n }' > "$TMP/upcoming.txt"
  echo "Upcoming feature flags:"
  show "$TMP/upcoming.txt"
  echo
  echo "Unset settings fall back to Xcode defaults. To see resolved values for one scheme: \`xcodebuild -scheme <Scheme> -showBuildSettings\`."
else
  echo "No \`project.pbxproj\` or \`.xcconfig\` found."
fi
echo

# -------------------------------------------------------------- Package.swift
# manifest_line: turn grep -n lines of a Package.swift into "- line N: what it
# sets". Each value is printed only when it has the shape that setting takes
# (a version, a platform, a language mode, a feature name). Anything else on
# the line, such as a URL or flags, is never printed.
manifest_line() {
  awk '
    # grab <text> <regex>: every match, without repeats, joined by ", ".
    function grab(s, re,   v, m) {
      v = ""
      while (match(s, re)) {
        m = substr(s, RSTART, RLENGTH)
        if (index(", " v ", ", ", " m ", ") == 0) v = v (v == "" ? "" : ", ") m
        s = substr(s, RSTART + RLENGTH)
      }
      return v
    }
    function after(s, re) { return match(s, re) ? substr(s, RSTART + RLENGTH) : "" }
    function add(label, v) { out = out (out == "" ? "" : "; ") label " " (v == "" ? "(value not shown)" : v) }
    function names(s, re,   v, m) {
      v = ""
      while (match(s, re)) {
        m = substr(s, RSTART, RLENGTH); s = substr(s, RSTART + RLENGTH)
        sub(/^[^"]*"/, "", m); sub(/".*$/, "", m)
        v = v (v == "" ? "" : ", ") m
      }
      return v
    }
    {
      n = $0; sub(/:.*$/, "", n)
      l = $0; sub(/^[0-9]+:/, "", l)
      out = ""
      if (l ~ /swift-tools-version/) {
        s = after(l, "swift-tools-version:?[[:space:]]*")
        add("tools version", match(s, /^[0-9]+([.][0-9]+)*/) ? substr(s, 1, RLENGTH) : "")
      }
      if (l ~ /platforms[[:space:]]*:|[.](iOS|macOS|visionOS|watchOS|tvOS|macCatalyst)[(]/ && l !~ /swift-tools-version/)
        add("platforms", grab(l, "[.](iOS|macOS|visionOS|watchOS|tvOS|macCatalyst)[(]([.]v[0-9_]+|\"[0-9.]+\")[)]"))
      if (l ~ /swiftLanguage(Modes|Versions|Mode[(])/)
        add("language modes", grab(after(l, "swiftLanguage(Modes|Versions|Mode)"), "[.]v[0-9][0-9_]*|[.]version[(]\"[0-9.]+\"[)]"))
      if (l ~ /defaultIsolation/)
        add("default isolation", grab(after(l, "defaultIsolation"), "MainActor[.]self|nil"))
      if (l ~ /enableUpcomingFeature/)
        add("upcoming features", names(l, "enableUpcomingFeature[(][[:space:]]*\"[A-Za-z0-9]+\""))
      if (l ~ /enableExperimentalFeature/)
        add("experimental features", names(l, "enableExperimentalFeature[(][[:space:]]*\"[A-Za-z0-9]+\""))
      if (l ~ /strictConcurrency/)
        add("strict concurrency", grab(after(l, "strictConcurrency"), "[.](complete|targeted|minimal)"))
      if (l ~ /unsafeFlags/) add("unsafe flags", "")
      if (out != "") printf "- line %s: %s\n", n, out
    }
  '
}

if [ -s "$TMP/packages.txt" ]; then
  echo "## Package manifests"
  echo
  head -n 8 "$TMP/packages.txt" | while IFS= read -r pkg; do
    echo "\`$(printf '%s\n' "$pkg" | esc_lines)\`:"
    grep -nE -- 'swift-tools-version|platforms[[:space:]]*:|\.(iOS|macOS|visionOS|watchOS|tvOS|macCatalyst)\(|swiftLanguageModes|swiftLanguageVersions|swiftLanguageMode\(|defaultIsolation|enableUpcomingFeature|enableExperimentalFeature|strictConcurrency|unsafeFlags' "$pkg" 2>/dev/null \
      | manifest_line | head -n "$MAX"
    echo
  done
  pkg_total="$(count_lines "$TMP/packages.txt")"
  if [ "$pkg_total" -gt 8 ]; then
    echo "... and $((pkg_total - 8)) more manifests not shown."
    echo
  fi
  echo "The tools version on line 1 is not the language mode. Look for \`swiftLanguageModes\` or a per-target \`.swiftLanguageMode(...)\`."
  echo
fi

# ------------------------------------------------------ schemes and test plans
echo "## Schemes and test plans"
echo
echo "Shared schemes:"
sed -E 's|.*/||; s|\.xcscheme$||' "$TMP/schemes.txt" | sort -u > "$TMP/scheme-names.txt"
show_paths "$TMP/scheme-names.txt"
echo
echo "Test plans:"
show_paths "$TMP/testplans.txt"
echo
echo "Schemes that are not shared, and package schemes, only show up in \`xcodebuild -list\`."
echo

# -------------------------------------------------------------------- sources
swift_total="$(count_lines "$TMP/swift.txt")"
echo "## Swift sources"
echo
echo "$swift_total Swift files (build and dependency folders excluded)."
echo
if [ "$swift_total" -gt 0 ]; then
  echo "| Imports | Files |"
  echo "|---|---|"
  for fw in SwiftUI UIKit AppKit SwiftData CoreData CloudKit Combine Observation Testing XCTest; do
    n="$(grep_files "$TMP/swift.txt" "^[[:space:]]*(@[A-Za-z_]+[[:space:]]+)*import[[:space:]]+$fw([[:space:]]|\$)" | wc -l | tr -d ' ')"
    if [ "$n" -gt 0 ]; then
      printf '| `%s` | %s |\n' "$fw" "$n"
    fi
  done
  echo
  echo "Both \`Testing\` and \`XCTest\` in the table means the test suite is mixed. Match the framework of the file you are adding to."
  echo
fi

# ---------------------------------------------------------------- persistence
echo "## Persistence"
echo
if [ "$swift_total" -gt 0 ]; then
  grep_list "$TMP/swift.txt" '@Model([^A-Za-z]|$)' | as_refs > "$TMP/models.txt"
  grep_list "$TMP/swift.txt" 'VersionedSchema' | as_refs > "$TMP/versioned.txt"
  grep_list "$TMP/swift.txt" 'SchemaMigrationPlan|MigrationStage\.' | as_refs > "$TMP/migration.txt"
  grep_list "$TMP/swift.txt" 'ModelContainer\(' | as_refs > "$TMP/containers.txt"
  grep_list "$TMP/swift.txt" '@ModelActor' | as_refs > "$TMP/modelactors.txt"
  grep_list "$TMP/swift.txt" 'cloudKitDatabase|NSPersistentCloudKitContainer' | as_refs > "$TMP/cloudkit.txt"
  grep_list "$TMP/swift.txt" 'NSPersistentContainer|NSManagedObjectContext' | as_refs > "$TMP/coredata.txt"

  echo "SwiftData models (\`@Model\`): $(count_lines "$TMP/models.txt")"
  show "$TMP/models.txt"
  echo
  echo "Versioned schemas:"
  show "$TMP/versioned.txt"
  echo
  echo "Migration plans and stages:"
  show "$TMP/migration.txt"
  echo
  echo "Containers created (\`ModelContainer(\`):"
  show "$TMP/containers.txt"
  echo
  echo "Model actors:"
  show "$TMP/modelactors.txt"
  echo
  echo "CloudKit:"
  show "$TMP/cloudkit.txt"
  echo
  if [ -s "$TMP/coredata.txt" ]; then
    echo "Core Data:"
    show "$TMP/coredata.txt"
    echo
  fi
  find_files -type d -name '*.xcdatamodeld' > "$TMP/datamodels.txt"
  if [ -s "$TMP/datamodels.txt" ]; then
    echo "Core Data models:"
    show_paths "$TMP/datamodels.txt"
    echo
  fi
  if [ -s "$TMP/models.txt" ] && [ ! -s "$TMP/versioned.txt" ]; then
    echo "Note: there are \`@Model\` types and no \`VersionedSchema\`. If this app has shipped, the first schema change needs a version 1 that matches the shipped models exactly."
    echo
  fi
else
  echo "- no Swift files found"
  echo
fi

# ---------------------------------------------------------------- concurrency
if [ "$swift_total" -gt 0 ]; then
  echo "## Concurrency"
  echo
  echo "| Pattern | Occurrences | Files |"
  echo "|---|---|---|"
  conc_row() {  # conc_row <label> <regex>
    local occ files
    occ="$(grep_list "$TMP/swift.txt" "$2" | wc -l | tr -d ' ')"
    files="$(grep_files "$TMP/swift.txt" "$2" | wc -l | tr -d ' ')"
    printf '| %s | %s | %s |\n' "$1" "$occ" "$files"
  }
  conc_row '`@unchecked Sendable`' '@unchecked[[:space:]]+Sendable'
  conc_row '`nonisolated(unsafe)`' 'nonisolated\(unsafe\)'
  conc_row '`@preconcurrency`' '@preconcurrency'
  conc_row '`DispatchQueue`, `OperationQueue`' 'DispatchQueue|OperationQueue'
  conc_row 'Semaphores and locks' 'DispatchSemaphore|NSLock|NSRecursiveLock|os_unfair_lock|OSAllocatedUnfairLock'
  conc_row '`Task.detached`' 'Task\.detached'
  conc_row 'Unstructured `Task {`' '(^|[^A-Za-z0-9_.])Task[[:space:]]*(\([^)]*\))?[[:space:]]*\{'
  conc_row 'Actors declared' '(^|[[:space:]])actor[[:space:]]+[A-Z]'
  conc_row '`@MainActor`' '@MainActor'
  conc_row '`try!` and `as!`' '(^|[^A-Za-z0-9_])(try|as)!'
  echo
  {
    grep_list "$TMP/swift.txt" '@unchecked[[:space:]]+Sendable' | as_refs '`@unchecked Sendable`'
    grep_list "$TMP/swift.txt" 'nonisolated\(unsafe\)' | as_refs '`nonisolated(unsafe)`'
    grep_list "$TMP/swift.txt" '@preconcurrency' | as_refs '`@preconcurrency`'
  } > "$TMP/hatches.txt"
  echo "Escape hatches (each one is a place the compiler was told to stop checking):"
  show "$TMP/hatches.txt"
  echo
fi

# ---------------------------------------------------------------------- tests
find_files -type d \( -name '*Tests' -o -name '*UITests' \) > "$TMP/testdirs.txt"
echo "## Tests"
echo
echo "Test folders:"
show_paths "$TMP/testdirs.txt"
echo

# -------------------------------------------------------------------- tooling
echo "## Tooling and instruction files"
echo
tool_row() {  # tool_row <path> <meaning>
  if [ -e "$1" ]; then
    printf -- '- `%s`: %s\n' "$1" "$2"
  fi
}
{
  tool_row ".swiftlint.yml" "SwiftLint"
  tool_row ".swiftformat" "SwiftFormat"
  tool_row ".swift-format" "swift-format"
  tool_row "Makefile" "check it for build and test targets"
  tool_row "fastlane/Fastfile" "fastlane lanes"
  tool_row "project.yml" "XcodeGen manifest"
  tool_row "Project.swift" "Tuist manifest"
  tool_row "Podfile" "CocoaPods"
  tool_row "Cartfile" "Carthage"
  tool_row "Mintfile" "Mint"
  tool_row ".github/workflows" "GitHub Actions, often the most reliable source of build commands"
  tool_row ".gitlab-ci.yml" "GitLab CI"
  tool_row "ci_scripts" "Xcode Cloud scripts"
  tool_row ".mcp.json" "project MCP servers"
  tool_row "CLAUDE.md" "agent instructions"
  tool_row "AGENTS.md" "agent instructions"
  tool_row ".github/copilot-instructions.md" "agent instructions"
  tool_row ".playbook/repo-map.md" "repo map, read it first"
  tool_row ".playbook/risk-map.md" "risk map, read it first"
} > "$TMP/tooling.txt"
if [ -s "$TMP/tooling.txt" ]; then
  cat "$TMP/tooling.txt"
else
  echo "- none of the usual files found"
fi
echo

# ------------------------------------------------------------------------ git
# Git can start programs that a user's or repository's config names. No git
# call here starts one: the hooks folder is set to none and nothing writes the
# index, so no hook fires; fsmonitor and the pager are off; every clean and
# process filter (Git LFS, git-crypt and others) is turned off by no_filters;
# submodules' working trees are not checked, so git never runs inside one; and
# a partial clone downloads nothing (GIT_NO_LAZY_FETCH, honored by git 2.44 and
# later; with an older git, git status is not run in a partial clone).
export GIT_OPTIONAL_LOCKS=0
export GIT_NO_LAZY_FETCH=1
G() {
  git --no-pager -c core.hooksPath=/dev/null -c core.fsmonitor=false \
      -c diff.autoRefreshIndex=false -c color.ui=false "$@"
}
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
# old_partial_clone: true in a partial clone when git is older than 2.44,
# which would download a missing object instead of failing.
old_partial_clone() {
  local v major minor
  [ -n "$(G config --get extensions.partialClone 2>/dev/null)" ] ||
    G config --bool --get-regexp '^remote\..+\.promisor$' 2>/dev/null | grep -q ' true$' ||
    return 1
  v="$(G version 2>/dev/null | sed -n 's/^git version \([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p')"
  [ -n "$v" ] || return 0
  major="${v% *}"; minor="${v#* }"
  [ "$major" -lt 2 ] || { [ "$major" -eq 2 ] && [ "$minor" -lt 44 ]; }
}
if G rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "## Git"
  echo
  echo "- Branch: \`$(G branch --show-current 2>/dev/null)\`"
  if ! no_filters; then
    echo "- Uncommitted changes: unknown, a git filter in the config could not be turned off"
  elif old_partial_clone; then
    echo "- Uncommitted changes: unknown, this partial clone could download missing files with this git (2.44 or later is needed)"
  elif G status --porcelain -z --ignore-submodules=dirty > "$TMP/status.z" 2>/dev/null; then
    # One entry per change. A rename or copy is followed by its old path, which
    # is skipped. Untracked entries (??) are not compared, so no filter applies.
    tr '\n\0' '\001\n' < "$TMP/status.z" | awk '
      skip { skip = 0; next }
      { xy = substr($0, 1, 2) }
      xy ~ /[RC]/ { skip = 1 }
      { print xy "\t" substr($0, 4) }
    ' > "$TMP/status.txt"
    : > "$TMP/status-filtered.txt"
    if [ -s "$TMP/filters.txt" ]; then
      awk -F'\t' '$1 != "??" { print $2 }' "$TMP/status.txt" | tr '\n\001' '\0\n' > "$TMP/status-paths.z"
      if [ -s "$TMP/status-paths.z" ] &&
         G check-attr -z --stdin filter < "$TMP/status-paths.z" > "$TMP/status-attr.z" 2>/dev/null; then
        tr '\n\0' '\001\n' < "$TMP/status-attr.z" | awk '
          NR == FNR { off[$0] = 1; next }
          FNR % 3 == 1 { p = $0 }
          FNR % 3 == 0 && ($0 in off) { print p }
        ' "$TMP/filters.txt" - > "$TMP/status-filtered.txt"
      fi
    fi
    total="$(grep -c '' < "$TMP/status.txt")"
    filtered="$(grep -c '' < "$TMP/status-filtered.txt")"
    if [ "$filtered" -gt 0 ]; then
      echo "- Uncommitted changes: $((total - filtered)) files, and $filtered more use a git filter, such as Git LFS, and may not have changed (no filter is run, so they cannot be compared)"
    else
      echo "- Uncommitted changes: $total files"
    fi
  else
    echo "- Uncommitted changes: unknown, \`git status\` failed"
  fi
  tags="$(G tag --sort=-creatordate 2>/dev/null | head -n 5 | paste -sd ',' - | sed 's/,/, /g')"
  if [ -n "$tags" ]; then
    echo "- Latest tags: $tags (release tags are evidence that a store has shipped)"
  else
    echo "- No tags. That is not proof the app has not shipped, so ask."
  fi
  echo
fi

echo "## Next"
echo
echo "- \`xcodebuild -list\` for every scheme, then \`xcodebuild -scheme <Scheme> -showdestinations\`."
echo "- Build once and run the unit tests to take a baseline before the first edit."
