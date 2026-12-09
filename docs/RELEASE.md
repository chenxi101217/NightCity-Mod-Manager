# 3.0.0-beta.1 · Public beta / 公开测试版

**Runtime / 运行环境** — Apple Silicon, macOS 26+. Standalone app with bundled Python. 本地运行，普通安装无需另装 Python 或 Xcode。

**Changes / 变更** — English and Simplified Chinese across the interface, backend messages and CLI command descriptions. Drag ZIPs into the library, copy a game check report and switch trusted port kits. Previews and diagnostics preserve the installed-version baseline. The install plan is checked again under the transaction lock. Restored game launch dispatch for both editions. / 界面、后端信息和 CLI 命令说明支持中英文。新增拖放、复制检查报告和切换工具包。预览与检查保留上次安装版本，在事务锁内复核安装清单，恢复双模式启动入口。

**Bundled content / 附带内容** — The public package includes the NightCityCheck loader-check project. The port engine accepts separate source kits. The desktop enhanced edition has a different bundled adapter. / 公开包附带 NightCityCheck 装载器验证项目，通用移植引擎支持独立源码工具包；桌面增强版所附的特定适配器未收入本公开包。

**Verification / 验证范围** — Temporary game directories cover scanning, language selection, backup and replacement, install, rollback, reset and stale plans. Native launcher dispatch is tested with a substituted process. Local native game checks and a sample dylib loader check are separate from gameplay testing. / 在临时目录验证扫描、双语消息、备份覆盖、安装、回退、重置和过期预览。原生启动通过替代进程验证参数。真实游戏内的运行效果与长期兼容性仍需玩家测试。

## Publish on GitHub · 发布到 GitHub

1. Put the repository files, including the hidden .github directory, at the root of your GitHub repository. Keep dist outside Git history. / 上传源码及隐藏的 .github 目录，dist 作为发布附件单独管理。
2. Create a draft release with tag `v3.0.0-beta.1`, title `Night City Mod Manager 3.0.0 Beta 1`, and mark **pre-release**. Paste the bilingual release notes above. / 创建上述标签的草稿，勾选预发布，粘贴本页双语说明。
3. Attach `NightCity-Mod-Manager-3.0.0-beta.1-arm64.zip` and `SHA256SUMS` from the same build. Verify the ZIP after extraction with `codesign --verify --deep --strict "Night City Mod Manager.app"`. / 上传同一次构建的 ZIP 和校验文件，解压核验签名后发布。
4. CI checks the source on each push or pull request. The manual **Build Mac release** workflow builds, tests and retains the app ZIP and checksum as artifacts. / 推送和拉取请求会检查源码。手动构建工作流可生成测试过的 ZIP 和校验文件。

The distributed beta is ad-hoc signed. A Developer ID identity and Apple notarization are needed for a notarized distribution. / 测试包使用本地临时签名，Developer ID 签名和 Apple 公证需使用发布者的 Apple 开发者身份。
