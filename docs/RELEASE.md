# 3.0.0-beta.1 · Public beta

**Runtime** — Apple Silicon, macOS 26+. The standalone app bundles Python. Regular mod installation requires neither Xcode nor a separate Python installation.

**Changes** — English and Simplified Chinese across the interface, backend messages and CLI command descriptions. Drag ZIPs into the library, copy a game check report and switch trusted port kits. Previews and diagnostics preserve the installed-version baseline. The install plan is checked again under the transaction lock. Restored game launch dispatch for both editions.

**Bundled content** — The public package includes the NightCityCheck loader-check project. The port engine accepts separate source kits. The desktop enhanced edition has a different bundled adapter.

**Verification** — Temporary game directories cover scanning, language selection, backup and replacement, install, rollback, reset and stale plans. Native launcher dispatch is tested with a substituted process. Local native game checks and a sample dylib loader check are separate from gameplay testing.

## Publish on GitHub

1. Put the repository files, including the hidden .github directory, at the root of your GitHub repository. Keep dist outside Git history.
2. Create a draft release with tag `v3.0.0-beta.1`, title `Night City Mod Manager 3.0.0 Beta 1`, and mark **pre-release**. Use the release notes above.
3. Attach `NightCity-Mod-Manager-3.0.0-beta.1-arm64.zip` and `SHA256SUMS` from the same build. Verify the ZIP after extraction with `codesign --verify --deep --strict "Night City Mod Manager.app"`.
4. CI checks the source on each push or pull request. The manual **Build Mac release** workflow builds, tests and retains the app ZIP and checksum as artifacts.

The distributed beta is ad-hoc signed. A Developer ID identity and Apple notarization are needed for a notarized distribution.
