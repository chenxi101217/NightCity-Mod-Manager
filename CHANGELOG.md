# Changelog

Each release candidate has one entry. Build numbers identify iterations within a candidate. The [public RC.3 prerelease](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.3) includes RC.2. RC.4 and RC.5 were local previews.

## [3.0.0-rc.8](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.8) — Public prerelease · Build 56

- Track ownership of individual files in new mod installations. Disable, enable or uninstall a single mod while retaining identical shared files and restoring previous contents where available.
- Save, duplicate, rename and exchange profiles by ZIP checksum. Preview file changes and check dependencies before switching.
- Inspect ownership, possible script name collisions, external edits and related history. Keep favorites, tags and notes locally.
- Save restore points and preview cleanup of unused backups from completed rollbacks. Older installations and framework changes keep their transaction-level rollback workflow.
- Cache unchanged ZIP inspections in SQLite and recheck inputs before making changes.

## [3.0.0-rc.7](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.7) — Public prerelease · Build 55

Upgrading from RC.6 preserves your preferences and the existing model cache.

- Guide first-time users through language, appearance, edition, directory checks and mod sources. Reopen the guide from Help & Feedback.
- Show five Mac framework checks with file ownership, architecture, permissions and pinned download targets in Status & Health.
- Save imported ZIP paths per edition and offer to locate missing files. Restore localized verification warnings for newly exported ZIPs by content, including after a rename.
- Handle backend completion asynchronously to prevent a preview from hanging after export.
- Use the detected game path for AI port eligibility and the subsequent request. Existing AI consent and supported plugin limits still apply.
- Resume interrupted downloads across launches and check hashes before promoting downloads to the cache. Keep verified cached files when an offline copy fails validation.
- Check all affected backups and file versions before bulk rollback, including overlapping installations. Report unreadable journals in History and block new installs and bulk rollback until repaired.

## [3.0.0-rc.6](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.6) — Public prerelease · Build 54

This release includes the offline source and DLL review tools introduced in RC.4 and RC.5. Users can upgrade directly from RC.3. The preview uses separate app preferences. Installation history remains tied to the game directory.

### Installing and managing mods

- Move install preview into **Mod Library** below the file list. Organize the window into eight sidebar sections with ⌘1–⌘8 shortcuts, appearance controls, keyboard navigation and VoiceOver labels.
- Show operation stages, counts and elapsed time. Allow cancellation where safe and protect final writes and rollback. Add optional background notifications and Dock reminders.
- Invalidate previews after input changes, guard writes until installation history is verified, and clear stale library entries. Improve path masking, storage reporting and conflict details.
- Offer direct preview of eligible archive-only ZIPs using the original file. Installation still needs confirmation.

### Mac ports and AI

- Split **Mac Ports & AI** into **Convert Mod ZIP**, **Single DLL**, **AI Source Port** and **Inspect & Test**. Keep results and retries with the task that produced them. Source-only previews work without a game or ZIP.
- Convert supported archives, tweaks, scripts and wrapped REDmod layouts together. Reuse paired Mac plugins by DLL digest, match source projects and prompt for trust before building external code. Successful full conversions enter the install preview after scanning.
- Support more REDscript declarations and offer opt-in AI generation for one to four eligible unmatched RED4ext plugins. Validate the input again before generation. Compiling a draft does not establish gameplay compatibility.
- Add isolated callback and XML behavior checks. The separate Single DLL workflow can export a supported Input Loader 0.2.3 package. Recorded Windows results match 16 of 18 Mac scenarios. Missing cache directories and parent-relative paths behave differently. In-game loading remains unverified.
- Rename the app bundle to **Night City Mod Manager Preview.app**. Keep the internal bundle ID and data directory so existing preferences, models and imported ports remain available.

### Build history

| Build | Main change |
| --- | --- |
| 54 | Public kit limited to the SDK and NightCityCheck. Updated screenshots, guides, packaging checks and build workflow. |
| 53 | Visible name and bundle filename |
| 52 | Four porting tasks and separate result views |
| 51 | Multi-plugin generation, REDmod wrappers and interface parsing |
| 50 | REDscript declaration handling and compatibility diagnostics |
| 49 | Explicit AI generation for an unmatched plugin |
| 48 | Direct-preview installation and rollback coverage |
| 47 | Sidebar, settings, progress and accessibility |
| 46 | Direct preview for eligible archives |
| 45 | Portable port library, project trust and conversion handoff |
| 42–44 | Single DLL export, complete ZIP conversion and matching by DLL digest |
| 32–41 | [Behavior evaluation](evaluation/README.md), recorded comparisons and isolated installation trials |

See the [release checklist](docs/RELEASE.md) for build and distribution checks.

## 3.0.0-rc.5 (local AI preview, build 31)

- Add offline review of Windows x64 DLLs and ZIPs. Show export coverage, configuration hints and reasons for skipping complex functions.
- Train DLL Lite 0.1 separately from Port Lite. Check predictions against a limited instruction decoder before exporting C++ arithmetic snippets. No automatic port, build or installation.
- Retain the RC.4 source workflow and give the new preview its own bundle identifier.

## 3.0.0-rc.4 (local AI preview, build 30)

- Add NightCity Port Lite 0.1 for offline C++ patch previews with a 4-bit base model and a specialized adapter. Keep external providers available separately.
- Review proposed changes, unresolved locations and exportable diffs before any build. Source-only preview can run without a game or ZIP.
- Separate the app identifier, preferences, framework cache and imported port library from RC.3. Existing transactions still belong to their game directory.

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
