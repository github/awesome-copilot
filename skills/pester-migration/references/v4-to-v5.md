# Migrating Pester v4 → v5

This is the hard jump. v5 introduced a new runtime that splits a test run into two phases —
**Discovery** and **Run** — and that changes how you must *structure* tests. It is not a pure
find-and-replace. Read this whole file before editing a suite.

Official guide: https://pester.dev/docs/migrations/v4-to-v5 ·
Breaking changes: https://pester.dev/docs/migrations/breaking-changes-in-v5

---

## The one concept that explains everything: Discovery and Run

A v5+ run happens in two passes:

- **Discovery** — Pester executes each `*.Tests.ps1` file top to bottom but only to *find* tests.
  It invokes the `Describe`/`Context` script blocks to collect the tree of `It`s, evaluates `It`
  `-Name` strings and `-TestCases`/`-ForEach` data, and records `BeforeAll`/`It`/etc. script blocks
  **without running them**.
- **Run** — Pester then executes the recorded setups, tests, and teardowns with correct scoping.

**The two rules that make a suite v5-correct:**

1. Put **all** test code inside `It`, `BeforeAll`, `BeforeEach`, `AfterAll`, or `AfterEach`.
2. Put **no** test code directly in `Describe`/`Context` bodies or at the top of the file —
   unless it is meant to build tests, in which case it goes in `BeforeDiscovery`.

Code that sits loose in a `Describe` body or at file top-level runs during **Discovery**, and its
results are usually **not** available during **Run**. This is the root cause of most "it worked in
v4, it's `$null` in v5" bugs.

---

## Fix 1 — Move file setup into `BeforeAll` and use `$PSScriptRoot`

The classic v4 header dot-sources the system-under-test at file scope using
`$MyInvocation.MyCommand.Path`. Both the placement and that variable break in v5.

```powershell
# BEFORE (v4)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sut  = (Split-Path -Leaf $MyInvocation.MyCommand.Path).Replace('.Tests.', '.')
. "$here\$sut"

Describe 'Get-Cactus' {
    It 'Returns 🌵' { Get-Cactus | Should -Be '🌵' }
}
```

```powershell
# AFTER (v5+)
BeforeAll {
    # Do NOT use $MyInvocation.MyCommand.Path here.
    . $PSScriptRoot/Get-Cactus.ps1
    # or, by convention from the test file name:
    # . $PSCommandPath.Replace('.Tests.ps1', '.ps1')
}

Describe 'Get-Cactus' {
    It 'Returns 🌵' { Get-Cactus | Should -Be '🌵' }
}
```

Why `$MyInvocation.MyCommand.Path` fails: it returns the path only when evaluated directly in the
script body. Inside *any* function or script block (and `BeforeAll` is a script block) `Path` is
empty. Use `$PSScriptRoot` (the test file's directory) or `$PSCommandPath` (the test file's full
path) instead. `string.Replace('.Tests.ps1','.ps1')` is case-sensitive — keep the `.Tests.ps1`
casing exact.

> `$MyInvocation.MyCommand.Path` is fine *inside your module/product code* — the change only
> affects the test-file header pattern. See
> https://pester.dev/docs/usage/importing-tested-functions#migrating-from-pester-v4.

A `using module` or `using namespace` statement cannot come along. `using` has to be the first
statement in the file, so leave it where it is and wrap only the rest:

```powershell
using module .\..\..\Classes\MyTypes.psm1   # stays first

BeforeAll {
    Import-Module "$PSScriptRoot/../../MyModule.psm1" -Force
}
```

Moved inside `BeforeAll`, the file does not parse: `A 'using' statement must appear before any other
statements in a script`, reported as a container that did not run.

There is a community migration script that does the BeforeAll wrap for you (review its output):
https://gist.github.com/nohwnd/d488bd14ab4572f92ae77e208f476ada

---

## Fix 2 — Generate tests with `BeforeDiscovery` + `-ForEach`, not loose `foreach`

A very common v4 pattern builds tests from data with a top-level `foreach`. In v5 the data often
isn't defined at Discovery time, so no tests get generated, or the per-item variable is missing
inside `It`.

