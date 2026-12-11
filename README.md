# Night City Mod Manager

**Preview every file a Cyberpunk 2077 mod will change on your Mac.** Choose the native Steam edition or the Windows edition inside CrossOver, review dependencies and replacements, then install with a recoverable file journal.

[Simplified Chinese user guide](README.zh-CN.md) · [Release notes](docs/RELEASE.md) · [Mac ports](docs/PORTING.md)

![English app window showing two selected packages, install order and a file that will be backed up](docs/preview-en.png)

## Get started

1. On an **Apple Silicon Mac running macOS 26 or later**, download the arm64 app ZIP from **Releases**, extract it and move **Night City Mod Manager.app** to Applications. The beta uses an ad-hoc signature. Apple notarization is pending. To verify the download, put the ZIP and the release's `SHA256SUMS` together and run `shasum -a 256 -c SHA256SUMS`.
2. Choose **English** or **Simplified Chinese** in the header. Select your game edition. Use **Choose game folder** if auto-detect finds zero or multiple installations. The native profile targets the Steam Mac game.
3. Drop mod ZIPs into the library, or choose a source folder and **Rescan**. Store mod ZIPs in `mods/` and dependencies in `frameworks/`. A single ZIP may also be added directly.
4. Select packages and choose **Preview install**. Review missing dependencies, install order and the replacement list. **Replacements only** filters the view. Installing applies the entire plan. Quit the game before confirming.
5. Sign in to Steam and use **Launch game**. Use **History** to roll back one installation or all recorded installations, newest first. Expand **Show files** to see each game-relative path and whether it was added, replaced, removed or restored. If a file has since changed, rollback stops and identifies it. Keep the game folder’s `.cp2077-mod-installer/` directory with its backups.

## Installing the first mod on a clean game

**Steam Mac 2.5.0 on Apple Silicon.** Quit the game, select the native edition and choose **Set up Mac frameworks** under Game edition. The manager verifies the executable UUID and the SHA-256 of both upstream ZIPs. It prepares the publisher's setup on a copy of the executable, then installs the signed executable and frameworks in one recoverable transaction. Even plain archives need ArchiveXL with this loader. Select a mod and preview it after setup. Roll back the mods before rolling back framework setup.

**In mainland China**, online setup requires a connection that can reach GitHub and download GitHub Releases assets. If downloads fail, check that both release ZIPs are reachable or use the offline option below.

For offline setup, put the exact assets [redscript-v0.5.32-macos.zip](https://github.com/jac3km4/redscript/releases/tag/v0.5.32) and [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0) in `native-setup/` inside the chosen source folder. Setup preserves existing differing framework files and reports the conflict. Other game builds need matching upstream frameworks. The CLI equivalent is `--profile native setup-native`.

**CrossOver.** For an archive-only mod, select the ZIP and preview. For a script or framework-dependent mod, put the Windows framework ZIPs listed by the author in `frameworks/` inside the source folder, then preview the mod. Missing requirements block installation. Review the dependency order and install the plan together.

## Supported workflows

| Workflow | Steam Mac | CrossOver |
|---|---|---|
| Scan, check dependencies, preview, install and roll back | Yes | Yes |
| Launch | RED4ext Mac launcher | Windows executable in its bottle |
| Game checks | Bundle version, binary UUID, loader support and framework files | Executable version and framework files |
| Package compatibility | Rejects Windows plugin binaries | Rejects native dylibs and Mac-only archives |

Game checks, status and previews are read-only. Installation state is shared by tools targeting the same game directory. For large assets the library uses a quick size check. Preview verifies file contents before writing. **Update needed** compares a local ZIP with installed files. The manager runs locally and requires no service account.

## Porting and updates

Choose **Mac ports → Choose mod ZIP → Build Mac package**. The bundled kit is active by default. Open **Advanced options** only to select an external port project.

Loose `.archive` files in a single folder, with optional matching `.archive.xl` sidecars, are organized into `archive/Mac/mod/`. ZIPs containing separate choices need an explicit layout.

In native mode, **Register matching Mac ZIP** pairs the selected Windows release with a trusted publisher’s complete Mac release for the same mod version and game build. Future builds automatically reuse a match from `mac-ports/` in the source folder. The library also recognizes registered standalone plugins bundled inside other mods. Pairing uses install paths, file contents and the game UUID. The publisher supplies compatibility information. The library starts empty and cannot generate a missing implementation from a Windows DLL.

The Mac ports panel compares script declarations in a ZIP with a port's reference files. It can rearrange assets and build a native library when a matching source project is available. Conflicting tweak files stop conversion. A release containing a Windows plugin and its matching signed arm64 dylib can use the supplied Mac plugin. Missing components stop the default build. Advanced options can export incomplete materials under `incomplete/` for maintainers. The library blocks installation of these materials. This release includes **NightCityCheck**, a minimal loader-check project, and supports separately selected trusted port kits. CMake and Xcode Command Line Tools are required for recompilation.

After a game update, check **Updates** for version drift, refresh the loader and required frameworks, then preview compatible mod versions. **Game check → Copy check report** copies the diagnosis locally and abbreviates the home directory. Review other paths before sharing.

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

## AI-assisted source ports

Select the native Steam game and the original Windows release ZIP. In **Mac ports → AI source porting**, select the matching C++ source directory. **Search GitHub by plugin name** sends the plugin name to GitHub and lists candidate repositories. Check the publisher and release before selecting source.

Use an installed model in LM Studio with its local server on port 1234, or choose DeepSeek, enter your API key and model ID, and explicitly send the request. DeepSeek receives selected C++ sources, headers, bundled redscript and any compiler diagnostics. The key stays in memory for the session and in a private temporary request-header file during transport. Service use may incur charges. [LM Studio API](https://lmstudio.ai/docs/developer/openai-compat/chat-completions) · [DeepSeek API](https://api-docs.deepseek.com/)

Review the proposed diff and choose **Build and verify reviewed changes**. Compilation uses Apple clang++, C++20 and the bundled Mac SDK. A failed compile can be sent back with the current draft by generating again. Successful builds pass arm64, signature, entry-point and loader checks before appearing in `ai-builds/` under the mod source folder. Import the ZIP to preview installation. Gameplay verification requires a separate in-game test.

This workflow currently supports one top-level RED4ext DLL and one self-contained UTF-8 C++ plugin source directory of up to 80 files / 96 KiB. Local headers, `include/` and the bundled SDK are available. Projects requiring external libraries, generated sources, Windows-specific game addresses or custom build steps may require manual porting. The app compiles a temporary copy, and original sources stay intact.
