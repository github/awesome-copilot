# Verifying a Pester migration

The other references say what to change. This one says how to know you changed it correctly, and it
is the part that goes wrong quietly.

Everything here was measured while migrating eleven public PowerShell repositories from Pester 4 to
Pester 6 in December 2026. Where a number appears, it came from a run, not from reasoning.

## Green is not evidence

The obvious way to check a migration is to run the suite and look at the result. That check misses
the worst outcome, because **a suite can lose most of its tests and stay green**.

Two repositories, the same root cause, opposite symptoms:

| | one repository | another |
|---|---|---|
| Pester 4 | 413 tests, green | 1382 tests, 1365 passed |
| Pester 6, nothing changed | **138 tests, still green** | 1360 tests, **14 passed** |
| what a maintainer sees | nothing wrong | everything on fire |

The first suite built its `-TestCases` data in `BeforeAll`, so during Discovery the data was empty
and three quarters of the tests were never created. Nothing failed. Nothing warned. The pipeline was
green with 275 tests missing.

The second suite kept its tests and failed their bodies, which is loud and therefore safe.

So the baseline is not a pass/fail count. **The baseline is the list of test names.**

## Record names, compare names

Run the suite on the old version and write one row per test, then do the same after the migration and
compare the two sets. Totals agreeing means nothing: one repository went from 1382 tests to 1383 and
had zero changed results, and another went from 32,391 to 32,391 while a bug in the comparison hid
behind the matching total.

```powershell
# Run this twice: once on the old version, once on the new one, in separate processes.
# Running two Pester majors in one process loses tests (1386 became 859 in one measurement).
param([string]$PesterVersion, [string]$Path, [string]$OutFile)

Get-Module Pester | Remove-Module -Force -ErrorAction Ignore
Import-Module Pester -RequiredVersion $PesterVersion -Force

if ([version]$PesterVersion -lt [version]'5.0.0') {
    $result = Invoke-Pester -Path $Path -PassThru -Show None
    $rows = foreach ($test in $result.TestResult) {
        # Pester 4 joins NESTED Context names into one string with a backslash
        # ($contexts -join '\' in AddTestResult, Functions/PesterState.ps1 at tag 4.10.1), so
        # split it back out or every nested test compares as removed and added.
        $chain = @($test.Describe) + ($test.Context -split '\\') + @($test.Name) |
            Where-Object { $_ }
        [pscustomobject]@{ Path = ($chain -join ' > '); Result = $test.Result }
    }
}
else {
    $configuration = New-PesterConfiguration
    $configuration.Run.Path = $Path
    $configuration.Run.PassThru = $true
    $configuration.Output.Verbosity = 'None'
    $result = Invoke-Pester -Configuration $configuration

    $rows = foreach ($test in $result.Tests) {
        # Block.Path holds names AS WRITTEN, so a templated block name compares as the literal
        # '<File.BaseName>' and never matches the old run. Walk the parents for ExpandedName and
        # stop before the root block, which is the one with no parent.
        $chain = @()
        $block = $test.Block
        while ($block -and $block.Parent) { $chain = @($block.ExpandedName) + $chain; $block = $block.Parent }
        [pscustomobject]@{ Path = ((@($chain) + $test.ExpandedName) -join ' > '); Result = $test.Result }
    }
}

# -Encoding matters across editions: Windows PowerShell 5.1 writes ASCII by default and
# PowerShell 7 writes UTF-8, so a baseline captured in 5.1 and compared against a pwsh run
# reports every non-ASCII test name as removed and added.
$rows | Export-Csv -Path $OutFile -NoTypeInformation -Encoding UTF8
```

Then report three numbers, not one:

A test name is not unique. The same `Describe`/`Context`/`It` names appear in more than one file,
and `-ForEach` cases without a template in the name produce several tests with identical names. Keyed
by name alone, those rows overwrite each other, and losing one of them still reports `0, 0, 0`. Count
the occurrences and key by name plus occurrence number:

```powershell
function Read-Rows ([string] $File) {
    $seen = @{}
    Import-Csv $File -Encoding UTF8 | ForEach-Object {
        $n = 1 + [int] $seen[$_.Path]
        $seen[$_.Path] = $n
        [pscustomobject]@{ Key = "$($_.Path)#$n"; Result = $_.Result }
    }
}

$before = @{}; Read-Rows .\before.csv | ForEach-Object { $before[$_.Key] = $_.Result }
$after = @{}; Read-Rows .\after.csv | ForEach-Object { $after[$_.Key] = $_.Result }

'tests only in the old run: ' + @($before.Keys | Where-Object { -not $after.ContainsKey($_) }).Count
'tests only in the new run: ' + @($after.Keys | Where-Object { -not $before.ContainsKey($_) }).Count
'tests in both whose result changed: ' + @($before.Keys |
    Where-Object { $after.ContainsKey($_) -and $before[$_] -ne $after[$_] }).Count
```

