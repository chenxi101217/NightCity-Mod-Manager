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
