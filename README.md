# Night City Mod Manager

**A Cyberpunk 2077 mod manager for Apple Silicon Macs.** Preview file changes, install and roll back mods, and convert supported packages for the native Steam Mac edition. The CrossOver profile manages mods for the Windows edition.

[**Download for Apple Silicon**](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/download/v3.0.0-rc.1/NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip) · [Release notes and checksums](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.1) · [简体中文](README.zh-CN.md) · [Repository files](#repository-files)

**3.0.0-rc.1 · Public prerelease · macOS 26 or later.** Compatibility varies by mod and game build.

**Local source build 3.0.0-rc.3** · The download above remains the public release. The local build checks large files by content and verifies each planned change again before writing. If something changed, preview again. After an interruption, open **History → Interrupted**, review the files and choose **Recover**. History also supports package, path and date searches. AI requests require confirmation for each task. Use HTTPS for remote model services.

![English app window showing two selected packages, install order and a file that will be backed up](docs/preview-en.png)

## Get started

1. Extract `NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip` and move **Night City Mod Manager.app** to Applications. Run `shasum -a 256 NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip` and compare the digest with the matching entry in `SHA256SUMS`. This candidate is ad-hoc signed and has not been notarized by Apple.
2. Choose **English** or **Simplified Chinese** in the header. Select your game edition. Use **Choose game folder** if auto-detect finds zero or multiple installations. The native profile targets the Steam Mac game.
3. Drop mod ZIPs into the library, or choose a source folder and **Rescan**. Store mod ZIPs in `mods/` and dependencies in `frameworks/`. A single ZIP may also be added directly.
4. Select packages and choose **Preview install**. Review missing dependencies, install order and the replacement list. **Replacements only** filters the view. Installing applies the entire plan. Quit the game before confirming.
5. Sign in to Steam and use **Launch game**. Use **History** to roll back one installation or all recorded installations, newest first. Expand **Show files** to see each game-relative path and whether it was added, replaced, removed or restored. If a file has since changed, rollback stops and identifies it. Keep the game folder’s `.cp2077-mod-installer/` directory with its backups.

## Installing the first mod on a clean game

**Steam Mac 2.5.0 on Apple Silicon.** Quit the game, select the native edition and choose **Set up Mac frameworks** under Game edition. The manager verifies the executable UUID and the SHA-256 of both upstream ZIPs. It prepares the publisher's setup on a copy of the executable, then installs the signed executable and frameworks in one recoverable transaction. Even plain archives need ArchiveXL with this loader. Select a mod and preview it after setup. Roll back the mods before rolling back framework setup.

**In mainland China**, online setup requires a connection that can reach GitHub and download GitHub Releases assets. If downloads fail, check that both release ZIPs are reachable or use the offline option below.

For offline setup, place both upstream ZIPs in the source folder’s `native-setup/` directory, keeping their original filenames. The manager also caches verified downloads in `~/Library/Application Support/Night City Mod Manager/native-setup/`. [redscript-v0.5.32-macos.zip](https://github.com/jac3km4/redscript/releases/tag/v0.5.32) · [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0)

If existing framework files differ, review the listed paths before choosing **Adopt and replace**. History can restore backed-up files. After a game update, use **Game check** and **Updates** to check the game UUID, address database and publisher’s compatibility information. For a trusted build outside the pinned set, see the [game update guide](docs/UPDATE_GUIDE.md).

**CrossOver.** For an archive-only mod, select the ZIP and preview. For a script or framework-dependent mod, put the Windows framework ZIPs listed by the author in `frameworks/` inside the source folder, then preview the mod. Missing requirements block installation. Review the dependency order and install the plan together.

## Supported workflows

| Workflow | Steam Mac | CrossOver |
|---|---|---|
| Scan, check dependencies, preview, install and roll back | Yes | Yes |
| Launch | RED4ext Mac launcher | Windows executable in its bottle |
| Game checks | Bundle version, binary UUID, loader support and framework files | Executable version and framework files |
| Package compatibility | Rejects Windows plugin binaries | Rejects native dylibs and Mac-only archives |

History lists only installations this manager performed; the Mac framework setup is shown separately, and frameworks installed by another tool are marked as installed-but-untracked so they do not look missing. Game checks, status and previews are read-only. Installation state is shared by tools targeting the same game directory. The local build checks size and CRC even for large assets. **Files differ** means the installed files differ from the ZIP or some files are missing. The label does not imply that the ZIP is newer. The manager runs locally and requires no service account.

## Local build controls

- **Manage** selects matching mods or clears the selection. Use **⌘O** to add ZIPs and **⌘R** to rescan. Control-click a package to preview it alone, find its history or reveal it in Finder.
- A conflicting preview lists all packages targeting the same path. Deselect a conflicting package to preview the remaining selection. No files are overwritten during preview.
- Open **Manager settings** with **⌘,** to review storage, clear verified framework downloads or choose an update channel. The app checks GitHub only when you request an app update. It never installs an update automatically.
- Hide common local paths before taking screenshots. File names and text fields remain visible. Review the diagnostic summary before saving it. Sharing the summary is a separate step.

## Converting a mod

In the native profile, choose **Mac ports → Choose mod ZIP**, check compatibility, then choose **Convert to Mac package**. Add the resulting ZIP to the library and preview its file list before installing. Compatible archives and scripts usually need no compiler. The manager can reorganize loose archive files, relocate supported REDmod assets and build matching RED4ext port projects with CMake and Apple’s Command Line Tools.

For a Windows plugin, you can register a matching Mac release from its publisher, import a trusted port project or select a separate kit. The bundled NightCityCheck project demonstrates the native loader interface. Missing implementations, installer scripts and unsupported runtime payloads prevent a complete conversion. The optional incomplete export is for port development.

**Experimental AI porting** supports a local LM Studio server, DeepSeek or a custom compatible endpoint. With C++ sources you can review a proposed patch before building. With shipped REDscript declarations the generator can draft and compile a new project. A successful loader check still needs an in-game behavior test. A DLL alone does not describe the plugin’s behavior. Cloud requests send selected project material and compiler feedback to your chosen provider. Keys are kept out of preferences and passed using a private temporary header file. See the [porting guide](docs/PORTING.md) and [data disclosure](licenses/NOTICE.md).

## Source and CLI

Source builds require Apple Silicon, a macOS 26+ SDK with SwiftUI, and Homebrew under `/opt/homebrew`. The SDK headers needed by the port kit ship with this repository.

```sh
brew install python@3.14 xz zstd cmake
bash app/build.sh
TEST_APP="$PWD/dist/Night City Mod Manager.app" python3 -B -m unittest discover -s tests -v
```

The standalone CLI uses Python 3.10+ and the standard library. Set `NIGHTCITY_LANG=en` or `zh` to choose the message language.

```sh
python3 installer/cp2077_mods.py --help
python3 installer/cp2077_mods.py --profile native doctor
python3 installer/cp2077_mods.py --profile native status
python3 installer/cp2077_mods.py --profile native plan "Example.zip"
python3 installer/cp2077_mods.py --profile native port analyze "Example.zip"
```

See [release and verification](docs/RELEASE.md) for packaging, tests, limitations and GitHub release steps. Original manager code is distributed under [MIT](LICENSE). Bundled components have [separate notices](licenses/NOTICE.md). Cyberpunk 2077 belongs to CD PROJEKT RED. This is an independent community tool.

## Repository files

| Path | Contents |
| --- | --- |
| [docs/](docs/) | Release verification, game updates, and Mac porting guides |
| [CHANGELOG.md](CHANGELOG.md) | Changes by version |
| [LICENSE](LICENSE) and [licenses/](licenses/) | MIT license for the project and notices for bundled components |
| [app/](app/) | macOS interface, app resources, and build script |
| [installer/](installer/) | Mod preview, installation, rollback, and conversion logic |
| [port-kit/](port-kit/) | RED4ext SDK headers and a sample Mac plugin |
| [tests/](tests/) | Automated checks for the installer, porting, and localization |
| [scripts/](scripts/) and [.github/](.github/) | Packaging and verification scripts, GitHub workflows, and the issue template |

This project was developed with AI assistance.
