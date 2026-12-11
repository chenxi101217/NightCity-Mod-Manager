# 3.0.0-beta.6 · Public beta

**Beta 6** — AI-assisted C++ source ports with review, compiler diagnostics, native loader checks and optional repository discovery.

**Beta 5** — Register matching Mac releases once, reuse standalone plugins across mods, and package flat archive-only releases.

**Beta 4** — The default build stops when native components are missing. Paired native plugins can be reused from the same ZIP after architecture, signature and export checks.

**Beta 3** — Mac ports now starts with the bundled kit and shows custom kits in Advanced options. History includes the game-relative paths affected by each transaction. The user guides cover GitHub connectivity for first-time setup in mainland China.

**Runtime** — Apple Silicon, macOS 26+. The standalone app bundles Python. Regular mod installation requires neither Xcode nor a separate Python installation.

**First-time setup** — Steam Mac 2.5.0 users can install the pinned redscript and RED4ext framework releases from the app, including ArchiveXL, Codeware and TweakXL. Setup checks the game UUID and both archive hashes before game changes. History can restore the original executable. Wrapped ZIPs are normalized during conversion. Conflicting tweaks stop the build. Incomplete ports are marked and excluded from installation.

**Also included** — English and Simplified Chinese across the interface, backend messages and CLI command descriptions. Drag ZIPs into the library, copy a game check report and switch trusted port kits. Previews and diagnostics preserve the installed-version baseline. The install plan is checked again under the transaction lock. Restored game launch dispatch for both editions.

**Bundled content** — The public package includes the NightCityCheck loader-check project. The port engine accepts separate source kits. The desktop enhanced edition has a different bundled adapter.

**Verification** — Temporary game directories cover scanning, language selection, backup and replacement, install, rollback, reset and stale plans. Native launcher dispatch is tested with a substituted process. Local native game checks and a sample dylib loader check are separate from gameplay testing.

## AI port verification

A local LM Studio model ported a small Windows C++ plugin that returns the process ID. After review, the generated source compiled with Apple clang++, passed the native RED4ext checker, and returned the actual host process ID when called. The resulting ZIP installed and rolled back in a disposable game directory. Cloud request formatting and key handling were tested with a simulated response. Live DeepSeek inference and in-game behavior were not tested.

## Publish on GitHub

1. Put the repository files, including the hidden .github directory, at the root of your GitHub repository. Keep dist outside Git history.
2. Create a draft release with tag `v3.0.0-beta.6`, title `Night City Mod Manager 3.0.0 Beta 6`, and mark **pre-release**. Use the release notes above.
3. Attach `NightCity-Mod-Manager-3.0.0-beta.6-arm64.zip` and `SHA256SUMS` from the same build. Verify the ZIP after extraction with `codesign --verify --deep --strict "Night City Mod Manager.app"`.
4. CI checks the source on each push or pull request. The manual **Build Mac release** workflow builds, tests and retains the app ZIP and checksum as artifacts.

The distributed beta is ad-hoc signed. A Developer ID identity and Apple notarization are needed for a notarized distribution.

## Reproduce the clean-install check

On Apple Silicon, set `NIGHTCITY_CLEAN_EXECUTABLE` to a locally owned, unmodified Steam Mac 2.5.0 game executable and `NIGHTCITY_FRAMEWORK_ZIPS` to a folder containing both pinned release ZIPs under their upstream filenames. Run the test command in the README. The opt-in test copies these inputs to a temporary directory, installs the frameworks and a sample archive, rolls back both transactions and compares the restored executable's SHA-256. No game assets are included in the repository.
