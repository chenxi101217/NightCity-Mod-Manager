# Changelog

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

See the [release notes](docs/RELEASE.md).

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