```powershell
# BROKEN in v5: $files is set in BeforeAll (Run phase), but the foreach runs in Discovery
BeforeAll { $files = Get-ChildItem *.ps1 }
foreach ($file in $files) {
    Describe "$file is correct" {
        It 'has empty line at end' { }
    }
}
```

Two things must change: build the data in `BeforeDiscovery` (so it exists during Discovery), and
pass per-item data into the test with `-ForEach`/`-TestCases` (so `It` can see it during Run):

```powershell
BeforeDiscovery {
    $files = Get-ChildItem *.ps1            # runs during Discovery
}

Describe 'script <_> is correct' -ForEach $files {
    It 'has an empty line at the end' {
        # $_ is the current file here
    }
}
```

Prefer `-ForEach` on the block/`It` over a hand-written `foreach`; it both creates the copies and
makes the current item available. Use `<_>` (or `<Name>` for hashtable items) in the name to
template per-item titles. Reference: https://pester.dev/docs/usage/data-driven-tests.

---

## Fix 2b — A function that generates tests has two rules

A helper that calls `Describe`, `Context` or `It` in its body is a common way to build similar tests,
and it still works in v5. It has to obey two rules, and breaking either one is silent.

1. **The function has to be called during Discovery**: from a `Describe`/`Context` body, from
   `BeforeDiscovery`, or at file top level. Called from `BeforeAll` it registers nothing, and the
   file reports zero tests with no error.
2. **The body of a generated `It` cannot read the function's parameters or locals.** The body runs
   later, in the Pester block's scope, where those names do not exist. The values have to travel as
   `-ForEach`/`-TestCases` data.

```powershell
# BROKEN: $Expected is a parameter of the function, and $null by the time the It body runs
function Test-Thing ($Name, $Expected) {
    It "returns $Expected for $Name" {
        Get-Thing $Name | Should -Be $Expected
    }
}

# FIXED: the values travel as data
function Test-Thing ($Name, $Expected) {
    It "returns $Expected for $Name" -ForEach @(@{ Name = $Name; Expected = $Expected }) {
        Get-Thing $Name | Should -Be $Expected
    }
}
```

Rule 2 is the dangerous one, because an assertion against `$null` often passes: `Should -Throw
-ErrorId $null` matches any error, and `Should -Be $null` passes for an empty result. An audit of one
suite found 11 tests that passed while asserting nothing. In another repository three such helpers
produced 842 failures.

To audit a suite for rule 1, find every call site of a test-generating function and check that none
of them is inside a `BeforeAll`. To audit rule 2, read each generated `It` body for names that come
from the function's own parameters rather than from `-ForEach` data or a `BeforeAll` in the block.

---

## Fix 3 — `-Skip` and `-TestCases` are evaluated during Discovery

Because filters and data are resolved during Discovery, conditions computed in `BeforeAll` are not
available yet.

```powershell
# DOES NOT skip: $isSkipped is set in BeforeAll (Run), but -Skip is read in Discovery
Describe 'd' {
    BeforeAll { $isSkipped = Get-IsSkipped }
    It 'i' -Skip:$isSkipped { }
}
```

Move cheap skip logic to file scope (it runs on every Discovery) or, better, base it on a static
global like `$IsWindows`:

```powershell
$isSkipped = -not $IsWindows
Describe 'd' {
    It 'i' -Skip:$isSkipped { }
}
```

Keep Discovery-time code cheap — it runs every time the file is discovered, which can be often.

---

## Fix 4 — Variables don't leak from Discovery into the test

