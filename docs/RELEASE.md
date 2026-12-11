# Night City Mod Manager 3.0.0-rc.1

Release candidate for Apple Silicon on macOS 26 or later. The native profile targets the Steam Mac edition. The CrossOver profile uses an existing Windows installation in a bottle. Original code is copyright Lucas Chen and licensed under MIT.

## AI-assisted development and testing status

Lucas Chen developed this project with AI assistance, including DeepSeek and Codex. This public prerelease is intended for testing. Features may be incomplete or behave unexpectedly. Support for individual mods, game builds, and AI-generated ports is not guaranteed.

## Distribution files

| File | Intended use |
| --- | --- |
| `NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip` | Standalone app with its Python runtime, SDK headers, NightCityCheck loader example and license notices |
| `NightCity-Mod-Manager-3.0.0-rc.1-source.zip` | Source snapshot for this candidate, including tests and GitHub workflows |
| `SHA256SUMS` | SHA-256 digest for each ZIP |

The app has an ad-hoc signature. Apple has not notarized this candidate. Gatekeeper may require approval to open a downloaded copy. The app contains no game executable, mod collection, cloud credentials or framework release ZIPs.

## Build and verify locally

Use Apple Silicon, the macOS 26 SDK and Homebrew under `/opt/homebrew`. From a Git checkout with the release sources committed, run the following commands.

```sh
brew install python@3.14 xz zstd cmake
bash scripts/package_release.sh
TEST_APP="$PWD/dist/Night City Mod Manager.app" python3 -B -m unittest discover -s tests -v
(cd dist && shasum -a 256 -c SHA256SUMS)
```

The build script reads the release identifier from `NightCityReleaseVersion` in `app/Info.plist`. The Apple marketing version is `3.0.0` and the build number is `27`. The packaging script checks the signed app after extracting the ZIP and checks its runtime library dependencies. When building from an extracted source ZIP, use `bash app/build.sh` to build the app without Git.

For the clean-install integration test, set `NIGHTCITY_CLEAN_EXECUTABLE` to a locally owned, unmodified Steam Mac 2.5.0 executable and `NIGHTCITY_FRAMEWORK_ZIPS` to the folder containing both pinned upstream ZIPs before running the tests. Tests copy these inputs into disposable game directories. Gameplay, third-party mod behavior and online model quality require separate testing.

## GitHub release

The public testing version uses the tag `v3.0.0-rc.1`. The manual **Build Mac release** workflow produces downloadable Actions artifacts with read-only repository access. See the [changelog](../CHANGELOG.md) for the version history.
