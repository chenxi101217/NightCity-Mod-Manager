# Mac porting guide

In **Settings → Game Edition & Directory**, choose **Steam for Mac** for native plugin work. Open **Mac Ports & AI** (⌘3). CrossOver keeps compatibility checks, interface comparisons and the manual conversion path.

## Convert Mod ZIP

1. Keep all components in the original ZIP. To check first, open **Inspect & Test → Choose mod ZIP…** and choose **Inspect files and interfaces** or **Compare interfaces**.
2. Use **Convert Mod ZIP → Choose Mod ZIP and Convert…** or **Convert selected ZIP**. The default output is the source folder’s `mods/` directory. Change it under **More tools and export settings → Choose output folder…**.
3. If offered **Open in Install Preview**, the ZIP contains eligible archive resources. You can preview the original directly, export a new ZIP or cancel.
4. For a complete conversion, the app adds the output to **Mod Library** and opens **Install Preview** after a successful scan. Review the changes before choosing **Install…**. Conversion does not install files into the game.

### When a Windows plugin has no match

- **You have the author’s Mac package.** Choose **Retry with Mac ZIP…** for the matching version. To register an existing pair, use **Inspect & Test → Choose mod ZIP… → Register matching Mac ZIP…**. Check the publisher and game compatibility independently. A valid ad hoc signature does not identify a publisher.
- **You have a source port.** Import the project or choose a kit under **More tools and export settings**. Examine the source digest and CMake scripts before **Trust and Build Project…**. Interface matches are weaker than exact DLL matches. Both require behavior checks for confidence.
- **The ZIP includes REDscript native declarations.** A failed match can offer **Port This DLL with AI…** or **Port These DLLs with AI…**. Configure a provider and model under **AI Source Port**, confirm the game directory, then approve the request on the conversion task. The app binds the offer to the original ZIP and DLL list. Select the ZIP again if it changed.
- **No matching port or usable declarations.** Obtain the author’s Mac build or C++ source. The advanced **Build allowing incomplete output** option produces development material in `incomplete/`. The installer rejects marked packages even if renamed.

AI generation accepts one to four unmatched RED4ext DLLs in `red4ext/plugins/<plugin>/<name>.dll`. For one DLL the parser checks REDscript declarations across the ZIP. With multiple DLLs, each needs a separate plugin folder containing its own parseable declarations. Shared folders, mixed matched and unmatched DLLs, unsupported Windows components and more than four DLLs are outside this workflow. A trust prompt or failed source build does not trigger automatic generation.

### Supported layouts

- Archive resources and companion `.xl` files in `archive/pc/mod/` or `archive/Mac/mod/` can be packaged for Mac. Direct preview has stricter rules and requires standard archive-only input.
- Supported scripts, tweaks, inputs and engine files retain their game-relative layout. Plugin tweaks can move to `r6/tweaks/`. Identical colliding tweaks are deduplicated. Different files at the same target stop conversion.
- REDmod packages can use `mods/<name>/` or a top-level mod folder with `info.json`. Supported archives, tweaks and scripts move to game paths. Windows installers and unsupported runtime components can prevent a complete export.

## Single DLL

Choose **Port a Single DLL…** for one DLL or a ZIP containing just that DLL. **Pair DLL with Mac ZIP…** associates a trusted single-plugin release with the Windows DLL’s SHA-256. The same bytes can be recognized after a rename and at a compatible destination in a larger ZIP.

The experimental generator supports the Input Loader 0.2.3 XML contract. It uses local weights, Homebrew LLVM 21 and Apple command-line tools. Export checks the candidate against an isolated host and recorded Windows outcomes. Two known differences concern missing cache directories and parent-relative paths. In-game loading remains unverified. A new DLL with the same RED4ext exports may implement entirely different behavior.

## AI Source Port

- **Offline patch preview.** Choose the [example source folder](../examples/PortLite/), enable **Source preview only (no game or ZIP required)** and click **Preview local changes**. Inspect the diff before **Export patch…**. For a reviewed native build, select the matching original ZIP and game folder and disable source-only preview. See [model limits](LOCAL_AI.md).
- **Other providers.** Click **Choose original Mod ZIP…**, then select LM Studio, DeepSeek or a compatible endpoint. With C++ source, review the draft before **Build and verify reviewed changes**. Without source, **Generate and check draft** can use supported script declarations. A bare DLL does not supply them.
- **Data and code.** A confirmed task can send scripts, source, review notes and compiler feedback in multiple requests. Check the destination and permission to share the material. Use HTTPS for remote endpoints, including LAN servers. Loopback can use HTTP. Keep credentials, queries and fragments out of URLs. Generated code can be compiled locally. Review it before use. [Data disclosure](../licenses/NOTICE.md)

## Inspect & Test

**Quick DLL review** reads exports and other evidence without running Windows code. Exported C++ calculations cover only supported arithmetic. **Local behavior trial** is a separate test in a temporary host. The trial requires Homebrew LLVM 21 and Xcode command-line tools. The XML trial also needs local weights, matching Mac configuration and RED4ext 0.3.0. It uses configuration copies and may read loader logs. It does not launch the game or create an installable package. See [behavior evaluation](../evaluation/README.md) for prerequisites and limitations.

## Kits and reusable projects

A kit includes `sdk/include/` and `ports/<name>/`. Use **More tools and export settings → Choose port kit…** or set `NIGHTCITY_PORT_KIT` for the CLI. Building runs CMake and requires Apple’s command-line tools.

| File | Purpose |
| --- | --- |
| `manifest.json` | Plugin identity, match criteria and output library |
| `reference/*.reds` | Baseline native declarations when available |
| `source/CMakeLists.txt` | Build an arm64 library with RED4EXT_SDK_DIR |

[NightCityCheck](../port-kit/ports/nightcitycheck/source/Check.cpp) is a minimal loader example with no gameplay effect. See its [manifest](../port-kit/ports/nightcitycheck/manifest.json).

**Export latest port…** creates a portable project ZIP. **Import port project…** stores a project under `~/Library/Application Support/Night City Mod Manager AI/port-kit/ports/`. Share projects only when permitted. Registered full-release pairs live separately in the source folder’s `mac-ports/` library. A full match checks the game UUID and recognized install paths and contents. A change in ZIP compression or wrapper name alone does not invalidate that match.

## CLI equivalents

Run from the repository root. Build, registration and packaging commands require a compatible game installation. Replace the example paths with your own. For partial development output, add `--export-partial` to `port package`. A partial result returns status 1.

```sh
python3 installer/cp2077_mods.py --profile native port classify Update.zip
python3 installer/cp2077_mods.py --profile native port analyze Update.zip
python3 installer/cp2077_mods.py --profile native port build NightCityCheck
python3 installer/cp2077_mods.py --profile native port register Windows.zip Mac.zip
python3 installer/cp2077_mods.py --profile native port package Update.zip --output Converted
```
