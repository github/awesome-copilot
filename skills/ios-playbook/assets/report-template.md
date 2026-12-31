Changed:
  1. <slice: what changed, one line>
  2. <slice>

Evidence:
  1 Build: <scheme, destination>: exit <code>, <new warnings in touched files or "none">
  2 Tests: <target or suite>: <N> executed, <N> failed
  3 New test: <name> failed before the change (<message>), passes after
  4 Migration: <test name>, <from version> to <to version>, <what was asserted>
  5 Concurrency: <new diagnostics or "none">, Thread Sanitizer on <suites>: <result>
  6 UI walk: <what was walked, under which conditions>
  7 Previews: <compile | rendered for which views>
  8 Diff audit: <N> flags, each explained below or fixed. Files it did not audit: <N>, each checked by hand or listed under Not verified
  9 Full suite: <N> executed, <N> failed (<same as baseline | new>)

Not verified:
  - <what could not be checked, why, and the command for the user to run>

Noticed, not fixed:
  - <problem outside the task, with file and line>

Follow-ups:
  - <decision or work for the user>
