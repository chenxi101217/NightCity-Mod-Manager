# Port kits

A kit contains `sdk/include/` plus one or more source projects under `ports/<name>/`. Choose a trusted kit in **Mac ports → Choose port kit**, or set `NIGHTCITY_PORT_KIT` for the CLI. Building runs the selected project's CMake scripts.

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

Analysis compares declarations. Packaging strips Windows binaries, moves plugin tweaks and tries a signed native build when a matching project exists. The installed RED4ext checker verifies the generated dylib. Review the report before installing a package. An unknown plugin or breaking interface change can produce a ZIP without its required library.

NightCityCheck is a minimal loader-check example. See its [manifest](../port-kit/ports/nightcitycheck/manifest.json) and [source](../port-kit/ports/nightcitycheck/source/Check.cpp). It registers metadata and has no gameplay effect.
