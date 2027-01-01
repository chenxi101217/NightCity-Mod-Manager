# Third-party notices

Night City Mod Manager is an independent community tool for Cyberpunk 2077. Cyberpunk 2077 belongs to CD PROJEKT RED. The MIT license in the repository root covers the manager’s original code. The components below retain their own terms.

| Component | Distribution | Notice |
|---|---|---|
| RED4ext.SDK-macos | Source headers and app resources | [RED4ext distribution notices](RED4ext-third-party.md), including the RED4ext.SDK MIT notice and copyright of Octavian Dima |
| RED4ext-macOS 0.3.0 | Plugin checker and address database in PortTools | [RED4ext license](RED4ext.txt) and [third-party notices](RED4ext-runtime-third-party.md) |
| Input Loader 0.2.3 | XML compatibility work and recorded observations | [Input Loader license](Input-Loader-MIT.txt) |
| SQLite | Local ZIP index | [SQLite](https://sqlite.org/) via the Python sqlite3 extension |
| CPython 3.14 | App runtime | Python Software Foundation license and included notices in Contents/Resources/Licenses/Python.txt |
| XZ Utils / liblzma | App runtime | xz-COPYING.txt and xz-0BSD.txt in the same directory |
| mpdecimal | App runtime | mpdecimal.txt in the same directory |
| Zstandard | App runtime | zstd.txt in the same directory |

The included SDK snapshot comes from the supplied project. Its port documentation identifies upstream revision cc4ceeac66e562e54f732155fb50194464db3d56. NightCityCheck is a small example supplied under the manager's MIT license.

## Update checks and diagnostic summaries

Checking for app updates requests release metadata from the public GitHub repository. Version comparison happens locally. Exported diagnostic summaries include the app and OS versions, selected edition, compatibility status and counts. The app does not submit reports automatically. The optional path mask covers common local folders. Check screenshots and copied messages before sharing them.

## AI services and user data

NightCity Port Lite runs on device. The full build includes the weights. The small build can fetch checksummed weights from Hugging Face or ModelScope on request. No project material is sent when fetching weights. See [local AI licenses](LOCAL_AI.md).

External model services are optional. Each external draft or generation task asks for confirmation and may send several requests, including review notes and generated code. Changing the provider or custom URL clears the key. Remote endpoints require HTTPS. When you request a draft or generate a project, the manager sends selected C++ sources, headers, packaged scripts or interface declarations, SDK context and any compiler diagnostics directly to the selected provider. LM Studio can run locally. Cloud and custom endpoints are subject to the operator’s billing and retention policies. Fetching a model list contacts the selected endpoint. Repository search sends the plugin name to GitHub.

The app does not save API keys in preferences. When a key is needed, the transport writes a header file in a private temporary directory and removes the directory when the request finishes. Generated sources can be compiled into native code and passed to the local loader checker. Review generated changes and only build or import code from sources you trust.
