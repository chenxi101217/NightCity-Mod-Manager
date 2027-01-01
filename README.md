# Night City Mod Manager

Manage **Cyberpunk 2077** mods on Apple Silicon Macs. Preview file changes, install dependencies, roll back recorded changes and convert supported Windows mod packages for the native Steam edition. CrossOver users can manage the Windows edition in an existing bottle.

[**Download for Apple Silicon**](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/download/v3.0.0-rc.8/NightCity-Mod-Manager-3.0.0-rc.8-arm64.zip) · [Release notes and checksums](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.8) · [简体中文](README.zh-CN.md) · [Changelog](CHANGELOG.md)

> **3.0.0-rc.8 · Build 56 · Public prerelease · macOS 26 or later**
>
> This prerelease may have bugs or incomplete features. Compatibility varies by game build and mod. Use **History** to roll back mods installed before RC.8.

![RC.8 · Sample mod library with the sidebar, profiles, conflicts and restore points](docs/preview-en.png)

## First install

Compare the result of `shasum -a 256 NightCity-Mod-Manager-3.0.0-rc.8-arm64.zip` with the matching entry in `SHA256SUMS` before extracting it. Open **Night City Mod Manager Preview.app**. This build is ad hoc signed and has no Apple notarization. The window title is **Night City Mod Manager**.

