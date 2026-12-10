# Night City Mod Manager

**在安装 Cyberpunk 2077 Mod 前，看清每一个将被写入或覆盖的文件。** 在同一个 Mac 应用里选择 Steam 原生版或 CrossOver 瓶内的 Windows 版，核对依赖和文件清单，再备份安装。需要撤销时，可按安装记录还原。

[English](README.md) · [发布说明（英文）](docs/RELEASE.md) · [移植工具包（英文）](docs/PORTING.md)

![中文界面示例，显示两个选中的 Mod、安装顺序以及一项待备份覆盖的文件](docs/preview-zh.png)

## 第一次使用

1. 在 **Apple Silicon、macOS 26 或更高版本**的 Mac 上，从 GitHub 的 **Releases** 下载 arm64 应用 ZIP，解压并移入「应用程序」。测试版使用临时签名，尚未经过 Apple 公证。把下载的 ZIP 和同一版本的 `SHA256SUMS` 放在一起，可以用 `shasum -a 256 -c SHA256SUMS` 核对完整性。
2. 在顶栏选择**简体中文**或 **English**，再选择游戏版本。自动检测没有找到唯一安装位置时，点击「选择游戏目录」。原生模式面向 Steam Mac 版。
3. 将 ZIP 拖入列表，或选择来源文件夹后点「扫描来源」。普通包放 `mods/`，前置包放 `前置mods/` 或 `frameworks/`，也可以单独添加 ZIP。
4. 勾选 Mod，点击「预览安装」。核对依赖、安装顺序、新增和覆盖文件。「只看覆盖」用于筛选清单，确认安装会应用整个计划。先退出游戏再安装。
5. 登录 Steam 后使用「启动游戏」。在「安装记录」里可以逐笔回退或从新到旧全部回退。展开「查看文件」可查看每个文件的游戏内相对路径，以及新增、替换、移除或还原状态。文件若在安装后被外部修改，回退会停止并指出具体路径。保留游戏目录中的 `.cp2077-mod-installer/`，其中有事务日志和原文件备份。

## 从零安装第一个 Mod

**Apple Silicon 上的 Steam Mac 2.5.0**：先退出游戏，选择原生版，点「游戏版本」下的「首次配置 Mac 前置」。软件会检查游戏程序 UUID 和两个上游发行包的 SHA-256，在副本上完成上游配置，再将签名后的游戏程序和前置一并写入并记录备份。这套加载方式连普通资源包也需要 ArchiveXL。完成后选中 Mod，预览并安装。回退时先撤销 Mod，再撤销前置配置。

**中国大陆用户**：使用「首次配置 Mac 前置」在线下载时，网络需要能访问 GitHub 及其 Releases 附件下载服务。如果能打开 GitHub 首页但下载失败，请先确认两个发行 ZIP 均能下载，或使用下面的离线方式。

离线使用时，将 [redscript-v0.5.32-macos.zip](https://github.com/jac3km4/redscript/releases/tag/v0.5.32) 和 [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0) 以原文件名放入来源目录的 `native-setup/`。已有前置内容不同时，软件会指出冲突文件。其他游戏构建需要对应版本的前置。命令行入口是 `--profile native setup-native`。

**CrossOver**：纯资源 Mod 可直接选择 ZIP 并预览。有前置的 Mod，请把作者列出的 Windows 前置 ZIP 放入来源目录的 `frameworks/`，再预览所选 Mod。缺少前置会阻止安装；补齐后可按预览顺序一次安装。

## 各模式的功能

| 操作 | Steam Mac 原生版 | CrossOver |
|---|---|---|
| 扫描、依赖核对、预览、安装与回退 | 支持 | 支持 |
| 启动入口 | Mac 版 RED4ext 启动器 | 对应瓶内的 Windows 游戏程序 |
| 游戏检查 | 游戏版本、可执行文件 UUID、装载器兼容性和前置文件 | 游戏程序版本和前置文件 |
| 安装包兼容检查 | 拦截 Windows 插件 | 拦截原生 dylib 和仅供 Mac 使用的资源包 |

游戏检查、更新状态和安装预览只读。同一游戏目录下的安装记录与备份由各版管理器共享。列表对大文件按大小快速判断，预览阶段会校验内容。「需更新」指本地 ZIP 与已安装文件有差异。全程可在本地完成，无需服务账号。

## 移植与游戏更新

在「Mac 移植」中点「选择 Mod ZIP」，再点「生成 Mac 版安装包」。默认使用内置工具包。只有需要外部移植项目时，才需要展开「高级选项」。

对于单一目录下的散装 `.archive` 和同名 `.archive.xl`，软件会自动整理到 `archive/Mac/mod/`。含多个可选方案的包需要明确的安装布局。

使用原生模式时，选中 Windows ZIP，点「登记配套 Mac ZIP」，选择可信发布者为同一 Mod 版本和当前游戏构建提供的完整 Mac 包。之后点「生成 Mac 版安装包」即可复用。移植库位于来源目录的 `mac-ports/`，按游戏 UUID、安装路径和文件内容匹配。若登记的是独立插件，其他 Mod 捆绑完全相同的插件时也会自动复用。首次使用时本地库为空。软件会核对文件，具体版本兼容性以发布者说明为准。只有 Windows DLL 且没有 Mac 实现的插件仍需要移植源码。

「Mac 移植」会比较 ZIP 中的脚本接口与移植项目清单。可以整理资源路径，并在具备对应源码项目时重建原生插件。遇到内容不同的同名 tweaks 文件会停止转换。同一发行包内有配套的 Windows 插件和 Mac 动态库时，可复用通过架构、签名和入口检查的 Mac 插件。缺少原生组件或接口未完整实现时，默认停止生成。只有在高级选项中明确导出时，才会在 `incomplete/` 下输出供维护者使用的 ZIP，管理器会拦截安装。此版内置用于验证装载器的 **NightCityCheck** 示例，也可以选择单独维护的可信移植工具包。重新编译需要 CMake 和 Xcode 命令行工具。

游戏更新后，先在「游戏检查」确认当前版本，再到「更新状态」刷新报告。原生版需要更新匹配游戏版本的 RED4ext 和脚本前置，CrossOver 版则在对应游戏瓶内更新 Windows 前置。按需回退旧 Mod，保留备份，再预览新版安装包。「游戏检查 → 复制检查报告」会在本机复制诊断信息，并缩写用户主目录。分享前可以检查其中的其他路径。

## 从源码构建

需要 Apple Silicon、包含 SwiftUI 的 macOS 26 或更新 SDK，以及安装在 `/opt/homebrew` 的 Homebrew。仓库自带移植工具包需要的 SDK 头文件。

```sh
brew install python@3.14 xz zstd cmake
bash app/build.sh
TEST_APP="$PWD/dist/Night City Mod Manager.app" python3 -B -m unittest discover -s tests -v
```

独立 CLI 需要 Python 3.10+，可通过 `NIGHTCITY_LANG=zh` 或 `en` 选择提示语言。

```sh
NIGHTCITY_LANG=zh python3 installer/cp2077_mods.py --help
python3 installer/cp2077_mods.py --profile native doctor
python3 installer/cp2077_mods.py --profile native status
python3 installer/cp2077_mods.py --profile native plan "示例.zip"
python3 installer/cp2077_mods.py --profile native port analyze "示例.zip"
```

打包、测试范围和 GitHub 发布流程见[发布说明](docs/RELEASE.md)。管理器原创代码使用 [MIT 许可证](LICENSE)，内置组件见[第三方声明](licenses/NOTICE.md)。Cyberpunk 2077属于 CD PROJEKT RED，本项目由社区独立维护。