> The Discovery pass does not only fail to pass values along, it **runs** what you wrote. A
> `Describe`-level `Mock` has not applied while a `Context` body executes, so a call there hits the
> real command. See
> [verifying-a-migration.md](verifying-a-migration.md#the-discovery-pass-runs-your-code-so-an-unmocked-command-runs-for-real).

Variables defined during Discovery are **not** visible in `BeforeAll/-Each`, `AfterAll/-Each`, or
`It`. If you compute something while generating tests and need it at run time, attach it to the
test via `-ForEach`/`-TestCases`. (`TestDrive` is Run-only and likewise can't be used in
`-ForEach`.)

Two more scoping surprises in the same family:

- **A variable set in one `Context` body is not visible in a sibling `Context`.** In v4 both bodies
  ran in the same scope, so the second one inherited whatever the first had assigned. In v5 each
  block has its own scope.
- **A statement between two blocks is teardown for the block above it, not setup for the one
  below.** At file top level it runs during Discovery, before any test:

  ```powershell
  Describe 'config' { It 'sets the config' { Set-Config -Uri $uri } }

  Set-Config -Uri $null   # looks like a reset before the next Describe; runs before every test

  Describe 'uses the config' { It 'reads it' { } }
  ```

  Move it into an `AfterAll` on the block whose tests dirty the state. Writing it as a `BeforeAll`
  on the following block looks equivalent and is not: anything after that block still sees the dirty
  state.

---

## Fix 5 — `Should -Throw` matches with `-like` wildcards

In v5, `Should -Throw <message>` matches the exception message with `-like`, not `.Contains()`. A
substring that used to match now needs wildcards.

```powershell
# v4: matched a substring
{ throw 'connection failed: timeout' } | Should -Throw 'timeout'
# v5+: use wildcards to match part of the message
{ throw 'connection failed: timeout' } | Should -Throw '*timeout*'
```

---

## Fix 6 — Mocks: scoping, debugging, and `InModuleScope`

- **Scope follows placement.** In v5, mocks (and their call counts) are scoped to where you put
  them — the current block/test — not the entire `Describe`/`Context`. Define the `Mock` in the
  same `BeforeAll`/`It` scope where it applies, and assert counts in that scope.
- **`Should -Invoke` counts calls in the current `It` by default.** This is the other half of moving
  the call under test into a `BeforeAll`: the call now happens in the block's setup, and the
  assertion inside the `It` sees none of it.

  ```
  Expected Invoke-BitbucketAPI in module X to be called at least 1 time, but was called 0 times
  Performed invocations:
    <none>
  ```

  Add `-Scope Context` or `-Scope Describe`, naming the block whose `BeforeAll` made the call. In one
  migrated suite this applied to all 167 converted assertions, and without it every one of them
  failed while the suite was otherwise correct.
- **`Assert-VerifiableMocks` was removed.** Use `Should -InvokeVerifiable`. (`Assert-MockCalled`
  and `Assert-VerifiableMock` still exist but are *deprecated* in v5 and **removed in v6** — prefer
  `Should -Invoke` / `Should -InvokeVerifiable` now to save a second migration. See
  [v5-to-v6.md](v5-to-v6.md).)
- **Mocks are debuggable.** v5 no longer rewrites your mock script block, so you can set
  breakpoints inside `-MockWith` and inside `-ParameterFilter`.
- **Avoid `InModuleScope` around `Describe`/`It`.** It loads the module during Discovery (slowing
  it down) and lets you test internals instead of the published surface. Prefer `-ModuleName` on
  `Mock` and on `Should -Invoke`; if you must use `InModuleScope`, keep it inside `It`. See
  https://pester.dev/docs/usage/mocking.

```powershell
# Prefer this over wrapping the whole Describe in InModuleScope
Mock Get-Internal -ModuleName MyModule { 'mocked' }
Should -Invoke Get-Internal -ModuleName MyModule -Times 1 -Exactly
```

- **A mocked call still has to bind to the real command's parameters, in a scope the test file's own
  types do not reach.** Pester generates a function that carries the real command's parameter
  metadata, and that function cannot see a PowerShell `enum` or `class` declared at test-file level.
  On v4 it worked, because the test body ran in the same scope as the declaration.

  ```
  type in body : yes, Model     <- the file level enum IS visible in the test body
  mock         : created        <- the mock IS created
  invocation   : failed: Unable to find type [LcsAssetFileType].
  ```

  Declare a real .NET type instead, which resolves in every scope:

  ```powershell
  BeforeAll {
      if (-not ([System.Management.Automation.PSTypeName]'LcsAssetFileType').Type) {
          Add-Type -TypeDefinition 'public enum LcsAssetFileType { Model = 1, Package = 10 }'
      }
  }
  ```

  Two fixes that look right and are not: adding `-ModuleName <the module>` to the `Mock`, and moving
  the call into `InModuleScope`. Both make the call bind, and both do it by running the **real**
  command. In one measured suite that deleted the folder the tests lived in.

---

## Fix 7 — `Invoke-Pester` parameters → `New-PesterConfiguration`

`Invoke-Pester`'s interface was overhauled. v5 kept a **deprecated** compatibility set so v4 calls
mostly still run (with a warning), but you should move to either the **Simple** parameters or the
**Advanced** `-Configuration` object. (v6 removes the legacy set entirely — migrate now.)

**Simple interface** (parameter → config property):

| Simple parameter | Configuration property |
|---|---|
| `-Path` | `Run.Path` |
| `-ExcludePath` | `Run.ExcludePath` |
| `-Tag` | `Filter.Tag` |
| `-ExcludeTag` | `Filter.ExcludeTag` |
| `-FullNameFilter` | `Filter.FullName` |
| `-Output` | `Output.Verbosity` |
| `-CI` | `TestResult.Enabled` + `Run.Exit` (both `$true`) |
| `-PassThru` | `Run.PassThru` |

**Legacy (v4) parameters → config:**

| v4 parameter | Configuration property |
|---|---|
| `-Script` | `Run.Path` for paths; the hashtable form becomes a container, see below |
| `-EnableExit` | `Run.Exit` |
| `-TestName` | replaced by `-FullNameFilter` / `Filter.FullName` |
| `-CodeCoverage` | `CodeCoverage.Path` (+ `CodeCoverage.Enabled = $true`) |
| `-CodeCoverageOutputFile` | `CodeCoverage.OutputPath` |
| `-CodeCoverageOutputFileEncoding` | `CodeCoverage.OutputEncoding` |
| `-CodeCoverageOutputFileFormat` | `CodeCoverage.OutputFormat` |
| `-OutputFile` | `TestResult.OutputPath` (+ `TestResult.Enabled = $true`) |
| `-OutputFormat` | `TestResult.OutputFormat` |
| `-Show` / `-Output` | `Output.Verbosity` (see mapping below) |
| `-PesterOption`, `-Strict` | ignored / not available |

`-Show` value → `Output.Verbosity`: `All`/`Default`/`Detailed` → `Detailed`; `Fails`/`Normal` →
`Normal`; `Diagnostic` → `Diagnostic`; `Minimal` → `Minimal`; `None` → `None`.

**`-Script` with `Parameters` becomes a container.** A v4 runner that passes arguments into a test
file uses the hashtable form, which has no entry in the table above because the replacement is not a
configuration property:

```powershell
# BEFORE (v4)
$pesterParm = @{ Path = $file.FullName; Parameters = @{ CommandPath = "$PSScriptRoot\..\functions" } }
Invoke-Pester -Script $pesterParm -PassThru

# AFTER (v5+)
$configuration = New-PesterConfiguration
$configuration.Run.Container = New-PesterContainer -Path $file.FullName -Data @{
    CommandPath = "$PSScriptRoot\..\functions"
}
$configuration.Run.PassThru = $true
Invoke-Pester -Configuration $configuration
```

The test file receives the values through its own `param` block exactly as before.

A hand-written runner usually needs two more changes that are not parameters at all: a per-file
report that reads `$result.TestResult` with `.Describe`/`.Context`/`.FailureMessage` has to read
`$result.Tests`, walk the block parents for the names, and take the message from
`.ErrorRecord[0].Exception.Message`; and a `ValidateSet` on its own `-Show`-style parameter still
lists the v4 values (`Passed`, `Pending`, `Describe`, `Summary`, `All`, …) where v5+ has only `None`,
`Normal`, `Detailed` and `Diagnostic`.

```powershell
# BEFORE (v4 legacy)
Invoke-Pester -Script ./tests -CodeCoverage ./src/*.ps1 `
    -OutputFile result.xml -OutputFormat NUnitXml -EnableExit

# AFTER (v5 Advanced)
$config = New-PesterConfiguration
$config.Run.Path = './tests'
$config.Run.Exit = $true
$config.CodeCoverage.Enabled = $true
$config.CodeCoverage.Path = './src'
$config.TestResult.Enabled = $true
$config.TestResult.OutputPath = 'result.xml'
$config.TestResult.OutputFormat = 'NUnitXml'
Invoke-Pester -Configuration $config
```

`-Output Diagnostic` is your best friend while migrating — it shows Discovery/Skip/Mock decisions.

---

## Fix 8 — A `$PSScriptRoot` parameter default in a `[CmdletBinding()]` test file

On **Windows PowerShell**, a test file declared with `[CmdletBinding()]` has its parameter defaults
evaluated in the scope that dot-sources it. Pester 4 **called** the test file; Pester 5 and 6
**dot-source** it from inside their own module, so a default built from `$PSScriptRoot` resolves
against the Pester module folder.

- **Symptom:** a path that points into the Pester module folder.
  ```
  The term 'C:\Users\runneradmin\Documents\WindowsPowerShell\Modules\Pester\6.3.0\Help.Exceptions.ps1'
  is not recognized as the name of a cmdlet, function, script file, or operable program.
  ```
- **Where it applies:** Windows PowerShell only, files with `[CmdletBinding()]` only, and only for a
  parameter the runner does not pass. A plain `param()` file is correct, and PowerShell 7 is correct
  in both cases, so a migration measured only on PowerShell 7 will not see it. Measured as correct on
  4.10.1 and wrong on 5.9.1, 6.3.0 and `main`, so it arrives with the v5 runtime and is not a v6
  regression. Reported as
  [pester/Pester#3130](https://github.com/pester/Pester/issues/3130).
- **Fix:** fill the value in at the top level of the file, where `$PSScriptRoot` is the file's own
  folder on both editions.
  ```powershell
  [CmdletBinding()]
  Param (
      [string] $ExceptionsFile
  )
  if (-not $ExceptionsFile) { $ExceptionsFile = "$PSScriptRoot\Help.Exceptions.ps1" }
  ```

`$PSScriptRoot` at the top of the file, inside `BeforeDiscovery` and inside `BeforeAll` is correct in
every version. Only the parameter defaults move.

---

## The new result object

The v5 result object is much richer and is what Pester uses internally. To keep a v4-era CI
pipeline working, convert it with `ConvertTo-Pester4Result`. For NUnit output use
`ConvertTo-NUnitReport`, or pass `-CI` to enable NUnit output, code coverage, and a failing exit
code in one switch. Each test's `-TestCases`/`-ForEach` item is available on the test object's
`Data` property.

---

## Other removed / changed things in v5

- **PowerShell 2** is no longer supported.
- **Legacy `Should Be`** (no dash) is removed — convert to `Should -Be` ([v3-to-v4.md](v3-to-v4.md)).
- **Gherkin** was removed — stay on Pester v4 if you need it.
- `-Output`/`-Show` reduced to `None`, `Normal`, `Detailed`, `Diagnostic`.
- `-TestName` → `-FullNameFilter`; `-Script` → `-Path` (paths only); `-PesterOption` removed.

---

## v4 → v5 checklist

- [ ] Baseline captured on v4 as one row per test name and result, from a pristine checkout, not
      as a pass/fail count ([verifying-a-migration.md](verifying-a-migration.md)).
- [ ] File import moved into `BeforeAll`; `$MyInvocation.MyCommand.Path` replaced with
      `$PSScriptRoot`/`$PSCommandPath`.
- [ ] No loose code in `Describe`/`Context` bodies or at file top-level; test-generating code moved
      to `BeforeDiscovery`.
- [ ] `foreach`-generated tests converted to `-ForEach`; per-item data passed via `-ForEach`/`-TestCases`.
- [ ] `-Skip:` conditions don't depend on `BeforeAll` variables.
- [ ] `Should -Throw` messages use `-like` wildcards (`*...*`).
- [ ] Mocks defined in the right scope; `Assert-VerifiableMocks` → `Should -InvokeVerifiable`;
      `InModuleScope` removed from around `Describe`/`It` in favor of `-ModuleName`.
- [ ] `Invoke-Pester` call converted to Simple params or `New-PesterConfiguration`; a `-Script`
      hashtable with `Parameters` converted to `New-PesterContainer -Data`.
- [ ] Test files with `[CmdletBinding()]` do not build a parameter default from `$PSScriptRoot`.
- [ ] New run compared against the baseline test by test: tests only in the old run, tests only in
      the new run, and changed results, with every non-zero number explained.
- [ ] The build's failure check reads `Result`, not `FailedCount` alone, which stays at 0 when a test
      file does not parse and when an `AfterAll` throws.
- [ ] Suite green on v5 with `-Output Detailed`; diff reviewed; committed.
