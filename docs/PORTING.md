# Port kits

A kit contains `sdk/include/` plus one or more source projects under `ports/<name>/`. The app starts with its bundled kit. Choose an optional trusted kit in **Mac ports → Advanced options → Choose port kit**, or set `NIGHTCITY_PORT_KIT` for the CLI. Building runs the selected project's CMake scripts.

| File | Purpose |
|---|---|
| `manifest.json` | Match the plugin folder name, version and output dylib |
| `reference/*.reds` | Baseline public native declarations, when applicable |
| `source/CMakeLists.txt` | Build an arm64 library using RED4EXT_SDK_DIR |

```sh
python3 installer/cp2077_mods.py port analyze Update.zip
python3 installer/cp2077_mods.py --profile native port build NightCityCheck
python3 installer/cp2077_mods.py --profile native port package Update.zip --output Converted
```

Analysis compares declarations. Packaging strips Windows binaries, moves plugin tweaks and tries a signed native build when a matching project exists. The installed RED4ext checker verifies the generated dylib. Review the report before installing a package. Wrapped game layouts are supported. Identical colliding tweak files are deduplicated. Different files at the same target stop packaging. Packaging can use a matching signed arm64 dylib supplied alongside a single top-level DLL of the same stem in its plugin directory. This checks the binary and RED4ext exports; gameplay compatibility still depends on the release. Missing builds or incomplete interface coverage stop the default build. Use --export-partial to produce a marked ZIP in the incomplete/ subfolder for port maintainers. The library blocks installation of these ZIPs, even if renamed. The CLI returns status 1 for a partial result.

NightCityCheck is a minimal loader-check example. See its [manifest](../port-kit/ports/nightcitycheck/manifest.json) and [source](../port-kit/ports/nightcitycheck/source/Check.cpp). It registers metadata and has no gameplay effect.

## Local release library

Select the native game and a Windows ZIP, then register the corresponding Mac ZIP from a trusted publisher. The paired package must contain signed arm64 RED4ext plugins with the matching paths and exported entry points. A valid signature can be ad hoc and does not establish authorship. Use the publisher's compatibility information when choosing the pair.

```sh
python3 installer/cp2077_mods.py --profile native port register Windows.zip Mac.zip
python3 installer/cp2077_mods.py --profile native port package Windows.zip
```

The source folder's `mac-ports/` library uses the executable UUID and a SHA-256 fingerprint of recognized install paths and contents. ZIP compression, order and wrapper names do not affect the fingerprint. The manager checks the stored Mac ZIP's checksum before use. A complete match preserves the publisher's entire ZIP. Standalone pairs containing files exclusively in one plugin directory may also replace that exact plugin subtree inside a larger mod. A different file, missing file or different game UUID requires a separate pairing. The registration message identifies conflicting entries by directory. The library can be shared when the publisher permits redistribution.

## Generating a port with AI

In **Mac ports → AI source porting**, choose a Windows ZIP and a model service. With matching C++ sources, request a draft, review the changes and choose **Build and verify reviewed changes**. Without sources, **Generate and check draft** uses the shipped REDscript declarations, the SDK header index and the NightCityCheck loader example. A ZIP containing only a DLL lacks the interface needed for this workflow.

The generator writes a source project, uses Apple clang++ to build its C++ files and can return compiler diagnostics to the model for another attempt. Successful builds are signed and checked against the installed RED4ext loader. Interface declarations describe the calls a mod exposes. Reproducing what those calls do may require the author’s implementation and an in-game test. Review the source and the reported limitations before installing or sharing a build.

## Sharing ports and outputs

The Mac ports panel accepts an output folder (**Choose output folder…**); the generated port project
goes to `<folder>/ports/<Plugin>/` and the Mac package to `<folder>`.

A port can be shared as a portable ZIP: **Export latest port…** bundles `manifest.json`,
`reference/*.reds` and `source/**` (C++/headers/CMakeLists only). Other users import it with
**Import port project…**; the port is stored under
`~/Library/Application Support/Night City Mod Manager/port-kit/ports/<Plugin>/` and is used by every
conversion afterwards — no AI service is required on their machine. To update an imported port,
remove its folder and import the new ZIP.

Besides LM Studio and DeepSeek, the AI panel accepts a **custom OpenAI-compatible provider**: any
`/v1/chat/completions` endpoint (third-party gateway or self-hosted model) with an optional API key. Use HTTPS for remote endpoints, including LAN servers.
Loopback hosts can use HTTP. Omit credentials, query parameters and fragments from URLs.
Check the destination before approving each task. A single task can involve several requests.

## Supported conversion layouts

`port package` (GUI: **Convert to Mac package**) recognizes the following ZIP layouts:

- `archive/pc/mod` and `archive/Mac/mod` archives and `.xl` configs are kept (mods already in a
  Mac-ready layout are copied through unchanged).
- `r6/scripts`, `r6/tweaks`, `r6/input`, `engine/...` payloads are kept as-is.
- REDmod (`mods/<name>/...`) content is relocated: `archives/*.archive` and `.xl` files to
  `archive/pc/mod`, `tweaks/` to `r6/tweaks/<name>`, `scripts/` to `r6/scripts/<name>`;
  Windows-only REDmod runtime folders (`audio/`, `bin/`) are reported when encountered; unsupported runtime payloads prevent a complete build.
- Windows binaries (`.dll/.exe/.asi`) outside a rebuilt plugin are removed; an EXE/BAT installer
  marks the result incomplete.
- Use `port classify <zip>` (**Check mod compatibility**) to see the per-component report first.
