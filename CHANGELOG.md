# Changelog

## 3.0.0-rc.3 (public prerelease, build 29)

This update includes the changes from the internal RC.2 candidate. Users can upgrade directly from RC.1.

- Show progress counts for package scans, file verification, staging, file writes and recovery. Keep the diagnostic stream separate from replies.
- List conflicting file paths and their source packages together. Deselect a source to preview the remaining selection.
- Add batch selection, sorting, keyboard shortcuts and package context menus. Use **Files differ** for local mismatches.
- Add a settings panel with storage reporting, verified download cleanup, manual stable or prerelease update checks and optional Dock alerts.
- Provide expanded error details, common-path masking and a local diagnostic summary that excludes file names, raw logs and credentials.

## 3.0.0-rc.2 (internal build 28, included in RC.3)

- Check file size and CRC for every library item. Compare source and destination SHA-256 digests against the preview before committing changes.
- Retain package names and original installation dates after rollback. Search History by package, file, date or transaction and filter by status.
- Detect interrupted installations and rollbacks. Check the backups and current files again before recovery.
- Ask before each AI project submission. Show the destination and data categories and clear keys when switching providers or endpoints.
- Require HTTPS for remote model endpoints. Localhost, 127.0.0.1 and ::1 can still use HTTP.

## 3.0.0-rc.1

- Aligned the in-app release label, bundle build 27 and distribution filenames. Local release packaging produces both an app archive and a source archive with SHA-256 checksums.
- Limited the distributed port kit to the SDK and the MIT-licensed NightCityCheck example. External projects can still be selected or imported.
- Prevented Windows installer scripts and unsupported REDmod runtime files from yielding a complete Mac package.
- Made custom offline framework manifests an explicit setup choice. Reconfiguration checks the content recorded by active framework transactions before replacing existing files.
- Protected framework writes and full rollback from the in-app cancellation action while retaining cancellation during framework preparation.
- Updated the English and Simplified Chinese user guides, AI data disclosures and release verification instructions.

## 3.0.0-beta.7 through 3.0.0-beta.23

These local development builds followed beta.6. Existing beta version numbers are retained.

- **Beta 7–13.** Added experimental source generation from REDscript declarations, model selection, batched responses and recovery from truncated output.
- **Beta 14–17.** Added portable port projects, selectable output directories, custom model endpoints, compatibility reports, REDmod layout conversion and a fast path for compatible ZIPs.
- **Beta 18–22.** Added verified framework caching, installation progress, framework ownership in History, reconfiguration and support for operator-provided offline manifests.
- **Beta 23.** Expanded localization and Swift concurrency checks, added AI consent and clarified how install and rollback operations handle cancellation.

## 3.0.0-beta.6

- Added reviewed AI source port drafts, compiler feedback and verified experimental ZIPs for standalone RED4ext C++ plugins.
- Added optional GitHub repository search, local LM Studio inference and opt-in DeepSeek requests.

## 3.0.0-beta.5

- Added a local release library for whole packages and shared plugins, with game-specific content matching.
- Added loose archive layout detection and final package inspection.

## 3.0.0-beta.4

- Recognize paired native plugins in mixed-platform releases. Keep incomplete exports behind an explicit advanced action.

## 3.0.0-beta.3

- Made the bundled kit the default each time the app opens and simplified the conversion flow.
- Added per-file installation and rollback details to History, including earlier transactions.
- Documented GitHub connectivity and the offline setup option for users in mainland China.

## 3.0.0-beta.2

- Added reversible first-time Mac framework setup for the supported Steam build, with verified online and offline packages.
- Fixed port conversion for wrapped folders, conflicting tweaks and builds with missing native components.

## 3.0.0-beta.1

First 3.0 public-beta candidate with a standalone Apple Silicon app and bilingual interface.

## 2.1.0 (Enhanced Edition)

- Added install status filters, new and replacement file counts, and a replacements-only preview.
- Rescanned packages after switching game targets, installing, or rolling back. Corrected the install button label after a failed preview and displayed errors from Mac port operations.
- Added a separate bundle identifier and preferences. Aligned the app's minimum deployment target with macOS 26.

## 2.0.0

- Added support for arbitrary mod and game folders, with `~/Documents/CyberpunkMods` as the default source.
- Detected the game version and Mach-O UUID dynamically.
- Added checks for RED4ext compatibility, game version changes, and injection settings, with update instructions.
- Added Mac port tools for comparing native interfaces, repackaging ZIPs, and rebuilding compatible dylibs with CMake and the RED4ext checker.
- Added install status badges, name filtering, and dependency reporting.
- Added rollback for all recorded installations.
- Added clearer install button states and preview explanations.
- Included the README, license, build script, and porting guide.
