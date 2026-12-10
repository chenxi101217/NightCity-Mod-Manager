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
