# Release checklist

**Night City Mod Manager · 3.0.0-rc.8 · Build 56 · Public prerelease**

## Before publishing

1. Use a clean branch based on public history. Keep local mod projects, private fixtures, raw provider requests and personal paths out of the tree and its history.
2. Check the [third-party notices](../licenses/NOTICE.md). Only the SDK and NightCityCheck example are included in the public port kit. The packaging script checks tracked port paths and the bundle verifier checks the actual contents.
3. Keep the bundle version, DLL export identifier, [changelog](../CHANGELOG.md), screenshots and both READMEs aligned. Use a new build number when the app contents change.
4. Build both archives from the same reviewed commit. Verify the exact app intended for distribution, including its signature, runtime dependencies and isolated regression results.

## Local build prerequisites

Use Apple Silicon, macOS 26 or later, the macOS 26 SDK with SwiftUI and Homebrew under `/opt/homebrew`. Run commands from the repository root. The marketing version is `3.0.0`, the release identifier is `3.0.0-rc.8`, the bundle build is `56` and the DLL export identifier is `3.0.0-rc.8-b56`.

Both variants require the pinned checker and address database. Place the original [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0) in an independent directory and set the absolute path below. The alternative is an already provisioned `.local-ai/eval/loader/`. The bundler verifies each extracted tool against its pinned digest.

```sh
export NIGHTCITY_FRAMEWORK_ZIPS="/absolute/path/to/qa-offline"
brew install python@3.14 sqlite xz zstd cmake
/opt/homebrew/bin/python3.14 -m venv .local-ai/venv
.local-ai/venv/bin/python -m pip install --only-binary=:all: -r training/runtime-requirements.txt
export NIGHTCITY_INCLUDE_WEIGHTS=0
```

For the smaller build, the app can fetch weights on request. For the full build, install `training/requirements.txt` in the same environment, run `.local-ai/venv/bin/python training/prepare_base.py` and set `NIGHTCITY_INCLUDE_WEIGHTS=1`. The bundled adapters are already trained. See [offline models](LOCAL_AI.md). Both variants include the runtime and adapters.

## Build and verify

Use `bash app/build.sh` to build just the app and its ZIP, including from an extracted source tree. To produce matching local distribution archives, use the following commands instead. Packaging requires a clean Git checkout and builds the app itself. Inspect both archive inventories before uploading.

```sh
bash scripts/package_release.sh
codesign --verify --deep --strict "dist/Night City Mod Manager Preview.app"
(cd dist && shasum -a 256 -c SHA256SUMS)
git rev-parse HEAD
unzip -z dist/NightCity-Mod-Manager-3.0.0-rc.8-source.zip
```

The source ZIP comment should match the intended commit. The packaging script checks the extracted app signature and runtime dependencies. Build 56 is ad hoc signed and has no Apple notarization. Mention this and the experimental compatibility limits in any prerelease notes.

The source bridge tests read the address database from the checkout. After building the app, copy its pinned database into the local evaluation directory before running the tests. The source bridge verifies the SHA-256 on use.

```sh
mkdir -p .local-ai/eval/loader
cp "dist/Night City Mod Manager Preview.app/Contents/Resources/PortTools/cyberpunk2077_addresses.json" .local-ai/eval/loader/
```

For the isolated regression use `bash scripts/test_isolated.sh` only with a packaged app and independent QA inputs. The runner requires an absolute `NIGHTCITY_CLEAN_EXECUTABLE` ending in `clean-fixture/Cyberpunk2077.orig` and `NIGHTCITY_FRAMEWORK_ZIPS` ending in `qa-offline` containing both [setup ZIPs](../README.md#set-up-a-clean-game). Provide the structural test archives through `NIGHTCITY_SAMPLE_ZIP` and `NIGHTCITY_SONGBIRD_ZIP` or the configured defaults in `.local-ai/eval/`. The runner isolates the home directory, denies network access and rejects skipped tests. Never point it at a live game or save directory.

## GitHub prerelease

The [RC.3 prerelease](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.3) has its own assets. Preserve existing tags and releases. After clearance, verify the intended repository and available tag, create a separate prerelease and disclose experimental behavior, signing status and AI assistance. The manual [Build Mac release](../.github/workflows/build.yml) workflow uses a checksummed RED4ext archive and produces Actions artifacts only for eligible trees. It does not publish a GitHub release.

Use only the matching set below for this version. Never upload the entire `dist/` directory. It can contain unrelated experiments from older builds.

| Local output | Purpose |
| --- | --- |
| `NightCity-Mod-Manager-3.0.0-rc.8-arm64.zip` | Apple Silicon app |
| `NightCity-Mod-Manager-3.0.0-rc.8-source.zip` | Source from the same reviewed commit |
| `SHA256SUMS` | SHA-256 digests for those two files |