Check that the row counts survive the keying, so a mistake in the comparison cannot look like a
clean result:

```powershell
"rows: $((Import-Csv .\before.csv -Encoding UTF8).Count) before, $((Import-Csv .\after.csv -Encoding UTF8).Count) after"
"keys: $($before.Count) before, $($after.Count) after"
```

A finished migration reports `0`, `0`, `0`, or explains every row that is not zero. Two things that
legitimately show up in the first column:

- Pester 4 collapses a block whose setup threw into one synthetic entry named
  `Error occurred in Describe block`. Pester 6 reports the individual tests instead, so 15 such
  entries became 108 real tests in one repository, all failing for the same pre-existing reason.
- A test name that embeds an absolute path cannot match between two checkouts. Normalise the root
  out before comparing.

## Keep the baseline in its own checkout

Measure the old version from a second, pristine working copy:

```
git worktree add ../<repo>-trees/baseline --detach origin/main
```

A measurement script with a fixed output path will eventually be pointed at the wrong tree. In one
case the baseline was overwritten by re-running it against the half-migrated files, and the result
(972 tests, 439 failures) read like a discovery rather than a mistake for a minute.

## Convert the CI gate, not just the invocation

When the `Invoke-Pester` call becomes a configuration object, the build's failure check has to be
converted too, and it is easy to carry over unchanged:

```powershell
if ($result.FailedCount -gt 0) { throw 'tests failed' }
```

`FailedCount` counts tests that ran and failed. Measured on Pester 5.3.3, 5.9.1 and 6.2.0:

| what happened | Result | FailedCount | FailedBlocksCount | FailedContainersCount | does that gate fire? |
|---|---|---|---|---|---|
| a test file that does not parse | `Failed` | 0 | 0 | 1 | **no** |
| an `AfterAll` that throws | `Failed` | 0 | 1 | 0 | **no** |
| a `BeforeAll` that throws | `Failed` | 1 | 1 | 0 | yes |
| passed + `-Skip` + `Set-ItResult -Inconclusive` | `Passed` | 0 | 0 | 0 | no, correctly |

So a syntax error in a test file turns the build green, and so does a failing teardown. The NUnit
file the run writes says `total="0" errors="1" failures="0"` for the first row, so the test report
agrees that nothing failed.

Gate on `Result` instead, which covers all four rows:

```powershell
if ('Passed' -ne $result.Result) {
    throw "Pester run result was '$($result.Result)', with $($result.FailedCount) failed tests."
}
```

Use `throw`, not `Write-Error`. `Write-Error` is non-terminating, so the script carries on past the
gate and still exits 0 unless the caller happens to have `$ErrorActionPreference = 'Stop'`. A gate
that depends on the caller's preference is the same green build in a new place.

`Result` stays `Passed` when tests are skipped or inconclusive, so this does not newly fail a suite
that uses `-Skip` or `Set-ItResult`. Summing `FailedCount + FailedBlocksCount + FailedContainersCount`
is equally correct if you prefer a count.

This gate was wrong in seven of the eleven repositories, including one maintained by the Pester
project itself, and including one whose migration was done carefully by two other people who read
the release notes. Nothing about `FailedCount` looks wrong, and no error message mentions it.

## The Discovery pass runs your code, so an unmocked command runs for real

"Variables do not leak from Discovery into the test" understates what happens. The Discovery pass
**executes** whatever sits in a `Describe` or `Context` body, and `Mock` has not taken effect yet, so
the real command runs.

```powershell
function Get-RealThing {
    Add-Content -Path $env:REAL_CALL_LOG -Value 'the real Get-RealThing ran'
    'REAL'
}

Describe 'describe level mock' {
    Mock Get-RealThing { 'MOCKED' }

    Context 'calls the function in the context body' {
        $value = Get-RealThing

        It 'sees the mocked value' { $value | Should -Be 'MOCKED' }
    }
}
```

```
Pester 4.10.1   real calls: 0   test Passed
Pester 6.2.0    real calls: 1   test Failed, "Expected 'MOCKED', but got $null."
```

Two consequences, and the second is the one to care about. The value never reaches the `It`, and the
real command ran once, unmocked. In one repository the real commands were `Get-Service`,
`Get-CimInstance`, `Get-NetAdapterBinding` and registry reads under `HKLM:`; on a machine without
them the file threw and 740 tests were never discovered, which is lucky, because on Windows nothing
would have thrown and the Discovery pass would simply have queried the real machine.

**Before migrating a suite, find out what it does when the mocks are not in place.**

