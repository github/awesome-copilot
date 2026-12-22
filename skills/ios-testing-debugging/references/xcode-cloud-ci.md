# Xcode Cloud and CI for Apple Platforms

Use this file when the task is about Xcode Cloud workflows, `ci_scripts`, build numbers, TestFlight from CI, or running `xcodebuild` in GitHub Actions or another CI service. Sources: Apple's "Writing custom build scripts", "Environment variable reference" and "Making dependencies available to Xcode Cloud".

## Rules

- Commit `Package.resolved`. Xcode Cloud does not resolve packages automatically. It reads `YourApp.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved` (or the workspace's own `xcshareddata/swiftpm/Package.resolved`). Never put it in `.gitignore`, and never force automatic resolution in a script, which Apple says gives undefined behavior.
- Keep CI logic in scripts in the repo, not in clicks you can't review. Workflow settings (start conditions, actions, post-actions) live in App Store Connect or Xcode; anything else goes in `ci_scripts`.
- Make every script fail loudly. Start with `set -euo pipefail` (zsh or bash). A nonzero exit fails the build, and that is what you want.
- No `sudo`. Install tools with Homebrew, which the build machine has.
- Secrets come from workflow environment variables marked Secret. Never commit them, never `echo` them.
- Pin the same Xcode version in CI that the team uses locally. Mismatches cause "works on my machine" failures, especially with macros and Swift 6 diagnostics.

## Custom build scripts (`ci_scripts`)

Put a folder named `ci_scripts` next to the `.xcodeproj` or `.xcworkspace` that the workflow builds. Xcode Cloud runs these three names from the top level of that folder:

| Script | Runs |
|---|---|
| `ci_post_clone.sh` | After the repository is cloned. Install tools, set defaults. |
| `ci_pre_xcodebuild.sh` | Before each `xcodebuild` action. Generate files, set the build number. |
| `ci_post_xcodebuild.sh` | After each `xcodebuild` action, **even if it failed**. Upload symbols, notify, collect artifacts. |

- Each script must be executable (`chmod +x`) and have a shebang. Without them Xcode Cloud runs it as `zsh <file>`.
- Files a script creates outside the repository are not available to later scripts and are deleted. Keep helper files in `ci_scripts` or in the repo.
- Name helper scripts without the `ci_` prefix (for example `ci_scripts/lib/upload.sh`) so they don't look like hooks.
- The scripts run once per action, so one workflow with Build, Test and Archive runs `ci_pre_xcodebuild.sh` three times. Branch on `CI_XCODEBUILD_ACTION`.

```sh
#!/bin/zsh
# ci_scripts/ci_pre_xcodebuild.sh
set -euo pipefail

if [[ "${CI_XCODEBUILD_ACTION:-}" == "archive" ]]; then
    # Use Xcode Cloud's build number so every TestFlight upload is unique.
    cd "$CI_PRIMARY_REPOSITORY_PATH"
    agvtool new-version -all "$CI_BUILD_NUMBER"
fi
```

```sh
#!/bin/zsh
# ci_scripts/ci_post_xcodebuild.sh
set -euo pipefail

if [[ "${CI_XCODEBUILD_EXIT_CODE:-1}" != "0" ]]; then
    echo "xcodebuild failed for $CI_XCODEBUILD_ACTION; skipping uploads"
    exit 0
fi

if [[ "$CI_XCODEBUILD_ACTION" == "archive" && -n "${CI_ARCHIVE_PATH:-}" ]]; then
    ./lib/upload-dsyms.sh "$CI_ARCHIVE_PATH/dSYMs"
fi
```

`agvtool` needs the target's Versioning System set to Apple Generic. If the project uses `CURRENT_PROJECT_VERSION` in an `.xcconfig`, write the number into that file instead.

## Environment variables you will use

Always set (every build):

| Variable | Meaning |
|---|---|
| `CI`, `CI_XCODE_CLOUD` | `TRUE` inside Xcode Cloud. Guard Xcode Cloud only code with these. |
| `CI_BUILD_NUMBER`, `CI_BUILD_ID`, `CI_BUILD_URL` | Build number (for example `42`), unique ID, link in App Store Connect. |
| `CI_COMMIT` | Commit hash being built. |
| `CI_PRIMARY_REPOSITORY_PATH` | Where the repo was cloned, for example `/Volumes/workspace/repository`. |
| `CI_WORKSPACE_PATH` | The workspace folder that holds the clone and artifacts. |
| `CI_DERIVED_DATA_PATH` | Derived data. |
| `CI_PROJECT_FILE_PATH`, `CI_XCODE_PROJECT`, `CI_XCODE_SCHEME` | Project or workspace path and name, and the scheme. |
| `CI_PRODUCT`, `CI_PRODUCT_PLATFORM`, `CI_BUNDLE_ID`, `CI_TEAM_ID` | Product name, platform (`iOS`, `macOS`, `tvOS`, `watchOS`), bundle ID, team. |
| `CI_WORKFLOW`, `CI_WORKFLOW_ID` | Workflow name and ID. Branch on the name to run steps in one workflow only. |
| `CI_START_CONDITION` | `manual`, `manual_rebuild`, `push`, `pr_open`, `pr_update` or `schedule`. |
| `CI_XCODEBUILD_ACTION` | `analyze`, `archive`, `build`, `build-for-testing` or `test-without-building`. |
| `CI_XCODEBUILD_EXIT_CODE` | Set after `xcodebuild` runs. `0` means it succeeded. |

Only for some starts or actions:

| Variable | When |
|---|---|
| `CI_BRANCH` | Branch changes. |
| `CI_TAG` | Tag changes. |
| `CI_GIT_REF` | Branch or tag changes, for example `refs/heads/main`. |
| `CI_PULL_REQUEST_NUMBER`, `CI_PULL_REQUEST_SOURCE_BRANCH`, `CI_PULL_REQUEST_TARGET_BRANCH`, `CI_PULL_REQUEST_HTML_URL` | Pull request changes. |
| `CI_RESULT_BUNDLE_PATH`, `CI_TEST_PLAN`, `CI_TEST_DESTINATION_DEVICE_TYPE`, `CI_TEST_DESTINATION_RUNTIME`, `CI_TEST_PRODUCTS_PATH` | Test actions. |
| `CI_ARCHIVE_PATH`, `CI_APP_STORE_SIGNED_APP_PATH`, `CI_AD_HOC_SIGNED_APP_PATH`, `CI_DEVELOPMENT_SIGNED_APP_PATH` | Archive actions. |

Use `${VAR:-}` when reading an optional variable so `set -u` doesn't stop the script.

Custom variables from the workflow's Environment section reach scripts directly. In test actions Xcode Cloud passes them to the test runner with the `TEST_RUNNER_` prefix, so the test process sees the original name. When you run `xcodebuild test` yourself, prefix variables with `TEST_RUNNER_` to get the same result.

## Workflows

- **Start conditions:** branch changes, pull request changes, tag changes, or a schedule. Use file and folder filters so a docs-only change doesn't start a build.
- **Actions:** Build, Analyze, Test, Archive, each for a scheme and platform. Test actions take a test plan and a list of simulator destinations. Run unit tests on one destination and UI tests on a small matrix.
- **Post-actions:** TestFlight internal testing, TestFlight external testing, notarization for Mac apps, and notifications (email or Slack).
- A sensible set for an app team:
  1. Pull request: Build and Test (unit tests, one simulator).
  2. `main` push: Test on a small matrix and Archive to TestFlight internal testing.
  3. Tag `release-*`: Archive, TestFlight external testing.
  4. Nightly schedule: full UI test plan and Analyze.

## Packages, macros and plugins

- Public package dependencies work with no setup. Private ones need Xcode Cloud connected to their source control provider. The first failing build's report offers the fix.
- Macros and build tool plugins need trust. On a developer Mac Xcode asks once. In CI the build fails with "must be enabled before it can be used".
  - With `xcodebuild` in another CI: pass `-skipMacroValidation` and `-skipPackagePluginValidation`.
  - In Xcode Cloud, teams commonly add these to `ci_post_clone.sh`. The keys are not documented by Apple, and the plugin key really is spelled `Validatation`:

    ```sh
    defaults write com.apple.dt.Xcode IDESkipMacroFingerprintValidation -bool YES
    defaults write com.apple.dt.Xcode IDESkipPackagePluginFingerprintValidatation -bool YES
    ```

  - Both trust every macro and plugin the build pulls in. Keep `Package.resolved` committed and review version bumps, because a pinned version is the only thing standing between CI and new code.
- CocoaPods is preinstalled in Xcode Cloud. Commit `Podfile.lock`, and run `pod install` in `ci_post_clone.sh` if `Pods/` is not committed. Carthage is not preinstalled: install it with Homebrew.

## The same build in GitHub Actions (or any CI)

```yaml
jobs:
  test:
    runs-on: macos-latest   # pick the image that ships your Xcode
    steps:
      - uses: actions/checkout@<pinned-sha>
      - name: Select Xcode
        run: sudo xcode-select -s /Applications/Xcode_<version>.app   # path from the image list
      - name: Test
        run: |
          set -o pipefail
          mkdir -p build
          xcodebuild test \
            -scheme MyApp \
            -testPlan UnitTests \
            -destination 'platform=iOS Simulator,name=<simulator from the image list>' \
            -resultBundlePath build/UnitTests.xcresult \
            -skipMacroValidation -skipPackagePluginValidation \
            -disableAutomaticPackageResolution \
            | tee build/xcodebuild.log
      - uses: actions/upload-artifact@<pinned-sha>
        if: always()
        with:
          name: test-results
          path: build/UnitTests.xcresult
```

- Check the runner's image list for the exact Xcode path and simulator names. They change with every image update; never guess them.
- `-disableAutomaticPackageResolution` gives you the same behavior as Xcode Cloud: the build uses `Package.resolved` or fails.
- Keep the `.xcresult`. Read it locally with Xcode or with `xcrun xcresulttool`.
- `set -o pipefail` matters when you pipe `xcodebuild` into `tee` or `xcbeautify`. Without it a failed build exits 0.
- For a Swift package with no app, `swift build` and `swift test` are enough on Linux or macOS.

## Checklist

- [ ] `Package.resolved` committed and up to date.
- [ ] `ci_scripts` next to the project or workspace, scripts executable, shebang, `set -euo pipefail`.
- [ ] Optional variables read with `${VAR:-}`.
- [ ] Build number comes from `CI_BUILD_NUMBER` (or the CI's run number), never hand-edited.
- [ ] Secrets in Secret environment variables only.
- [ ] `ci_post_xcodebuild.sh` checks `CI_XCODEBUILD_EXIT_CODE` before uploading.
- [ ] Macro and plugin trust handled, with the tradeoff understood.
- [ ] Pull requests run tests; archives go to TestFlight from `main` or tags only.
- [ ] Test results (`.xcresult`) kept as an artifact.
