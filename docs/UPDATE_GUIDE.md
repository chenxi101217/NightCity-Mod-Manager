# After a game update

1. Open **Status & Health**. Click **Check game**, then **Refresh update report**. Compare the current UUID and RED4ext address database.
2. Quit the game. For a supported native installation, open **Settings → Game Edition & Directory → Reconfigure Mac frameworks (after a game update)**. The button reads **Set up Mac frameworks** on a fresh installation. On CrossOver, update Windows frameworks inside the bottle.
3. Review **History**. Roll back obsolete installations and keep the backups until the new setup works.
4. Add compatible ZIPs, preview replacements and launch from the manager.

See the releases for the native loader and script compiler. [RED4ext-macos](https://github.com/codeman101/RED4ext-macos/releases) · [redscript](https://github.com/jac3km4/redscript/releases)

## When the macOS frameworks are not updated yet

The built-in setup supports a specific executable UUID and two pinned framework archives. The update report shows upstream release tags. Check the publisher’s compatibility notes for the installed game build before changing frameworks. If support is pending, defer mod installation.

For a newer supported game build, a trusted maintainer can provide both ZIPs and a manifest named `manifest.json` in the source folder’s `native-setup/` directory. The manifest is a JSON object with a `game_uuid` and a `packages` array. Each package specifies its ZIP basename in `file`, its hex SHA-256 in `sha256`, and an optional archive folder prefix in `wrapper` (including the trailing slash). Without a UUID, only the built-in game UUID is accepted.

Verify the publisher and hashes independently. In the setup dialog choose **Trust local manifest and run its installer**, or use `--profile native setup-native --trust-manifest`. This runs the supplied setup script under your account. The standard setup action uses the built-in package hashes.