1. **Setup guide**. Quit the game. Select the language, appearance and game edition. Detect or choose the game folder, review prerequisites and select a separate source folder. The guide installs nothing. Skip it at any time and reopen it from **Help & Feedback → Open setup guide**. See [clean setup](#set-up-a-clean-game) for a fresh installation.
2. **Add ZIPs.** Drag ZIPs into **Mod Library** or click **Add ZIPs…** (⌘O). For a collection, select a source folder in **Settings → Mod Source & Additional Requirements**, place ZIPs under `mods/` and click **Rescan** (⌘R). The app remembers imported ZIPs separately for each edition. Use **Locate…** after moving a file. Removing a row keeps the original ZIP.
3. **Review changes.** Select mods and click **Preview install** (⇧⌘P). **Install Preview** is below the package list in **Mod Library**. Check dependencies, order, conflicts and replacements. **Replacements only** filters the display. Installation applies the entire plan. Resolve conflicts and preview again after changing inputs.
4. **Install and launch.** With the game closed, click **Install…** and confirm. Sign in to Steam before using **Launch game** for the Steam edition.
5. **Undo changes.** Open **History → Show files** to inspect paths. Use **Roll back…** on a record or **Roll back all…** to work backwards. Use **Recover…** for interrupted transactions. If a file changed after installation, review it before retrying. Keep the game directory’s `.cp2077-mod-installer/` backups. Bulk rollback checks the entire chain of backups and changes before starting. Keep damaged records and restore their original journals from backup.

## Manage installed mods

Quit the game and open **Mod Library → Mod Manager**. RC.8 records file ownership for new, eligible mod installations. Use **History** to roll back older installations, frameworks and special runtimes as whole transactions.

- **Mod details.** Inspect file ownership and add a version, author, tags, favorites or private notes. Preview the changes before enabling, disabling or uninstalling a mod. Disabling keeps the entry for later use. Uninstalling removes it. Both keep your ZIP and any identical files another enabled mod still uses.
- **Profiles.** Select **New**, start with **Use enabled** or choose individual mods, name the profile and save. Edit the name and save to rename, or use **Duplicate** for a separate copy. **Disable all** clears the draft selection. Review additions, replacements and removals with **Preview switch…** before confirming. Exported JSON contains the edition, names, versions and ZIP fingerprints. It excludes archives, paths and private notes. After import, supply matching ZIPs and install missing requirements before switching.
- **Conflicts.** Check destination collisions, external edits, dependency issues and possible script name clashes. Matching script names are a hint. Review each warning and resolve blocking conflicts before previewing again.
- **Restore points.** Save a named point or use an automatic snapshot from before a batch change. Review the file differences before restoring. Points cover managed mod files only and depend on recorded transactions and backups. Rolling back a source transaction can invalidate a point. Game saves are outside this scope. **Preview cleanup…** lists verified backups of completed rollbacks. Deletion requires confirmation.

Rescans use a local SQLite index. The manager rechecks source files or backups and affected destinations before applying changes.

## Set up a clean game

**Steam for Mac** — The built-in setup targets the supported Steam Mac 2.5.0 executable UUID. Even archive-only mods need ArchiveXL with this loader. Go to **Status & Health → Mac frameworks → Set up Mac frameworks**. This operation modifies the game. It checks the executable and both ZIP hashes, backs up existing files, prepares and re-signs the executable and installs redscript and RED4ext with ArchiveXL, TweakXL and Codeware. If prompted, review the paths before choosing **Adopt and replace**. Roll back dependent mods before undoing framework setup.

In mainland China, online setup requires access to GitHub and GitHub Releases asset downloads. If a download fails, place both original ZIPs below in `native-setup/` inside the selected source folder, then use the same setup button. Leave the filenames unchanged. With a writable cache, retrying after a restart can resume interrupted downloads. The app verifies each complete file before use.

- [redscript-v0.5.32-macos.zip](https://github.com/jac3km4/redscript/releases/tag/v0.5.32)
- [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0)

**CrossOver** — Preview archive-only mods directly. For mods with dependencies, put the Windows framework ZIPs specified by the author in `frameworks/` under the source folder. Preview the plan again to check dependency order. Mac framework setup and native DLL export require the native profile.

## Choose a porting task

Open **Mac Ports & AI** (⌘3). For native exports, select **Steam for Mac** in Settings. Conversion never installs a mod automatically.

| What you have | Task | What to expect |
| --- | --- | --- |
| A complete mod ZIP, including one with DLLs, scripts or resources | **Convert Mod ZIP → Choose Mod ZIP and Convert…** | The app checks the layout and looks for matching Mac plugins. A successful conversion enters the library and opens in preview after scanning. Eligible archive-only ZIPs can open directly in preview. |
| A single DLL or a ZIP containing only that DLL | **Single DLL → Port a Single DLL…** | Reuse a matching port or try a supported behavior contract. Use **Pair DLL with Mac ZIP…** to register a trusted Mac release for the same DLL. |
| C++ source | **AI Source Port → Choose source folder…** | Try the [example](examples/PortLite/) with the on-device provider and **Preview local changes**. Source-only preview needs no game or ZIP. Review the diff before exporting a patch. |
| An unfamiliar ZIP or DLL | **Inspect & Test** | Choose a mod ZIP and click **Inspect files and interfaces**. **Quick DLL review** shows evidence. **Local behavior trial** uses a temporary host and produces no installable ZIP. |

The public kit includes the SDK and the NightCityCheck example. Third-party gameplay ports must be supplied separately. For a missing plugin, try **Retry with Mac ZIP…** with the author’s matching release. Review external source projects before allowing CMake to run. Open **More tools and export settings** to change the output folder, choose a kit or import a port. Incomplete exports are development material and cannot be installed.

**Experimental AI porting** can be offered for a full ZIP with one to four unmatched RED4ext plugins and parseable REDscript native declarations. A bare DLL cannot use this option. External providers require confirmation and can receive scripts, source and compiler feedback. The offline model has a narrower scope. The Input Loader 0.2.3 XML export has host and recorded Windows comparisons, with two known differences in 18 scenarios. In-game behavior remains unverified. A successful build alone cannot establish gameplay compatibility.

The app stores the verification scope of new exports locally by ZIP content. Renaming a file preserves the warning. Managed mods retain their local warnings even if you move the original ZIP out of the library. Older or external packages may have no record. A missing warning does not establish compatibility.

[Porting guide](docs/PORTING.md) · [Offline models](docs/LOCAL_AI.md) · [Behavior evaluation](evaluation/README.md) · [Data disclosure](licenses/NOTICE.md)

## Find your way around

Use ⌘1 through ⌘8 in sidebar order. **Overview** shows current status and recent activity. **Mod Library** contains the install preview. Its **Files differ** label indicates a mismatch or missing files, without determining which version is newer. **Mac Ports & AI** contains the four tasks above.

- **Status & Health** — Run **Check game** and **Refresh update report** after a game update. [Update guide](docs/UPDATE_GUIDE.md)
- **History** — Search records by file, date or transaction. Frameworks installed elsewhere can be detected without a rollback record.
- **Storage** — Review backup sizes and clear verified downloads separately. The cache retains its earlier path under `~/Library/Application Support/Night City Mod Manager AI/`.
- **Help & Feedback** — Find shortcuts, review a diagnostic summary and open the issue tracker. Check screenshots for visible filenames and text fields.
- **Settings** — Change appearance, language, paths, notifications, privacy and app update preferences.

## Source and CLI

See [build requirements and release checks](docs/RELEASE.md) before building. Both variants need the pinned RED4ext checker and address database. The [Swift app](app/) uses the [Python installer](installer/). The standalone CLI uses Python 3.10+ and the standard library. Set `NIGHTCITY_LANG` to `en` or `zh`. Replace `Example.zip` with your file.

```sh
python3 installer/cp2077_mods.py --help
python3 installer/cp2077_mods.py --profile native port classify "Example.zip"
python3 installer/cp2077_mods.py --profile native port analyze "Example.zip"
```

[Tests](tests/) · [Packaging scripts](scripts/) · [Port kit](port-kit/) · [Release checklist](docs/RELEASE.md)

This independent community tool is unaffiliated with CD PROJEKT RED. Original manager code is [MIT licensed](LICENSE). See [third-party notices](licenses/NOTICE.md) for separate terms.

This project was developed with AI assistance.