## Moving a mock's scope can stop it intercepting

`-ModuleName` on `Mock` is good advice in general and a sharp edge during a migration: it scopes the
mock to callers **inside** the module, so a call made from the test reaches the real command.

In one suite, which invokes every documented example of every command with that command mocked,
adding `-ModuleName` to get past an unrelated error made the real commands run. The module had 42
commands whose names begin `Remove-`, `Clear-`, `Reset-`, `Stop-`, `Disable-`, `Uninstall-`,
`Rename-` or `Set-`. It deleted the folder the tests live in.

There is no error that says "your mock no longer covers this call". The failures change shape and
the machine starts doing work. When a change makes a failing test pass, read the new error before
believing it: in that case the message moved from `Unable to find type [SomeEnum]` to
`Cannot bind argument to parameter 'Uri' because it is an empty string`, and the second message was
the real command talking.

Work in a git worktree, and commit the migration in progress before running the suite again. A
worktree turns this into one `git checkout --`; it does not protect uncommitted work.

## Symptoms that are hard to connect to their cause

| What you see | What it is |
|---|---|
| Every test in a file fails on an assertion that cannot be false | A variable from a block body is `$null` in the test, and `$null -contains $null` is `$true`, so a `if ($analysis.RuleName -contains $rule)` branch runs for every test. One 41-line file produced 24,000 failures this way. |
| The test count drops and some blocks are simply absent | `InModuleScope` resolves the module during Discovery. If the `Import-Module` moved into `BeforeAll`, the blocks after it are never discovered. One suite went from 15 tests to 7 with no error naming the cause. |
| A few tests disappear after converting a generator | `foreach ($x in $null)` runs zero times; `$null \| ForEach-Object { }` runs once with `$_` as `$null`. Converting a pipeline generator to a `foreach` statement silently drops the tests for every empty input. Wrap the enumeration in `@()` to keep parity. |
| A test that cleaned up after its neighbours stops cleaning up | A statement between two `Describe` blocks is teardown for the block above it, not setup for the block below. It belongs in an `AfterAll` on the block whose tests dirty the state; putting it in the next block's `BeforeAll` looks equivalent and leaves everything after that block dirty. |
| `The term '$/w:t' is not recognized as a name of a cmdlet` | Markup in a test name. Pester 5+ reads `<...>` in a block or test name as a data template, so `It 'outputs "<w:p>[..]</w:p>"'` becomes two tokens: `<w:p>` renders as `$null` and the test **passes under a silently wrong name**, and `</w:p>` does not parse and fails. Escape both brackets with a backtick, and note that a double quoted name needs two backticks because the backtick is also PowerShell's escape. |
| Tests whose names come from data keep their angle brackets | Expansion is a single pass over the name **as written**, so a `<Key>` whose value contains `<Element>` is not re-scanned. Only literal markup in the source is a problem. |

## Two things that do work, and are worth knowing

- `BeforeAll { Set-StrictMode -Version Latest }` reaches the test bodies, so a suite that set strict
  mode in a `Context` body keeps it by moving that one line into `BeforeAll`. Measured: an undefined
  variable throws inside the `It`.
- A `BeforeAll` placed directly inside a file-level `InModuleScope` runs before every inner
  `Describe`'s own `BeforeAll`, which is a convenient place for fixtures shared by a whole file.

## Asking which Pester you have is not free

A build script that branches on the installed version is a reasonable alternative to pinning, and
this probe is not read only:

```powershell
if (Get-Command -Name New-PesterConfiguration -ErrorAction SilentlyContinue) { }
```

`Get-Command` searches the installed modules and **auto-loads the newest Pester next to the one the
script imported on purpose**:

```
after Import-Module Pester -RequiredVersion 4.10.1 :  loaded 4.10.1          Invoke-Pester is 4.10.1
after the Get-Command probe                        :  loaded 4.10.1 and 6.2.0  Invoke-Pester is 6.2.0
```

A `1 | Should Be 1` test then fails. Ask the module you loaded instead, both of which leave the
session alone:

```powershell
(Get-Module Pester).Version.Major -ge 5
(Get-Module Pester).ExportedCommands.ContainsKey('New-PesterConfiguration')
```

## Checklist

- [ ] Baseline is a list of test **names and results**, captured from a pristine checkout.
- [ ] After the migration, the comparison reports tests only in the old run, tests only in the new
      run, and tests whose result changed, and every non-zero number is explained.
- [ ] Each Pester major was measured in its own process.
- [ ] The CI gate reads `Result`, not `FailedCount` alone.
- [ ] What the suite does with its mocks removed is known before it is run anywhere that matters.
- [ ] The work is in a worktree and committed before each run of a suite that can write or delete.
